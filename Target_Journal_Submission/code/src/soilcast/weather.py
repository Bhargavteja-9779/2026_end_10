"""Weather-input treatments: bias correction, conditional-mean calibration and pseudo-forecast generation."""
from __future__ import annotations
import numpy as np


# ------------------------------------------------------------------ deploy-time corrections of the forecast
class QuantileMap:
    """Empirical quantile mapping of precipitation and mean/variance scaling of temperature, by lead day.

    Fitted per station when it has at least `min_n` pairs, otherwise on the pooled network.
    """
    def __init__(self, min_n: int = 180, nq: int = 101):
        self.min_n, self.q = min_n, np.linspace(0, 1, nq)

    def fit(self, s, F, O):
        self.pool = self._fit(F, O)
        self.st = {i: self._fit(F[s == i], O[s == i]) for i in np.unique(s) if (s == i).sum() >= self.min_n}
        return self

    def _fit(self, F, O):
        return (np.quantile(F[..., 0], self.q, 0), np.quantile(O[..., 0], self.q, 0),
                F[..., 1:].mean(0), F[..., 1:].std(0) + 1e-6, O[..., 1:].mean(0), O[..., 1:].std(0))

    def transform(self, s, F):
        out = F.copy()
        for i in np.unique(s):
            m = s == i
            fq, oq, fm, fs, om, os = self.st.get(i, self.pool)
            for k in range(F.shape[1]):
                x = np.interp(F[m, k, 0], fq[:, k], oq[:, k])
                hi = F[m, k, 0] > fq[-1, k]
                out[m, k, 0] = np.where(hi, F[m, k, 0] * oq[-1, k] / max(fq[-1, k], 1e-6), x)
            out[m, :, 1:] = om + (F[m, :, 1:] - fm) * os / fs
        return out


class ConditionalMean:
    """Regression calibration: replace the forecast by an estimate of E[observed weather | forecast, lead, season]."""
    def __init__(self, seed: int = 0, threads: int = 4, rounds: int = 300):
        self.kw = dict(n_estimators=rounds, learning_rate=0.05, num_leaves=31, min_child_samples=200,
                       subsample=0.8, subsample_freq=1, colsample_bytree=0.8, random_state=seed,
                       n_jobs=threads, verbose=-1)

    @staticmethod
    def _x(F, lat, lon, doy):
        N, K, _ = F.shape
        k = np.arange(K)
        pr = F[..., 0]
        pad = np.pad(pr, ((0, 0), (1, 1)), mode="edge")
        d = 2 * np.pi * (doy[:, None] + k + 1) / 365.25
        b = lambda v: np.broadcast_to(v[:, None], (N, K))
        X = [pr, pad[:, :-2], pad[:, 2:], np.cumsum(pr, 1), b(pr.sum(1)), F[..., 1], F[..., 2],
             F[..., 1] - F[..., 2], np.sin(d), np.cos(d), b(lat), b(lon), np.broadcast_to(k + 1.0, (N, K))]
        return np.stack(X, -1).reshape(N * K, -1).astype("float32")

    def fit(self, F, O, lat, lon, doy):
        import lightgbm as lgb
        X = self._x(F, lat, lon, doy)
        self.m = []
        for v in range(3):
            y = O[..., v].reshape(-1) - (0 if v == 0 else F[..., v].reshape(-1))
            self.m.append(lgb.LGBMRegressor(**self.kw).fit(X, y))
        return self

    def transform(self, F, lat, lon, doy):
        X = self._x(F, lat, lon, doy)
        out = np.stack([m.predict(X).reshape(F.shape[:2]) for m in self.m], -1)
        out[..., 1:] += F[..., 1:]
        out[..., 0] = np.clip(out[..., 0], 0, None)
        return out.astype("float32")


