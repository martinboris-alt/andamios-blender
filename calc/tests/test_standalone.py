"""Flujo completo sin Blender: núcleo → cálculo FEM, BOM y plano CAD."""
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from andamios_core import ScaffoldParams, generate_parts  # noqa: E402

from calc import extract_model, standalone  # noqa: E402

pytest.importorskip("Pynite")

POINTS = [(0.0, 0.0, 0.0), (6.0, 0.0, 0.0), (6.0, 4.0, 0.0)]


@pytest.fixture(scope="module")
def parts():
    return generate_parts(POINTS, ScaffoldParams())[0]


def test_extract_from_parts_has_structural_members(parts):
    model = extract_model.extract_from_parts(parts)
    types = {m.member_type for m in model.members.values()}
    assert {"pole", "ledger", "brace"} <= types
    assert model._extract_summary["accepted"] == len(model.members)


def test_run_analysis(parts):
    res = standalone.run_analysis(parts)
    assert res["status"]["level"] in ("ok", "warning", "fail")
    assert res["status"]["n_total"] == len(res["checks"]) > 0
    assert all(u >= 0 for u in res["utilization"].values())


def test_bom_and_cad(parts, tmp_path):
    groups, summary = standalone.bom_from_parts(parts)
    assert summary["total_pieces"] > 0 and summary["total_weight_kg"] > 0
    path = standalone.write_bom_html(str(tmp_path / "bom.html"), parts)
    assert os.path.getsize(path) > 1000
    html, n = standalone.cad_sheets_html(parts, POINTS, ScaffoldParams())
    assert n == 3                       # resumen + 2 tramos
    assert html.count("<svg") >= 3


def test_analysis_with_facade_ties_is_stable():
    """Con anclajes a fachada el punto de pared se apoya automáticamente
    (antes el solver daba "Unstable node(s)")."""
    from calc.pipeline import auto_add_tie_wall_supports

    p = ScaffoldParams(add_ties=True, floor_count=4)
    parts, _ = generate_parts([(0, 0, 0), (10, 0, 0)], p)

    model = extract_model.extract_from_parts(parts)
    n_ties = sum(1 for m in model.members.values() if m.member_type == "tie")
    assert n_ties > 0
    # Un apoyo por anclaje (extremo de fachada), nunca en el poste
    assert auto_add_tie_wall_supports(model) == n_ties
    assert auto_add_tie_wall_supports(model) == 0   # idempotente

    res = standalone.run_analysis(parts, {"apply_wind": True})
    assert res["results"] is not None
    assert any("Tie" in k for k in res["utilization"])
    no_ties = standalone.run_analysis(
        generate_parts([(0, 0, 0), (10, 0, 0)],
                       ScaffoldParams(add_ties=False, floor_count=4))[0],
        {"apply_wind": True})
    # Los anclajes rigidizan: el desplazamiento máximo no aumenta
    assert (res["deflections"]["worst_disp_m"]
            <= no_ties["deflections"]["worst_disp_m"] + 1e-9)
