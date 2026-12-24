"""Dense station x day arrays, valid-sample masks and tabular features.

Shapes: S stations, T days, K lead days. Weather variables: 0 precipitation (mm/d), 1 tmax, 2 tmin (deg C).
"""
from __future__ import annotations
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

WX = ("precip", "tmax", "tmin")


def hargreaves(tmax, tmin, lat_deg, doy):
    """FAO-56 Hargreaves reference evapotranspiration (mm/d); needs only temperature and latitude."""
    phi = np.deg2rad(lat_deg)
    dr = 1 + 0.033 * np.cos(2 * np.pi * doy / 365)
    dec = 0.409 * np.sin(2 * np.pi * doy / 365 - 1.39)
    ws = np.arccos(np.clip(-np.tan(phi) * np.tan(dec), -1, 1))
    ra = 24 * 60 / np.pi * 0.0820 * dr * (ws * np.sin(phi) * np.sin(dec) + np.cos(phi) * np.cos(dec) * np.sin(ws))
    td = np.clip(tmax - tmin, 0, None)
    return np.clip(0.0023 * 0.408 * ra * ((tmax + tmin) / 2 + 17.8) * np.sqrt(td), 0, None)


@dataclass
class Panel:
    network: str
    stations: pd.DataFrame
    dates: pd.DatetimeIndex
    theta: np.ndarray                      # S,T target soil moisture
    sm: np.ndarray                         # S,T,3 sensors
    st5: np.ndarray                        # S,T soil temperature 5 cm
    obs: np.ndarray                        # S,T,3 observed daily weather
    fut_obs: np.ndarray                    # S,T,K,3 observed weather on days t+1..t+K
    fut_fc: np.ndarray                     # S,T,K,3 archived GFS forecasts issued at the end of day t
    fut_stale: np.ndarray                  # S,T,K,3 forecasts from the cycle one day earlier (lead k+1); NaN at K
    split: np.ndarray                      # T  codes: 0 long, 1 archive, 2 tune, 3 calibration, 4 test, -1 purged
    ok: np.ndarray                         # S,T issue-time mask (state and weather complete)
    ok_target: np.ndarray                  # S,T,K target mask
    extra_obs: np.ndarray | None = None    # S,T,K,2 observed solar, RH (USCRN only; sensitivity test)
    extra_fc: np.ndarray | None = None
    _cache: dict = field(default_factory=dict)

    @property
    def K(self):
        return self.fut_obs.shape[2]


def _pivot(df, col, st, dates):
    return (df.pivot(index="station", columns="date", values=col)
            .reindex(index=st, columns=dates).to_numpy("float32"))


