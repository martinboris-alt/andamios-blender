"""Genera una instantánea JSON de lo que produce el add-on dentro de Blender.

Uso (headless):
    blender -b --factory-startup --python tools/blender_snapshot.py -- salida.json

Para cada caso de `snapshot_cases.CASES` crea los empties, ajusta las
propiedades, llama a `generate_scaffold` y vuelca todos los objetos de la
colección `Scaffold`: nombre, colección, matriz mundo, bound_box local y
propiedades personalizadas. Sirve de referencia de regresión al refactorizar.
"""
import json
import os
import sys

import bpy

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))

from snapshot_cases import CASES  # noqa: E402

import andamios_addon as addon  # noqa: E402


def _r(x):
    return round(float(x), 5)


def _reset_scene():
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    for coll in list(bpy.data.collections):
        bpy.data.collections.remove(coll)
    for mesh in list(bpy.data.meshes):
        bpy.data.meshes.remove(mesh)


def _dump_scaffold():
    root = bpy.data.collections.get(addon.SCAFFOLD_COLLECTION)
    out = []
    if root is None:
        return out
    for coll in [root] + list(root.children_recursive):
        for obj in coll.objects:
            mw = [[_r(v) for v in row] for row in obj.matrix_world]
            bb = [[_r(v) for v in c] for c in obj.bound_box]
            custom = {k: (v if isinstance(v, (int, float, str, bool)) else str(v))
                      for k, v in obj.items() if not k.startswith("_")}
            nverts = len(obj.data.vertices) if obj.type == "MESH" else 0
            out.append({
                "name": obj.name,
                "collection": coll.name,
                "type": obj.type,
                "matrix_world": mw,
                "bound_box": bb,
                "custom": custom,
                "nverts": nverts,
            })
    out.sort(key=lambda d: d["name"])
    return out


def run_case(name, case):
    _reset_scene()
    scene = bpy.context.scene
    props = scene.andamios_props
    props.auto_update = False
    for item in list(props.path_points):
        pass
    props.path_points.clear()
    props.ladder_slots.clear()
    for i, p in enumerate(case["points"]):
        empty = bpy.data.objects.new(f"P{i}", None)
        scene.collection.objects.link(empty)
        empty.location = p
        slot = props.path_points.add()
        slot.obj = empty
    defaults = {}
    for key, value in case["params"].items():
        defaults[key] = getattr(props, key)
        setattr(props, key, value)
    for t in case.get("ladder_positions", []):
        props.ladder_slots.add().position = t
    bpy.context.view_layer.update()
    stats = addon.generate_scaffold(props, bpy.context)
    bpy.context.view_layer.update()
    objs = _dump_scaffold()
    # restaurar
    for key, value in defaults.items():
        setattr(props, key, value)
    return {"stats": {k: (v if isinstance(v, (int, float, str, bool)) else str(v))
                      for k, v in (stats or {}).items()},
            "objects": objs}


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    out_path = argv[0] if argv else os.path.join(ROOT, "snapshot.json")
    addon.register()
    result = {name: run_case(name, case) for name, case in CASES.items()}
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(result, f, indent=0, sort_keys=True, ensure_ascii=False)
    for name, r in result.items():
        print(f"[snapshot] {name}: {len(r['objects'])} objetos")


if __name__ == "__main__":
    main()
