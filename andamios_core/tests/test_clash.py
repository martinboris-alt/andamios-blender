"""Choques: de celdas que chocan a cajas de recorte equivalentes."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))

from andamios_core import ScaffoldParams, generate_scaffold  # noqa: E402
from andamios_core.clash import box_corners, cell_box, clash_boxes  # noqa: E402
from andamios_core.parts import PartsBuilder  # noqa: E402


def grid(pts, **kw):
    cells = []
    b = PartsBuilder()
    generate_scaffold(pts, ScaffoldParams(**kw), b, cells_out=cells)
    return cells, {p.name for p in b.parts}


def regen(pts, boxes, **kw):
    b = PartsBuilder()
    st = generate_scaffold(pts, ScaffoldParams(cutouts=[{"box": x} for x in boxes], **kw), b)
    return st


def test_grid_covers_all_cells():
    cells, _ = grid([(0, 0, 0), (15, 0, 0)], floor_count=3)
    assert len(cells) == 5 * 3
    c = next(c for c in cells if c["bay"] == 2 and c["floor"] == 2)
    assert c["z0"] == 2.0 and c["z1"] == 4.0 and len(c["quad"]) == 4


def test_cells_out_does_not_change_output():
    pts = [(0, 0, 0), (9, 0, 0), (9, 6, 0)]
    _, a = grid(pts, floor_count=3)
    b = PartsBuilder()
    generate_scaffold(pts, ScaffoldParams(floor_count=3), b)
    assert a == {p.name for p in b.parts}


def test_clash_boxes_remove_exactly_those_cells():
    pts = [(0, 0, 0), (9, 0, 0), (9, 9, 0)]
    cells, _ = grid(pts, floor_count=4)
    hit = {(1, 2), (1, 3), (2, 2), (2, 3), (4, 4)}     # bloque 2×2 + una celda suelta
    boxes = clash_boxes(cells, hit)
    assert len(boxes) == 2
    st = regen(pts, boxes, floor_count=4)
    got = {(i, f) for i in range(6) for f in range(1, 5)
           if any(abs(z0 - ((f - 1) * 2.0)) < 1e-6 and _same_quad(q, i, cells)
                  for q, z0, _ in st["cutout_cells"])}
    assert got == hit


def test_clash_boxes_split_at_corner():
    pts = [(0, 0, 0), (9, 0, 0), (9, 9, 0)]
    cells, _ = grid(pts, floor_count=2)
    seg_of = {c["bay"]: c["segment"] for c in cells}
    a = max(b for b, s in seg_of.items() if s == 0)
    boxes = clash_boxes(cells, {(a, 1), (a + 1, 1)})
    assert len(boxes) == 2


def test_cell_box_inset():
    cells, _ = grid([(0, 0, 0), (15, 0, 0)], floor_count=1)
    box = cell_box(cells[0], inset=0.05)
    zs = [p[2] for p in box_corners(box)]
    assert abs(min(zs) - 0.05) < 1e-9 and abs(max(zs) - 1.95) < 1e-9


def _same_quad(q, i, cells):
    c = next(c for c in cells if c["bay"] == i)
    return all(abs(a[0] - b[0]) < 1e-6 and abs(a[1] - b[1]) < 1e-6 for a, b in zip(q, c["quad"]))