# ------------------------------------------------------------------ train-time pseudo-forecasts
class InverseAnalogue:
    """Turn observed weather sequences into plausible archived-forecast sequences.

    For an observed 7-day sequence O*, find the k most similar observed sequences in the paired archive
    (same time of year and similar location) and transplant the forecast that was actually issued for one
    of them, drawn at random. Precipitation is transplanted directly (optionally rescaled to the event
    total); temperature receives the analogue's forecast error. This is a draw from an estimate of
    p(F | O = O*), and keeps the joint error structure across lead days and variables.
    """
    def __init__(self, k: int = 10, rescale: bool = False, season_w: float = 1.0, loc_w: float = 0.5,
                 mode: str = "analogue"):
        self.k, self.rescale, self.sw, self.lw, self.mode = k, rescale, season_w, loc_w, mode

    def _z(self, O, lat, lon, doy):
        pr = np.sqrt(np.clip(O[..., 0], 0, None))
        cum = np.sqrt(np.cumsum(np.clip(O[..., 0], 0, None), 1))[:, [1, 3, 6]]
        d = 2 * np.pi * doy / 365.25
        return np.concatenate([pr / 2.0, cum / 2.0, (O[..., 1].mean(1, keepdims=True) - 20) / 10,
                               self.sw * np.stack([np.sin(d), np.cos(d)], 1),
                               self.lw * np.stack([(lat - 38) / 5, (lon + 98) / 12], 1)], 1).astype("float32")

    def fit(self, F, O, lat, lon, doy):
        self.F, self.O = F, O
        self.z = self._z(O, lat, lon, doy)
        self.z2 = (self.z ** 2).sum(1)
        return self

    def neighbours(self, O, lat, lon, doy, chunk: int = 4096):
        q = self._z(O, lat, lon, doy)
        k = min(self.k, len(self.z))
        out = np.empty((len(q), k), "int64")
        for a in range(0, len(q), chunk):
            b = q[a:a + chunk]
            d = self.z2[None] - 2 * b @ self.z.T
            out[a:a + chunk] = np.argpartition(d, k - 1, axis=1)[:, :k] if k < len(self.z) else np.arange(k)
        return out

    def sample(self, O, lat, lon, doy, rng: np.random.Generator, nn: np.ndarray | None = None):
        N, K, _ = O.shape
        out = O.copy()
        if self.mode == "analogue":
            nn = self.neighbours(O, lat, lon, doy) if nn is None else nn
            j = nn[np.arange(N), rng.integers(0, nn.shape[1], N)]
            pr = self.F[j, :, 0]
            if self.rescale:
                r = (O[..., 0].sum(1) + 1) / (self.O[j, :, 0].sum(1) + 1)
                pr = pr * np.clip(r, 0.5, 2.0)[:, None]
            out[..., 0] = pr
            out[..., 1:] = O[..., 1:] + self.F[j, :, 1:] - self.O[j, :, 1:]
        elif self.mode == "iid":                       # ablation: errors drawn independently for every lead day
            for k in range(K):
                j = rng.integers(0, len(self.F), N)
                out[:, k, 0] = np.clip(O[:, k, 0] + self.F[j, k, 0] - self.O[j, k, 0], 0, None)
                out[:, k, 1:] = O[:, k, 1:] + self.F[j, k, 1:] - self.O[j, k, 1:]
        elif self.mode == "gauss":                     # ablation: lead-dependent Gaussian noise (log scale for rain)
            e = np.log1p(np.clip(self.F[..., 0], 0, None)) - np.log1p(self.O[..., 0])
            z = np.log1p(O[..., 0]) + e.mean(0) + e.std(0) * rng.standard_normal((N, K))
            out[..., 0] = np.clip(np.expm1(z), 0, None)
            d = self.F[..., 1:] - self.O[..., 1:]
            out[..., 1:] = O[..., 1:] + d.mean(0) + d.std(0) * rng.standard_normal((N, K, 2))
        else:
            raise ValueError(self.mode)
        return out.astype("float32")
