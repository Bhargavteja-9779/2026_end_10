"""Download and parse USCRN/USRCRN daily files (NOAA NCEI, U.S. public domain)."""
from __future__ import annotations
import re
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

BASE = "https://www.ncei.noaa.gov/pub/data/uscrn/products/daily01"
COLS = ["wban", "date", "crx", "lon", "lat", "tmax", "tmin", "tmean", "tavg", "precip", "solar",
        "sur_type", "sur_max", "sur_min", "sur_avg", "rh_max", "rh_min", "rh",
        "sm5", "sm10", "sm20", "sm50", "sm100", "st5", "st10", "st20", "st50", "st100"]
NUM = [c for c in COLS if c not in ("wban", "date", "crx", "sur_type")]


def _fetch(url: str, tries: int = 4) -> bytes:
    for k in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "soilcast-research/1.0"})
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.read()
        except Exception:
            if k == tries - 1:
                raise
            time.sleep(2 ** k)
    raise RuntimeError(url)


def download(raw: Path, y0: int, y1: int, workers: int = 8) -> None:
    raw.mkdir(parents=True, exist_ok=True)
    jobs = []
    for y in range(y0, y1 + 1):
        html = _fetch(f"{BASE}/{y}/").decode()
        for f in sorted(set(re.findall(r"CRND0103-\d{4}-[A-Za-z0-9_\-\.]+?\.txt", html))):
            if f.split("-")[2][:3] in ("AK_", "HI_", "SA_", "ON_"):   # contiguous U.S. only
                continue
            if not (raw / f).exists():
                jobs.append((f"{BASE}/{y}/{f}", raw / f))

    def one(j):
        data = _fetch(j[0])
        tmp = j[1].with_suffix(".tmp")
        tmp.write_bytes(data)
        tmp.rename(j[1])

    with ThreadPoolExecutor(workers) as ex:
        list(ex.map(one, jobs))


def parse(raw: Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return (daily observations, station table). Missing codes (-9999, -99) become NaN."""
    frames = []
    for f in sorted(raw.glob("CRND0103-*.txt")):
        d = pd.read_csv(f, sep=r"\s+", header=None, names=COLS, dtype={"wban": str, "crx": str})
        d["name"] = f.stem.split("-", 2)[2]
        frames.append(d)
    df = pd.concat(frames, ignore_index=True)
    df["date"] = pd.to_datetime(df["date"].astype(str), format="%Y%m%d")
    for c in NUM:
        v = pd.to_numeric(df[c], errors="coerce").astype("float32")
        bad = v <= (-90 if c.startswith("sm") else -999)
        df[c] = v.mask(bad)
    df["station"] = "CRN_" + df["wban"]
    st = (df.sort_values("date").groupby("station")
          .agg(name=("name", "last"), lat=("lat", "last"), lon=("lon", "last")).reset_index())
    st["network"] = "USCRN"
    # USCRN days are local standard time; offset from nearest standard meridian is taken from longitude
    # and corrected with the published LST/UTC offset (see data_gfs.utc_offset).
    keep = ["station", "date", "tmax", "tmin", "precip", "solar", "rh",
            "sm5", "sm10", "sm20", "sm50", "sm100", "st5", "st10", "st20"]
    return df[keep].drop_duplicates(["station", "date"]), st
