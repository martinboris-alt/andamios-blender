"""Compara el núcleo (`andamios_core`) con una instantánea de Blender.

Uso:
    python tools/compare_snapshot.py snapshot.json [--tol 1e-4]

Para cada caso de `snapshot_cases.CASES` genera las piezas con el núcleo y
comprueba, objeto por objeto (por nombre), colección, tipo de pieza, extremos
de tubos, centro/tamaño/giro de cajas, anillos y vértices de prismas, y las
propiedades personalizadas de las bandejas. Sale con código 1 si hay
diferencias.
"""
import argparse
import json
import os
import sys
from math import atan2, cos, sin

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))

from snapshot_cases import CASES  # noqa: E402

from andamios_core import ScaffoldParams, generate_parts  # noqa: E402


def _apply(m, p):
    x, y, z = p
    return tuple(m[r][0] * x + m[r][1] * y + m[r][2] * z + m[r][3] for r in range(3))


def _bb_minmax(bb):
    xs, ys, zs = zip(*bb)
    return (min(xs), min(ys), min(zs)), (max(xs), max(ys), max(zs))


def _close(a, b, tol):
    return all(abs(x - y) <= tol for x, y in zip(a, b))


def compare_object(obj, part, tol):
    errs = []
    if obj["collection"] != part.collection:
        errs.append(f"colección {obj['collection']} != {part.collection}")
    m = obj["matrix_world"]
    lo, hi = _bb_minmax(obj["bound_box"])
    g = part.geom
    if part.kind == "tube":
        a = _apply(m, (0.0, 0.0, lo[2]))
        b = _apply(m, (0.0, 0.0, hi[2]))
        d = hi[0] - lo[0]
        if not (_close(a, g["p1"], tol) and _close(b, g["p2"], tol)) and \
           not (_close(a, g["p2"], tol) and _close(b, g["p1"], tol)):
            errs.append(f"extremos {a},{b} != {g['p1']},{g['p2']}")
        if abs(d - g["diameter"]) > max(tol, g["diameter"] * 0.02):
            errs.append(f"diámetro {d} != {g['diameter']}")
    elif part.kind == "box":
        c = (m[0][3], m[1][3], m[2][3])
        size = tuple(h - l for l, h in zip(lo, hi))
        yaw = atan2(m[1][0], m[0][0])
        if not _close(c, g["center"], tol):
            errs.append(f"centro {c} != {g['center']}")
        if not _close(size, g["size"], tol):
            errs.append(f"tamaño {size} != {g['size']}")
        dy = abs(atan2(sin(yaw - g["yaw"]), cos(yaw - g["yaw"])))
        if dy > 1e-3 and abs(dy - 3.14159265) > 1e-3:
            errs.append(f"giro {yaw} != {g['yaw']}")
    elif part.kind == "ring":
        c = (m[0][3], m[1][3], m[2][3])
        if not _close(c, g["center"], tol):
            errs.append(f"centro {c} != {g['center']}")
        if abs((hi[0] - lo[0]) - g["outer_diameter"]) > 1e-3:
            errs.append("diámetro exterior")
    elif part.kind == "prism":
        wlo = _apply(m, lo)
        whi = _apply(m, hi)
        pts = list(g["bottom"]) + list(g["top"])
        plo, phi = _bb_minmax(pts)
        if not (_close(wlo, plo, tol) and _close(whi, phi, tol)):
            errs.append(f"caja envolvente {wlo},{whi} != {plo},{phi}")
    for k, v in obj["custom"].items():
        if not k.startswith("andamio_"):
            continue
        pv = part.meta.get(k)
        if isinstance(v, float) or isinstance(pv, float):
            if pv is None or abs(float(v) - float(pv)) > 1e-2:
                errs.append(f"meta {k}: {v} != {pv}")
        elif v != pv and not (isinstance(v, int) and bool(v) == pv):
            errs.append(f"meta {k}: {v} != {pv}")
    return errs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("snapshot")
    ap.add_argument("--tol", type=float, default=1e-4)
    args = ap.parse_args()
    with open(args.snapshot, encoding="utf-8") as f:
        snap = json.load(f)
    total_bad = 0
    for name, case in CASES.items():
        params = ScaffoldParams.from_dict(case["params"])
        params.ladder_positions = list(case.get("ladder_positions", []))
        parts, stats = generate_parts(case["points"], params)
        by_name = {p.name: p for p in parts}
        objs = snap[name]["objects"]
        names_snap = {o["name"] for o in objs}
        missing = sorted(names_snap - set(by_name))
        extra = sorted(set(by_name) - names_snap)
        bad = []
        for o in objs:
            p = by_name.get(o["name"])
            if p is None:
                continue
            e = compare_object(o, p, args.tol)
            if e:
                bad.append((o["name"], e))
        stat_diff = {k: (v, stats.get(k)) for k, v in snap[name]["stats"].items()
                     if not (isinstance(v, (int, float)) and abs(v - (stats.get(k) or 0)) < 1e-3)
                     and v != stats.get(k)}
        ok = not (missing or extra or bad or stat_diff)
        print(f"{'OK ' if ok else 'ERR'} {name}: {len(objs)} objetos, "
              f"faltan {len(missing)}, sobran {len(extra)}, distintos {len(bad)}, "
              f"stats distintos {len(stat_diff)}")
        for n in missing[:5]:
            print("   falta:", n)
        for n in extra[:5]:
            print("   sobra:", n)
        for n, e in bad[:8]:
            print("   ", n, "→", "; ".join(e))
        if stat_diff:
            print("    stats:", stat_diff)
        total_bad += 0 if ok else 1
    sys.exit(1 if total_bad else 0)


if __name__ == "__main__":
    main()
