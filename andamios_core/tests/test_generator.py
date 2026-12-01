"""Tests del núcleo geométrico (sin Blender).

La referencia `data/golden_parts.json.gz` se generó con el núcleo después de
comprobar, pieza a pieza, que coincide con el add-on v0.7.15 dentro de
Blender 5.1 (tools/blender_snapshot.py + tools/compare_snapshot.py).
"""
import gzip
import json
import os
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))

from snapshot_cases import CASES  # noqa: E402
from make_core_golden import build  # noqa: E402

from andamios_core import (  # noqa: E402
    COLLECTIONS, Part, ScaffoldParams, Vector, generate_parts,
)
from andamios_core.catalog import bay_lengths_for_segment, BAY_LENGTH_CATALOGS  # noqa: E402

with gzip.open(os.path.join(HERE, "data", "golden_parts.json.gz"), "rt", encoding="utf-8") as _f:
    GOLDEN = json.load(_f)


def _close(a, b, tol=1e-4):
    if isinstance(a, (int, float)) and not isinstance(a, bool):
        return abs(a - b) <= tol
    if isinstance(a, list):
        return len(a) == len(b) and all(_close(x, y, tol) for x, y in zip(a, b))
    if isinstance(a, dict):
        return a.keys() == b.keys() and all(_close(a[k], b[k], tol) for k in a)
    return a == b


@pytest.fixture(scope="module")
def current():
    return build()


@pytest.mark.parametrize("case", sorted(CASES))
def test_matches_golden(case, current):
    exp = GOLDEN[case]
    got = current[case]
    assert [p["name"] for p in got["parts"]] == [p["name"] for p in exp["parts"]]
    bad = [g["name"] for g, e in zip(got["parts"], exp["parts"]) if not _close(g, e)]
    assert not bad, f"{len(bad)} piezas distintas, p. ej. {bad[:5]}"
    assert _close(got["stats"], exp["stats"], 1e-3)


def test_requires_two_points():
    with pytest.raises(RuntimeError):
        generate_parts([(0, 0, 0)], ScaffoldParams())


def test_coincident_points_rejected():
    with pytest.raises(RuntimeError):
        generate_parts([(0, 0, 0), (0, 0, 0)], ScaffoldParams())


def test_straight_scaffold_basic_counts():
    parts, stats = generate_parts([(0, 0, 0), (8, 0, 0)], ScaffoldParams())
    assert stats["bays"] == 3            # GENERIC: 8 m = 3,0 + 3,0 + 2,0
    cols = {p.collection for p in parts}
    assert cols <= set(COLLECTIONS)
    poles = [p for p in parts if p.name.startswith("Pole_")]
    assert len(poles) == stats["poles"] == 2 * (stats["bays"] + 1)
    # Todos los postes son verticales y miden altura total + 1 m de barandilla
    for p in poles:
        (x1, y1, z1), (x2, y2, z2) = p.endpoints()
        assert abs(x1 - x2) < 1e-9 and abs(y1 - y2) < 1e-9
        assert abs((z2 - z1) - (stats["total_height"] + 1.0)) < 1e-9


def test_scaffold_on_left_side_of_path():
    parts, _ = generate_parts([(0, 0, 0), (5, 0, 0)], ScaffoldParams(add_ladders=False))
    back = [p for p in parts if p.name.startswith("Pole_B")]
    assert back and all(abs(p.geom["p1"][1] - 0.732) < 1e-6 for p in back)


def test_deck_meta_from_catalog():
    parts, _ = generate_parts([(0, 0, 0), (3, 0, 0)], ScaffoldParams(add_ladders=False))
    decks = [p for p in parts if p.name.startswith("Deck_")]
    assert decks
    assert all(p.meta.get("andamio_deck_id", "").startswith("Deck_Steel_032") for p in decks)


def test_part_roundtrip_dict():
    parts, _ = generate_parts([(0, 0, 0), (4, 0, 0), (4, 3, 0)], ScaffoldParams())
    for p in parts[:50] + parts[-50:]:
        q = Part.from_dict(json.loads(json.dumps(p.to_dict())))
        assert q.name == p.name and q.kind == p.kind
        assert _close(json.loads(json.dumps(q.geom)), json.loads(json.dumps(p.geom)))


def test_bay_lengths_layher():
    pieces = bay_lengths_for_segment(8.0, BAY_LENGTH_CATALOGS["LAYHER"])
    assert abs(sum(pieces) - 8.0) < 1e-9


def test_vector_ops():
    a = Vector((1, 2, 3))
    b = Vector((4, 5, 6))
    assert (a + b) == (5, 7, 9)
    assert (b - a) == (3, 3, 3)
    assert abs(Vector((3, 4, 0)).length - 5) < 1e-12
    assert a.dot(b) == 32
    assert a.cross(b) == (-3, 6, -3)
    c = a.copy()
    c.z = 0
    assert a.z == 3 and c.z == 0
