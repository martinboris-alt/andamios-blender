"""Paridad de los extractores de calc/ entre Blender y el núcleo.

    blender -b --factory-startup --python tools/calc_parity.py -- salida.json   (dentro de Blender)
    python tools/calc_parity.py --compare salida.json                           (fuera de Blender)

Dentro de Blender vuelca, para cada caso de `snapshot_cases`, el modelo FEM
(`extract_from_scene`), los items del BOM, las líneas del plano CAD y los
elementos funcionales. Fuera de Blender calcula lo mismo desde las piezas del
núcleo y lo compara.
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))

from snapshot_cases import CASES  # noqa: E402


def _r(v, n=4):
    if isinstance(v, float):
        return round(v, n)
    if isinstance(v, (list, tuple)):
        return [_r(x, n) for x in v]
    if isinstance(v, dict):
        return {k: _r(x, n) for k, x in v.items()}
    return v


def _summ(model, items, lines, func):
    nodes = sorted(_r([n.x, n.y, n.z], 3) for n in model.nodes.values())
    members = sorted((m.id, m.member_type) for m in model.members.values())
    lines = sorted((ln["name"], ln["category"], _r(list(ln["p1"]), 3), _r(list(ln["p2"]), 3))
                   for ln in lines)
    items = sorted(json.dumps(_r(it, 3), sort_keys=True) for it in items)
    func = sorted(json.dumps(_r(f, 3), sort_keys=True) for f in func)
    return {"nodes": nodes, "members": members, "items": items, "lines": lines, "func": func}


def from_core(case):
    from andamios_core import ScaffoldParams, generate_parts
    from calc import bom, cad_plan, extract_model
    from calc.parts_adapter import as_objects
    params = ScaffoldParams.from_dict(case["params"])
    params.ladder_positions = list(case.get("ladder_positions", []))
    parts, _ = generate_parts(case["points"], params)
    objs = as_objects(parts)
    return _summ(extract_model.extract_from_parts(parts), bom.enumerate_parts(parts),
                 cad_plan.extract_scaffold_lines_3d(None, objects=objs),
                 cad_plan.extract_functional_elements_3d(None, objects=objs))


def in_blender(out_path):
    import bpy
    sys.argv = [sys.argv[0]]
    import blender_snapshot as bs  # noqa: E402
    bs.addon.register()
    from calc import bom, cad_plan, extract_model
    res = {}
    for name, case in CASES.items():
        bs.run_case(name, case)
        sc = bpy.context.scene
        res[name] = _summ(extract_model.extract_from_scene(sc), bom.enumerate_scaffold_objects(sc),
                          cad_plan.extract_scaffold_lines_3d(sc),
                          cad_plan.extract_functional_elements_3d(sc))
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(res, f)


def _lines_equivalent(a, b, tol=2e-3):
    """Mismas líneas salvo redondeo (<= 2 mm) y salvo empates de eje en piezas
    cuadradas (p. ej. plataformas de esquina de depth×depth): ahí basta con que
    coincidan el punto medio y la longitud."""
    if len(a) != len(b):
        return False
    bm = {x[0]: x for x in b}
    for la in a:
        lb = bm.get(la[0])
        if lb is None or la[1] != lb[1]:
            return False
        (p1, p2), (q1, q2) = (la[2], la[3]), (lb[2], lb[3])
        same = all(abs(u - v) <= tol for u, v in zip(p1 + p2, q1 + q2)) or             all(abs(u - v) <= tol for u, v in zip(p1 + p2, q2 + q1))
        if not same:
            mid_a = [(u + v) / 2 for u, v in zip(p1, p2)]
            mid_b = [(u + v) / 2 for u, v in zip(q1, q2)]
            len_a = sum((u - v) ** 2 for u, v in zip(p1, p2)) ** 0.5
            len_b = sum((u - v) ** 2 for u, v in zip(q1, q2)) ** 0.5
            if not (la[0].startswith("Corner_Plank_")
                    and all(abs(u - v) <= tol for u, v in zip(mid_a, mid_b))
                    and abs(len_a - len_b) <= tol):
                return False
    return True


def compare(path):
    with open(path, encoding="utf-8") as f:
        ref = json.load(f)
    bad = 0
    for name, case in CASES.items():
        got = json.loads(json.dumps(from_core(case)))
        diffs = {k: (len(ref[name][k]), len(got[k])) for k in got if got[k] != ref[name][k]}
        if "lines" in diffs and _lines_equivalent(ref[name]["lines"], got["lines"]):
            del diffs["lines"]
        print(("OK " if not diffs else "ERR"), name, {k: len(v) for k, v in got.items()}, diffs or "")
        for k in diffs:
            a = [x for x in ref[name][k] if x not in got[k]][:3]
            b = [x for x in got[k] if x not in ref[name][k]][:3]
            print("   ", k, "solo Blender:", a, "\n    ", k, "solo núcleo:", b)
        bad += bool(diffs)
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    if "--compare" in sys.argv:
        compare(sys.argv[sys.argv.index("--compare") + 1])
    else:
        argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
        in_blender(argv[0] if argv else os.path.join(ROOT, "calc_parity.json"))
