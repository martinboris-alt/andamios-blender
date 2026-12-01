"""Flujo de cálculo y exportación sin Blender (para la app de escritorio).

Equivale a lo que hacen los operadores de `calc/ui.py`, pero a partir de las
piezas del núcleo (`andamios_core.Part`):

- `run_analysis(parts, options)`  → modelo, resultados, comprobaciones y resumen
- `bom_from_parts(parts)`          → grupos y resumen del BOM
- `write_bom_html(path, parts)`    → BOM HTML
- `cad_sheets_html(parts, points, params, ...)` → plano CAD A3 multihoja (HTML/SVG)
"""

from __future__ import annotations

from typing import Mapping, Optional, Sequence

DEFAULT_OPTIONS = {
    "apply_service": True,
    "service_class": "Q3",
    "deck_width": 0.732,
    "apply_wind": True,
    "wind_zone": "A",
    "wind_terrain": "II",
    "apply_imperfections": True,
    "apply_guardrail": False,
    "combo": "ULS_LeadL",
}


def default_options(**overrides) -> dict:
    opts = dict(DEFAULT_OPTIONS)
    opts.update(overrides)
    return opts


def run_analysis(parts, options: Optional[Mapping] = None, *, max_failures: int = 20) -> dict:
    """Extrae el modelo FEM de las piezas, resuelve y comprueba.

    Devuelve un dict con: model, results, checks, status (de
    `pipeline.format_status_message`), deflections (resumen), failures
    (lista de elementos críticos con diagnóstico) y utilization
    (`{member_id: util}`)."""
    from . import extract_model
    from .pipeline import (
        build_and_solve, compute_member_deflections, deflection_summary,
        diagnose_failure, format_status_message,
    )

    options = default_options(**dict(options or {}))
    model = extract_model.extract_from_parts(parts)
    if not model.members:
        raise RuntimeError("No hay barras estructurales: genera primero el andamio.")
    results, checks = build_and_solve(model, options)
    status = format_status_message(checks, options)
    deflections = compute_member_deflections(model, results)

    failures = []
    for cr in sorted(checks.values(), key=lambda c: c.utilization, reverse=True):
        if cr.utilization < 0.85 or len(failures) >= max_failures:
            break
        mem = model.members.get(cr.member)
        mtype = mem.member_type if mem else None
        diag = diagnose_failure(cr, member_type=mtype)
        entry = {"member_id": cr.member, "utilization": float(cr.utilization),
                 "member_type": mtype or "", **diag}
        if mem is not None:
            ni, nj = model.nodes.get(mem.i_node), model.nodes.get(mem.j_node)
            if ni is not None and nj is not None:
                entry["coords"] = ((ni.x + nj.x) / 2, (ni.y + nj.y) / 2, (ni.z + nj.z) / 2)
        failures.append(entry)

    return {
        "model": model,
        "results": results,
        "checks": checks,
        "status": status,
        "deflections": deflection_summary(deflections),
        "failures": failures,
        "utilization": {mid: float(c.utilization) for mid, c in checks.items()},
        "options": options,
    }


def bom_from_parts(parts):
    from . import bom
    items = bom.enumerate_parts(parts)
    groups = bom.aggregate_bom(items)
    return groups, bom.summarize_bom(groups)


def write_bom_html(path: str, parts, **kwargs) -> str:
    from . import bom_report
    groups, summary = bom_from_parts(parts)
    return bom_report.write_bom_html(path, groups, summary, **kwargs)


def floor_heights(params) -> list:
    """Cotas Z de cada planta: base_z, base_z + h, …"""
    base = float(getattr(params, "base_z", 0.0))
    h = float(getattr(params, "floor_height", 2.0))
    n = int(getattr(params, "floor_count", 1))
    return [base + i * h for i in range(n + 1)]


def validation_from_analysis(analysis: Optional[dict]) -> Optional[dict]:
    """Bloque de validación del cajetín a partir de `run_analysis`."""
    if not analysis:
        return None
    st = analysis["status"]
    opts = analysis.get("options", {})
    status_map = {
        "ok": "✓ ANDAMIO SEGURO",
        "warning": "⚠ MARGEN AJUSTADO",
        "fail": "✗ NO CUMPLE",
    }
    delta_mm = float(analysis.get("deflections", {}).get("worst_disp_m", 0.0) or 0.0) * 1000.0
    details = (f"util max {float(st['worst']):.2f} · δ máx {delta_mm:.0f} mm · "
               f"{int(st['n_failed'])}/{int(st['n_total'])} fallos · "
               f"{opts.get('combo', '')} · {opts.get('service_class', '')} · "
               f"viento {opts.get('wind_zone', '')}")
    return {
        "level": st["level"], "status_text": status_map.get(st["level"], "?"),
        "details": details, "util_max": float(st["worst"]), "delta_max_mm": delta_mm,
        "n_total": int(st["n_total"]), "n_failed": int(st["n_failed"]),
    }


def cad_sheets_html(parts, points: Sequence, params, *, analysis: Optional[dict] = None,
                    project_name: str = "Andamio multidireccional",
                    drawing_title: str = "PLANO GENERAL DE MONTAJE",
                    author: str = "") -> tuple:
    """Genera el plano CAD A3 multihoja. Devuelve `(html, n_hojas)`."""
    from . import cad_plan
    from .parts_adapter import as_objects

    objs = as_objects(parts)
    lines_3d = cad_plan.extract_scaffold_lines_3d(None, objects=objs)
    if not lines_3d:
        raise RuntimeError("No hay tubos estructurales que dibujar.")
    _groups, summary = bom_from_parts(parts)
    ref_points = [tuple(map(float, p)) for p in points]
    sheets = cad_plan.generate_cad_sheets(
        lines_3d, summary,
        paper="A3", orientation="landscape",
        project_name=project_name, drawing_title=drawing_title, author=author,
        reference_points_3d=ref_points,
        floor_heights=floor_heights(params),
        pole_x_levels=cad_plan.extract_pole_levels(lines_3d, axis=0),
        pole_y_levels=cad_plan.extract_pole_levels(lines_3d, axis=1),
        validation=validation_from_analysis(analysis),
        path_points_3d=ref_points,
        functional_elements_3d=cad_plan.extract_functional_elements_3d(None, objects=objs),
    )
    html = cad_plan.wrap_sheets_in_html(sheets, paper="A3", orientation="landscape",
                                        title=project_name)
    return html, len(sheets)