def build_panel(proc: Path, network: str, cfg: dict, target: str = "theta") -> Panel:
    c = cfg["data"]
    K = c["max_lead"]
    obs = pd.read_parquet(proc / f"obs_{network}.parquet")
    st = pd.read_csv(proc / f"stations_{network}.csv").sort_values("station").reset_index(drop=True)
    fc = pd.read_parquet(proc / f"gfs_{network}.parquet")
    dates = pd.date_range(c["start"], c["end"], freq="D")
    ids = st["station"].tolist()
    S, T = len(ids), len(dates)
    P = {k: _pivot(obs, k, ids, dates) for k in ("sm5", "sm10", "sm20", "theta", "st5", *WX)}
    sm = np.stack([P["sm5"], P["sm10"], P["sm20"]], -1)
    theta = P[target]
    w = np.stack([P[v] for v in WX], -1)

    def ahead(x, k):
        out = np.full_like(x, np.nan)
        out[:, :-k] = x[:, k:]
        return out

    fut = np.stack([ahead(w, k) for k in range(1, K + 1)], 2)
    F = np.full((S, T, K, 3), np.nan, "float32")
    si = pd.Series(range(S), index=ids)
    fc = fc[fc["station"].isin(ids) & fc["date"].isin(dates) & (fc["lead"] <= K)]
    i, j = si.loc[fc["station"]].to_numpy(), dates.get_indexer(fc["date"])
    l = fc["lead"].to_numpy() - 1
    for v, name in enumerate(("f_precip", "f_tmax", "f_tmin")):
        F[i, j, l, v] = fc[name].to_numpy("float32")
    stale = np.full_like(F, np.nan)
    stale[:, 1:, :-1] = F[:, :-1, 1:]

    ex_o = ex_f = None
    if network == "USCRN":
        e = np.stack([_pivot(obs, "solar", ids, dates), _pivot(obs, "rh", ids, dates)], -1)
        ex_o = np.stack([ahead(e, k) for k in range(1, K + 1)], 2)
        ex_f = np.full((S, T, K, 2), np.nan, "float32")
        ex_f[i, j, l, 0] = fc["f_solar"].to_numpy("float32")
        ex_f[i, j, l, 1] = fc["f_rh"].to_numpy("float32")

    # ---- calendar split with a purge of K days before each boundary so targets never cross it
    split = np.full(T, -1, int)
    sp = c["splits"]
    for code, name in ((0, "long"), (1, "archive"), (2, "valid"), (4, "test")):
        a, b = pd.Timestamp(sp[name][0]), pd.Timestamp(sp[name][1])
        m = (dates >= a) & (dates <= b - pd.Timedelta(days=K if name != "test" else 0))
        split[m] = code
    v0 = pd.Timestamp(sp["valid"][0])                                  # alternate 28-day tune / calibration blocks
    dv = (dates - v0).days.to_numpy()
    in_v = split == 2
    block, pos = dv // 28, dv % 28
    split[in_v & (block % 2 == 1)] = 3
    split[in_v & (pos >= 28 - K)] = -1

    # ---- masks. Frozen soil is excluded at issue time and at the target day
    tmean = (w[..., 1] + w[..., 2]) / 2
    warm = np.where(np.isfinite(P["st5"]), P["st5"], tmean) > c["soil_temp_min"]
    hist = np.isfinite(w[..., 0]).astype("float32")
    cs = np.cumsum(hist, 1)
    n30 = cs - np.concatenate([np.zeros((S, 30), "float32"), cs[:, :-30]], 1)
    ok = (np.isfinite(sm).all(-1) & np.isfinite(theta) & warm & (n30 >= 27)
          & np.isfinite(w).all(-1) & np.isfinite(fut).all((2, 3)))
    need_f = split >= 1
    ok &= np.where(need_f[None], np.isfinite(F).all((2, 3)), True)
    tgt = np.stack([ahead(np.where(warm, theta, np.nan), k) for k in range(1, K + 1)], 2)
    return Panel(network, st, dates, theta, sm, P["st5"], w, fut, F, stale, split, ok & (split >= 0)[None],
                 np.isfinite(tgt), ex_o, ex_f)


STATE = ["theta", "sm5", "sm10", "sm20", "d1", "d3", "d7", "rel", "q05", "q50", "q95",
         "p1", "p3", "p7", "p15", "p30", "et7", "et30", "dry_days", "st5", "tm7", "lat", "lon", "sin", "cos", "lead"]
FUT = ["fp_cum", "fp_k", "fp_prev", "fp_max", "f_since", "f_nwet", "fet_cum", "ftx", "ftn", "fbal"]
FEATURES = STATE + FUT


def station_stats(p: Panel, splits=(0, 1)) -> np.ndarray:
    """5/50/95 % soil-moisture quantiles from pre-validation data only."""
    m = np.isin(p.split, splits)
    return np.nanquantile(np.where(p.ok[:, m], p.theta[:, m], np.nan), [0.05, 0.5, 0.95], axis=1).T.astype("float32")


def _roll(x, n):
    y = np.nan_to_num(x)
    c = np.cumsum(y, 1, dtype="float64")
    return (c - np.concatenate([np.zeros((x.shape[0], n)), c[:, :-n]], 1)).astype("float32")


