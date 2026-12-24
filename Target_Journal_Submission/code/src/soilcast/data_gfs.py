"""Point extraction of archived NOAA GFS forecasts from the dynamical.org Icechunk archive (CC BY 4.0).

Issue convention
----------------
A forecast is issued at local-standard midnight that ends day t. The newest GFS cycle used is the
18 UTC cycle of calendar day t, which is disseminated around 22-23 UTC, i.e. several hours before
midnight local standard time anywhere in the contiguous U.S. (05-08 UTC). Lead day k covers local
day t+k. No later cycle is used, so weather inputs never post-date the issue time.
"""
from __future__ import annotations
import re
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

BUCKET, PREFIX, REGION = "dynamical-noaa-gfs", "noaa-gfs-forecast/v0.2.7.icechunk/", "us-west-2"
VARS = {"precipitation_surface": "p", "temperature_2m": "t",
        "downward_short_wave_radiation_flux_surface": "s", "relative_humidity_2m": "rh"}
NLEAD = 142                       # lead indices 0..141 -> 0..120 h hourly, then 3-hourly to 183 h


def open_store():
    import icechunk
    import zarr
    st = icechunk.s3_storage(bucket=BUCKET, prefix=PREFIX, region=REGION, anonymous=True)
    ses = icechunk.Repository.open(st).readonly_session("main")
    return zarr.open_group(ses.store, mode="r")


def utc_offsets_uscrn(stations: pd.DataFrame, year: int = 2024, workers: int = 8) -> pd.Series:
    """LST-UTC offset (h) read from the first record of each station's USCRN hourly file."""
    base = "https://www.ncei.noaa.gov/pub/data/uscrn/products/hourly02"

    def one(r):
        for y in (year, year - 6, year - 12):
            try:
                q = urllib.request.Request(f"{base}/{y}/CRNH0203-{y}-{r['name']}.txt",
                                           headers={"Range": "bytes=0-120", "User-Agent": "soilcast-research/1.0"})
                a = urllib.request.urlopen(q, timeout=40).read(120).decode().split()
                utc = pd.to_datetime(a[1] + a[2], format="%Y%m%d%H%M")
                lst = pd.to_datetime(a[3] + a[4], format="%Y%m%d%H%M")
                return (lst - utc).total_seconds() / 3600
            except Exception:
                continue
        return float(np.round(r["lon"] / 15))
    with ThreadPoolExecutor(workers) as ex:
        return pd.Series(list(ex.map(one, stations.to_dict("records"))), index=stations["station"])


def extract(stations: pd.DataFrame, out: Path, months: list[str], cycle: int = 18, threads: int = 4) -> None:
    """Save one compressed array per month: (init, var, lead, station), nearest 0.25 degree cell."""
    out.mkdir(parents=True, exist_ok=True)
    g = open_store()
    init = pd.to_datetime(g["init_time"][:], unit="s")
    ilat = np.round((90 - stations["lat"].to_numpy()) / 0.25).astype(int)
    ilon = np.round((stations["lon"].to_numpy() + 180) / 0.25).astype(int)
    la, lo = ilat.min(), ilon.min()
    sl = (slice(la, ilat.max() + 1), slice(lo, ilon.max() + 1))

    def one(i):
        r = np.full((len(VARS), NLEAD, len(stations)), np.nan, "float32")
        for v, name in enumerate(VARS):
            for k in range(3):
                try:
                    a = g[name][i, 0:NLEAD, sl[0], sl[1]]
                    r[v] = a[:, ilat - la, ilon - lo]
                    break
                except Exception:
                    if k == 2:
                        print("missing", init[i], name, flush=True)
        return r

    for m in months:
        f = out / f"gfs_{m}.npz"
        if f.exists():
            continue
        idx = np.flatnonzero((init.strftime("%Y-%m") == m) & (init.hour == cycle))
        with ThreadPoolExecutor(threads) as ex:
            arr = np.stack(list(ex.map(one, idx)))
        tmp = out / f"gfs_{m}.tmp.npz"
        np.savez_compressed(tmp, x=arr, init=init[idx].values.astype("datetime64[h]"),
                            station=stations["station"].to_numpy(str))
        tmp.rename(f)
        print(m, arr.shape, float(np.isnan(arr).mean()), flush=True)


def aggregate_daily(raw: Path, tz: pd.Series, max_lead: int = 7) -> pd.DataFrame:
    """Aggregate to local-standard days. Returns long table (station, date=issue day t, lead, f_*)."""
    lead_h = np.r_[np.arange(0, 121), np.arange(123, 184, 3)].astype(float)
    assert len(lead_h) == NLEAD
    step = np.diff(np.r_[0.0, lead_h])                                   # hours covered by averaged fields
    frames = []
    for f in sorted(raw.glob("gfs_????-??.npz")):
        z = np.load(f)
        x, init, stn = z["x"], z["init"].astype("datetime64[h]"), z["station"]
        off = tz.reindex(stn).to_numpy(float)
        for j, s in enumerate(stn):
            start = 24.0 - 18.0 - off[j]                                # hours from 18 UTC to LST midnight
            for k in range(1, max_lead + 1):
                a, b = start + 24 * (k - 1), start + 24 * k
                w = np.clip(np.minimum(lead_h, b) - np.maximum(lead_h - step, a), 0, None)   # overlap (h)
                inst = (lead_h >= a) & (lead_h <= b)
                p, t, sr, rh = (x[:, v, :, j] for v in range(4))
                frames.append(pd.DataFrame({
                    "station": s, "date": init.astype("datetime64[D]"), "lead": k,
                    "f_precip": (p[:, w > 0] * w[w > 0]).sum(1) * 3600.0,
                    "f_tmax": t[:, inst].max(1), "f_tmin": t[:, inst].min(1),
                    "f_solar": (sr[:, w > 0] * w[w > 0]).sum(1) * 3600.0 / 1e6,
                    "f_rh": rh[:, inst].mean(1)}))
    return pd.concat(frames, ignore_index=True)
