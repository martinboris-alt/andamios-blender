"""Recortes (huecos) en el andamio: los cuatro casos y sus reglas de montaje.

Recorrido recto de 15 m → 5 vanos de 3 m (nodos 0..5), 4 plantas de 2 m.
"""
import os
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))

from andamios_core import ScaffoldParams, generate_parts  # noqa: E402

PTS = [(0, 0, 0), (15, 0, 0)]


def gen(cuts, **kw):
    kw.setdefault("floor_count", 4)
    parts, stats = generate_parts(PTS, ScaffoldParams(cutouts=cuts, **kw))
    return {p.name: p for p in parts}, stats


def names(parts, prefix):
    return {n for n in parts if n.startswith(prefix)}


def pole_span(parts, node, row="F"):
    """(z mín, z máx) de los tubos del poste `node` (fila F/B)."""
    zs = []
    for n, p in parts.items():
        if n.startswith(f"Pole_{row}") and n[8:11] == f"{node:03d}" and p.kind == "tube":
            zs += [p.geom["p1"][2], p.geom["p2"][2]]
    return (min(zs), max(zs)) if zs else None


def decks(parts, f, i):
    return {n for n in parts if n.startswith(f"Deck_F{f}_{i:03d}_")}


def test_no_cutouts_no_extra_stats():
    _, stats = gen([])
    assert "warnings" not in stats and "cutout_cells" not in stats


def test_stepped_top_removed():
    """Escalonado: quitar las plantas 3–4 de los vanos 3–4."""
    parts, stats = gen([{"s0": 9, "s1": 15, "f0": 3, "f1": 4}])
    for i in (3, 4):
        assert not decks(parts, 3, i) and not decks(parts, 4, i)
        assert decks(parts, 2, i)
    assert decks(parts, 4, 2)
    # Postes de los nodos 4 y 5 terminan a 2 plantas + 1 m de barandilla
    lo, hi = pole_span(parts, 5)
    assert lo == pytest.approx(0.0, abs=1e-6) and hi == pytest.approx(5.0, abs=0.05)
    assert pole_span(parts, 3)[1] == pytest.approx(9.0, abs=0.05)
    # Barandilla de cierre en el escalón (nodo 3, plantas 3 y 4)
    assert names(parts, "Rail_E_top_F3_003") and names(parts, "Rail_E_top_F4_003")
    assert len(stats["cutout_cells"]) == 4


def test_full_height_cut_splits_in_two():
    """Corte a todo lo alto del vano 2: dos andamios independientes."""
    parts, _ = gen([{"s0": 6, "s1": 9, "f0": 1, "f1": 4}])
    assert not [n for n in parts if "_002" in n and n.startswith(("Deck_", "Ledger_F_", "Ledger_B_",
                                                                   "Rail_F_", "Rail_B_", "Toe_F_"))]
    # Los dos bordes del corte llevan barandilla transversal en todas las plantas
    for f in range(1, 5):
        assert names(parts, f"Rail_E_top_F{f}_002") and names(parts, f"Rail_E_top_F{f}_003")
    # Los postes del borde siguen llegando al suelo
    assert pole_span(parts, 2)[0] == pytest.approx(0.0, abs=1e-6)


def test_bottom_hole_gets_bridge_girder():
    """Hueco abajo (vanos 1–3, plantas 1–2) con andamio encima → viga puente."""
    parts, stats = gen([{"s0": 3, "s1": 12, "f0": 1, "f1": 2}], jack_height=0.3)
    assert stats["girders"] == 1
    girder = names(parts, "Girder_")
    assert girder and {n[:8] for n in girder} == {"Girder_F", "Girder_B"}
    # Cordón superior en el nivel 2 (4 m) sustituye al travesaño longitudinal
    assert not names(parts, "Ledger_F_F2_002")
    top = parts["Girder_F_002_top"].geom
    assert top["p1"][2] == pytest.approx(4.0) and top["p2"][2] == pytest.approx(4.0)
    # Postes interiores colgados de la viga; los extremos, al suelo
    assert pole_span(parts, 2)[0] == pytest.approx(4.0, abs=1e-6)
    assert pole_span(parts, 3)[0] == pytest.approx(4.0, abs=1e-6)
    assert pole_span(parts, 1)[0] == pytest.approx(0.0, abs=1e-6)
    assert pole_span(parts, 4)[0] == pytest.approx(0.0, abs=1e-6)
    assert not names(parts, "Jack_F__002") and not names(parts, "Jack_F__003") and names(parts, "Jack_F__001")
    for i in (1, 2, 3):
        assert not decks(parts, 1, i) and not decks(parts, 2, i) and decks(parts, 3, i)
    assert any("Viga puente" in w for w in stats["warnings"])


