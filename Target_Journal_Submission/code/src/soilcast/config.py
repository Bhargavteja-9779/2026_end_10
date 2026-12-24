"""Configuration loading: base.yaml overlaid with mode-specific settings."""
from __future__ import annotations
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]


def _merge(a: dict, b: dict) -> dict:
    out = dict(a)
    for k, v in b.items():
        out[k] = _merge(a[k], v) if isinstance(v, dict) and isinstance(a.get(k), dict) else v
    return out


def load(mode: str = "full") -> dict:
    cfg = yaml.safe_load((ROOT / "config" / "base.yaml").read_text())
    f = ROOT / "config" / f"{mode}.yaml"
    if f.exists():
        cfg = _merge(cfg, yaml.safe_load(f.read_text()) or {})
    cfg["mode"] = mode
    return cfg
