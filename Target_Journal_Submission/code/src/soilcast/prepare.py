"""Quality control and assembly of the analysis-ready station tables.

QC is rule-based, uses no information from forecasts or model errors, and is applied identically to all
regimes. Thresholds live in config/base.yaml (section qc).
"""
from __future__ import annotations
from pathlib import Path

import numpy as np
import pandas as pd

SM = ["sm5", "sm10", "sm20"]
LAYER_W = np.array([0.25, 0.25, 0.50])      # 0-7.5, 7.5-15, 15-30 cm represented by the 5, 10, 20 cm probes


def _flatline(x: pd.Series, n: int) -> pd.Series:
    run = (x != x.shift()).cumsum()
    return x.notna() & (x.groupby(run).transform("size") >= n)


def _spikes(x: pd.Series, jump: float) -> pd.Series:
    """One-day excursions: a jump that reverts by at least 80 % on the next day."""
    d1, d2 = x - x.shift(1), x.shift(-1) - x
    return (d1.abs() > jump) & (d2.abs() > 0.8 * d1.abs()) & (np.sign(d1) != np.sign(d2))


def qc_station(d: pd.DataFrame, q: dict) -> pd.DataFrame:
    idx = pd.date_range(d["date"].min(), d["date"].max(), freq="D")
    d = d.set_index("date").reindex(idx).rename_axis("date")
    for c in SM:
        x = d[c].where(d[c].between(q["sm_min"], q["sm_max"]))
        x = x.mask(_spikes(x, q["spike"]))
        x = x.mask(_flatline(x.round(4), q["flat_days"]))
        d[c] = x
    for c in ("tmax", "tmin"):
        d[c] = d[c].where(d[c].between(q["t_min"], q["t_max"]))
    bad = d["tmin"] > d["tmax"] + 0.5
    d.loc[bad, ["tmax", "tmin"]] = np.nan
    d["precip"] = d["precip"].where(d["precip"].between(0, q["p_max"]))
    d["st5"] = d["st5"].where(d["st5"].between(-40, 65))
    ok = d[SM].notna().all(axis=1)
    d["theta"] = np.where(ok, d[SM].to_numpy() @ LAYER_W, np.nan)
    # downward steps with no physical cause (sensor replacement / failure)
    step = d["theta"].diff()
    d.loc[step < -q["step"], "theta"] = np.nan
    # upward steps without rain in the previous two days
    rain2 = d["precip"].rolling(2, min_periods=1).sum()
    d.loc[(step > q["step"]) & (rain2 < 1.0), "theta"] = np.nan
    return d.reset_index()


def build(obs: pd.DataFrame, stations: pd.DataFrame, q: dict, y0: str, y1: str, splits: dict) -> tuple:
    """QC every station and keep those with enough valid data in the training, validation and test years."""
    obs = obs[(obs["date"] >= y0) & (obs["date"] <= y1)]
    keep, log = [], []
    for s, d in obs.groupby("station", sort=True):
        if s not in set(stations["station"]):
            continue
        x = qc_station(d.drop(columns="station"), q)
        x.insert(0, "station", s)
        usable = x["theta"].notna() & x["precip"].notna() & x["tmax"].notna() & x["tmin"].notna()
        n = {k: int((usable & x["date"].between(*v)).sum()) for k, v in splits.items()}
        good = (n["archive"] >= q["min_days"]["archive"] and n["valid"] >= q["min_days"]["valid"]
                and n["test"] >= q["min_days"]["test"])
        log.append({"station": s, **{f"n_{k}": v for k, v in n.items()}, "kept": good})
        if good:
            keep.append(x)
    out = pd.concat(keep, ignore_index=True)
    st = stations[stations["station"].isin(out["station"].unique())].reset_index(drop=True)
    return out, st, pd.DataFrame(log)
