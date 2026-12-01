"""Regenera `andamios_core/tests/data/golden_parts.json.gz`.

Sólo debe ejecutarse cuando un cambio de geometría sea intencionado y se haya
revisado (idealmente comparando antes con Blender con
`tools/blender_snapshot.py` + `tools/compare_snapshot.py`).
"""
import gzip
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))

from snapshot_cases import CASES  # noqa: E402

from andamios_core import ScaffoldParams, generate_parts  # noqa: E402


def _round(v):
    if isinstance(v, float):
        return round(v, 5)
    if isinstance(v, (list, tuple)):
        return [_round(x) for x in v]
    if isinstance(v, dict):
        return {k: _round(x) for k, x in v.items()}
    return v


def build():
    out = {}
    for name, case in CASES.items():
        params = ScaffoldParams.from_dict(case["params"])
        params.ladder_positions = list(case.get("ladder_positions", []))
        parts, stats = generate_parts(case["points"], params)
        out[name] = {"stats": _round(stats), "parts": [_round(p.to_dict()) for p in parts]}
    return out


if __name__ == "__main__":
    path = os.path.join(ROOT, "andamios_core", "tests", "data", "golden_parts.json.gz")
    with gzip.open(path, "wt", encoding="utf-8") as f:
        json.dump(build(), f, sort_keys=True, ensure_ascii=False)
    print("[golden] escrito", path, os.path.getsize(path), "bytes")
