"""Writes each experiment's machine-readable record with enough metadata to reproduce it."""
import hashlib
import json
import platform
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results"
CHARTS = ROOT / "charts"


def save(exp_id: str, script: str, payload: dict, started: float) -> Path:
    RESULTS.mkdir(exist_ok=True)
    src = Path(script).read_bytes()
    payload = {
        "experiment": exp_id,
        "script": Path(script).name,
        "script_sha256": hashlib.sha256(src).hexdigest(),
        "python": sys.version.split()[0],
        "numpy": np.__version__,
        "platform": platform.platform(),
        "runtime_seconds": round(time.time() - started, 2),
        **payload,
    }
    out = RESULTS / f"{exp_id}.json"
    out.write_text(json.dumps(payload, indent=1, default=_default))
    verdicts = {k: v for k, v in payload.get("verdicts", {}).items()}
    print(f"[{exp_id}] wrote {out.name}; verdicts: {verdicts}")
    return out


def _default(o):
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.floating,)):
        return float(o)
    if isinstance(o, np.ndarray):
        return o.tolist()
    return str(o)
