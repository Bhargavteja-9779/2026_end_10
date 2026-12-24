"""Download USDA NRCS SCAN daily data through the public AWDB REST API (U.S. public domain)."""
from __future__ import annotations
import json
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

API = "https://wcc.sc.egov.usda.gov/awdbRestApi/services/v1"
ELEM = {"SMS:-2": "sm5", "SMS:-4": "sm10", "SMS:-8": "sm20", "SMS:-20": "sm50", "SMS:-40": "sm100",
        "STO:-2": "st5", "STO:-4": "st10", "STO:-8": "st20",
        "PRCP": "precip", "TMAX": "tmax", "TMIN": "tmin", "SRADV": "solar", "RHUMV": "rh"}


def _get(path: str, **q) -> object:
    url = f"{API}/{path}?" + urllib.parse.urlencode(q, safe=":,*")
    for k in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(
                    url, headers={"User-Agent": "soilcast-research/1.0"}), timeout=120) as r:
                return json.load(r)
        except Exception:
            if k == 3:
                raise
            time.sleep(2 ** k)


def download(raw: Path, y0: int, end: str, workers: int = 4) -> None:
    raw.mkdir(parents=True, exist_ok=True)
    st = _get("stations", stationTriplets="*:*:SCAN", activeOnly="true")
    st = [s for s in st if s["stateCode"] not in ("AK", "HI", "PR", "VI", "AQ")]
    (raw / "stations.json").write_text(json.dumps(st))

    def one(s):
        f = raw / (s["stationTriplet"].replace(":", "_") + ".json")
        if f.exists():
            return
        d = _get("data", stationTriplets=s["stationTriplet"], elements=",".join(ELEM),
                 duration="DAILY", beginDate=f"{y0}-01-01", endDate=end)
        f.write_text(json.dumps(d))

    with ThreadPoolExecutor(workers) as ex:
        list(ex.map(one, st))


def parse(raw: Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    st = pd.DataFrame(json.loads((raw / "stations.json").read_text()))
    out = []
    for t in st["stationTriplet"]:
        d = json.loads((raw / (t.replace(":", "_") + ".json")).read_text())
        if not d:
            continue
        cols = {}
        for e in d[0]["data"]:
            m = e["stationElement"]
            if m.get("ordinal", 1) != 1:
                continue
            key = m["elementCode"] + (f":{m['heightDepth']}" if m["elementCode"] in ("SMS", "STO") else "")
            if key not in ELEM:
                continue
            s = pd.Series({v["date"]: v.get("value") for v in e["values"]}, dtype="float64")
            cols[ELEM[key]] = s
        if not cols:
            continue
        x = pd.DataFrame(cols)
        x.index = pd.to_datetime(x.index)
        x["station"] = "SCAN_" + t.split(":")[0]
        out.append(x.rename_axis("date").reset_index())
    df = pd.concat(out, ignore_index=True)
    for c in ELEM.values():
        if c not in df:
            df[c] = np.nan
    for c in ("tmax", "tmin", "st5", "st10", "st20"):
        df[c] = (df[c] - 32) / 1.8                       # degF -> degC
    df["precip"] *= 25.4                                  # inch -> mm
    df["solar"] *= 0.0864                                 # W m-2 -> MJ m-2 day-1
    for c in ("sm5", "sm10", "sm20", "sm50", "sm100"):
        df[c] /= 100.0                                    # percent -> m3 m-3
    meta = pd.DataFrame({"station": "SCAN_" + st["stationId"].astype(str), "name": st["name"],
                         "lat": st["latitude"], "lon": st["longitude"],
                         "tz": st["dataTimeZone"], "network": "SCAN"})
    keep = ["station", "date", "tmax", "tmin", "precip", "solar", "rh",
            "sm5", "sm10", "sm20", "sm50", "sm100", "st5", "st10", "st20"]
    return df[keep], meta