def state_features(p: Panel, stats: np.ndarray | None = None) -> np.ndarray:
    """S,T,len(STATE)-3 features known at issue time (season and lead are added per lead day)."""
    if stats is None:
        stats = station_stats(p)
    S, T = p.theta.shape
    lag = lambda n: np.concatenate([np.full((S, n), np.nan, "float32"), p.theta[:, :-n]], 1)
    pr = p.obs[..., 0]
    doy = p.dates.dayofyear.to_numpy()
    lat = p.stations["lat"].to_numpy("float32")[:, None]
    lon = p.stations["lon"].to_numpy("float32")[:, None]
    et = hargreaves(p.obs[..., 1], p.obs[..., 2], lat, doy[None])
    dry = np.zeros((S, T), "float32")
    for t in range(1, T):
        dry[:, t] = np.where(np.nan_to_num(pr[:, t]) >= 5, 0, np.minimum(dry[:, t - 1] + 1, 60))
    rng = np.maximum(stats[:, 2] - stats[:, 0], 0.02)[:, None]
    one = np.ones((1, T), "float32")
    tm = (p.obs[..., 1] + p.obs[..., 2]) / 2
    f = [p.theta, p.sm[..., 0], p.sm[..., 1], p.sm[..., 2], p.theta - lag(1), p.theta - lag(3), p.theta - lag(7),
         (p.theta - stats[:, :1]) / rng, stats[:, :1] * one, stats[:, 1:2] * one, stats[:, 2:3] * one,
         _roll(pr, 1), _roll(pr, 3), _roll(pr, 7), _roll(pr, 15), _roll(pr, 30), _roll(et, 7), _roll(et, 30),
         dry, p.st5, _roll(tm, 7) / 7, lat * one, lon * one]
    return np.stack(f, -1).astype("float32")


def future_features(w: np.ndarray, lat: np.ndarray, doy0: np.ndarray) -> np.ndarray:
    """N,K,3 weather -> N,K,len(FUT). Lead-day k only sees days 1..k."""
    N, K, _ = w.shape
    pr = np.clip(w[..., 0], 0, None)
    doy = doy0[:, None] + np.arange(1, K + 1)[None]
    et = hargreaves(w[..., 1], w[..., 2], lat[:, None], doy)
    k = np.arange(1, K + 1)[None]
    cum, etc = np.cumsum(pr, 1), np.cumsum(et, 1)
    prev = np.concatenate([np.zeros((N, 1), pr.dtype), pr[:, :-1]], 1)
    last = np.maximum.accumulate(np.where(pr >= 2, k, 0), 1)
    f = [cum, pr, prev, np.maximum.accumulate(pr, 1), k - last, np.cumsum(pr >= 1, 1), etc,
         np.cumsum(w[..., 1], 1) / k, np.cumsum(w[..., 2], 1) / k, cum - etc]
    return np.stack(f, -1).astype("float32")


def index(p: Panel, splits, stride: int = 1, phase: int = 0, tmask=None, smask=None) -> tuple:
    """(station, day) issue indices in the given splits."""
    m = p.ok & np.isin(p.split, splits)[None] & p.ok_target.any(2)
    if tmask is not None:
        m &= tmask[None]
    if smask is not None:
        m &= smask[:, None]
    s, t = np.nonzero(m)
    if stride > 1:
        keep = (t + phase) % stride == 0
        s, t = s[keep], t[keep]
    return s, t


def design(p: Panel, state: np.ndarray, s, t, wx: np.ndarray | None, extra: np.ndarray | None = None):
    """Rows for all lead days. wx: N,K,3 future weather or None (no-weather model).

    Returns X (N*K, F), y (theta change), info (s, t, lead) restricted to valid targets.
    """
    K, N = p.K, len(s)
    doy = p.dates.dayofyear.to_numpy()[t]
    d = doy[:, None] + np.arange(1, K + 1)[None]
    cyc = np.stack([np.sin(2 * np.pi * d / 365.25), np.cos(2 * np.pi * d / 365.25),
                    np.broadcast_to(np.arange(1, K + 1)[None], d.shape)], -1).astype("float32")
    X = [np.repeat(state[s, t][:, None], K, 1), cyc]
    if wx is not None:
        X.append(future_features(wx, p.stations["lat"].to_numpy("float32")[s], doy))
        if extra is not None:
            X.append((np.cumsum(extra, 1) / np.arange(1, K + 1)[None, :, None]).astype("float32"))
    X = np.concatenate(X, -1).reshape(N * K, -1)
    tt = t[:, None] + np.arange(1, K + 1)[None]
    valid = p.ok_target[s, t].reshape(-1)
    y = (p.theta[s[:, None], np.minimum(tt, p.theta.shape[1] - 1)] - p.theta[s, t][:, None]).reshape(-1)
    lead = np.broadcast_to(np.arange(1, K + 1)[None], (N, K)).reshape(-1)
    info = np.stack([np.repeat(s, K), np.repeat(t, K), lead], 1)
    return X[valid], y[valid].astype("float32"), info[valid], valid