def test_intermediate_hole_keeps_poles_continuous():
    """Hueco intermedio (vano 2, plantas 2–3): postes seguidos, plataformas arriba y abajo."""
    parts, _ = gen([{"s0": 6, "s1": 9, "f0": 2, "f1": 3}])
    assert decks(parts, 1, 2) and decks(parts, 4, 2)
    assert not decks(parts, 2, 2) and not decks(parts, 3, 2)
    assert pole_span(parts, 2) == pytest.approx((0.0, 9.0), abs=0.05)
    # Plataforma de la planta 1 bajo el hueco: protegida con barandilla
    assert names(parts, "Rail_F_top_F1_002")


def test_bottom_hole_at_end_removes_hanging_part():
    parts, stats = gen([{"s0": 0, "s1": 3, "f0": 1, "f1": 1}])
    assert not [n for n in parts if n.startswith("Deck_") and "_000_" in n]
    assert pole_span(parts, 0) is None
    assert any("extremo" in w for w in stats["warnings"])
    assert stats["girders"] == 0


def test_cut_snaps_to_whole_bays():
    # Un tramo dentro de un solo vano lo quita entero
    parts, _ = gen([{"s0": 6.2, "s1": 7.0, "f0": 1, "f1": 4}])
    assert not decks(parts, 1, 2)
    # A caballo de dos vanos sin cubrir la mitad de ninguno → sin efecto, con aviso
    parts, stats = gen([{"s0": 2.5, "s1": 3.8, "f0": 1, "f1": 4}])
    assert decks(parts, 1, 0) and decks(parts, 1, 1)
    assert any("ningún vano" in w for w in stats["warnings"])
    # Un tramo que cubre medio vano lo quita entero
    parts, _ = gen([{"s0": 7.4, "s1": 9.0, "f0": 4, "f1": 4}])
    assert not decks(parts, 4, 2)


def test_params_roundtrip():
    p = ScaffoldParams(cutouts=[{"s0": 1.0, "s1": 4.0, "f0": 1, "f1": 2}])
    assert ScaffoldParams.from_dict(p.to_dict()).cutouts == p.cutouts


def test_analysis_with_bridge_girder_is_stable():
    from calc.standalone import run_analysis
    parts, _ = generate_parts(PTS, ScaffoldParams(
        floor_count=4, cutouts=[{"s0": 3, "s1": 12, "f0": 1, "f1": 2}]))
    res = run_analysis(parts)
    assert res["status"]["title"]
    assert float(res["status"]["worst"]) < 5.0


def test_bottom_hole_across_corner_splits_girder():
    """Un hueco inferior que dobla una esquina: dos vigas rectas y la esquina al suelo."""
    pts = [(0, 0, 0), (9, 0, 0), (9, 9, 0)]
    parts, stats = generate_parts(pts, ScaffoldParams(
        floor_count=3, cutouts=[{"s0": 3, "s1": 15, "f0": 1, "f1": 1}]))
    parts = {p.name: p for p in parts}
    assert stats["girders"] == 2
    corner = next(n for n in parts if n.startswith("Pole_FC_003"))
    z = (parts[corner].geom["p1"][2], parts[corner].geom["p2"][2])
    assert min(z) == pytest.approx(0.0, abs=1e-6)


def test_long_girder_warns():
    _, stats = gen([{"s0": 3, "s1": 12, "f0": 1, "f1": 1}])
    assert any("más de" in w for w in stats["warnings"])


def test_point_cut_inside_one_bay():
    parts, _ = gen([{"s0": 7.0, "s1": 7.0, "f0": 2, "f1": 2}])
    assert not decks(parts, 2, 2) and decks(parts, 2, 1)


def test_box_cutout_same_as_range():
    """Una caja (como un cubo de Blender) que tapa el vano 2, plantas 1–2."""
    box = {"box": {"center": (7.5, 0.4, 2.0),
                   "axes": [(1.6, 0, 0), (0, 1.0, 0), (0, 0, 2.1)]}}
    a, sa = gen([box])
    b, sb = gen([{"s0": 6, "s1": 9, "f0": 1, "f1": 2}])
    assert set(a) == set(b) and sa["girders"] == sb["girders"] == 1


def test_rotated_box_and_empty_box_warning():
    import math
    c, s_ = math.cos(math.radians(30)), math.sin(math.radians(30))
    box = {"box": {"center": (7.5, 0.4, 7.0), "axes": [(1.6 * c, 1.6 * s_, 0), (-s_, c, 0), (0, 0, 1.0)]}}
    parts, _ = gen([box])
    assert not decks(parts, 4, 2) and decks(parts, 3, 2)
    _, st = gen([{"box": {"center": (50, 50, 0), "axes": [(1, 0, 0), (0, 1, 0), (0, 0, 1)]}}])
    assert any("no tapa" in w for w in st["warnings"])
