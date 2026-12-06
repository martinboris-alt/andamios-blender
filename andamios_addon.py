bl_info = {
    "name": "Andamios trayectoria",
    "author": "mjuica",
    "version": (0, 7, 15),
    "blender": (3, 0, 0),
    "location": "View3D > Sidebar > Andamios",
    "description": "Genera andamios paramétricos a lo largo de una polilínea (con esquinas) + cálculo estructural FEM",
    "category": "Add Mesh",
}

import bpy
import bmesh
from math import atan2, ceil, sqrt, tan, sin, cos, radians, pi
from mathutils import Vector
from bpy.props import (
    FloatProperty, IntProperty, BoolProperty,
    PointerProperty, EnumProperty, StringProperty,
    CollectionProperty, FloatVectorProperty,
)
from bpy.types import Panel, Operator, PropertyGroup, UIList

import os as _os
import sys as _sys


def _addon_dir():
    """Carpeta de este archivo (donde viven calc/ y andamios_core/)."""
    try:
        return _os.path.dirname(_os.path.abspath(__file__))
    except NameError:
        # Ejecutado desde el Text Editor de Blender sin __file__.
        try:
            text = bpy.context.space_data.text
            if text and text.filepath:
                return _os.path.dirname(_os.path.abspath(bpy.path.abspath(text.filepath)))
        except Exception:
            pass
    return None


_HERE = _addon_dir()
if _HERE and _HERE not in _sys.path:
    _sys.path.insert(0, _HERE)

# Núcleo geométrico y catálogo (Python puro, compartido con la app de escritorio)
from andamios_core import ScaffoldParams  # noqa: E402
from andamios_core.generator import generate_scaffold as _core_generate_scaffold  # noqa: E402
from andamios_core.parts import Builder as _CoreBuilder  # noqa: E402
from andamios_core.catalog import (  # noqa: E402,F401
    TUBE_DIAM, PLANK_THICKNESS, PLANK_WIDTH, TOEBOARD_HEIGHT,
    SYSTEM_FAMILY, LONGITUDINAL_MODULES, ROSETTE_PITCH_M, SYSTEM_WIDTHS,
    TUBE_OUTER_DIAMETER, TUBE_WALL_THICKNESS, DECK_WIDTHS, COMPATIBLE_BRANDS,
    APPLICABLE_STANDARDS, LOAD_CLASS_QK, DECK_GAP_MAX_MM,
    _ringlock_deck, _build_catalog, _RINGLOCK_DECK_CATALOG, _deck_spec,
    _find_matching_deck, deck_to_fem_loads, deck_verify_self_bending,
    _BAY_LENGTH_CATALOGS, _POLE_LENGTH_CATALOGS, _bay_lengths_for_segment,
)

SCAFFOLD_COLLECTION = "Scaffold"
CUTOUT_COLLECTION = "Andamios_Recortes"   # cajas de recorte (no se borran al regenerar)

def _deck_catalog_enum_items(self, context):
    """Lista filtrable para EnumProperty. Filtros tomados de la prop activa."""
    props = context.scene.andamios_props
    items = []
    for k, v in _RINGLOCK_DECK_CATALOG.items():
        # Filtros opcionales
        if props.deck_filter_width != 'ANY':
            target = float(props.deck_filter_width)
            if abs(v["deck_width"] - target) > 0.01:
                continue
        if props.deck_filter_class != 'ANY':
            if v["load_class"] != int(props.deck_filter_class):
                continue
        if props.deck_filter_material != 'ANY':
            if not v["construction_type"].startswith(props.deck_filter_material.lower()):
                continue
        items.append((k, v["display_name"], f"{v['load_class']} kN class · {v['self_weight_kg']:.1f} kg"))
    if not items:
        items.append(('NONE', '— sin coincidencias —', ''))
    return items


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _ensure_collection(name, parent=None):
    parent = parent or bpy.context.scene.collection
    coll = bpy.data.collections.get(name)
    if coll is None:
        coll = bpy.data.collections.new(name)
        parent.children.link(coll)
    elif coll.name not in {c.name for c in parent.children}:
        parent.children.link(coll)
    return coll


def _clear_collection(name):
    coll = bpy.data.collections.get(name)
    if coll is None:
        return
    for child in list(coll.children):
        _clear_collection(child.name)
    for obj in list(coll.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    bpy.data.collections.remove(coll)


_TUBE_MESH_CACHE = {}   # (length, diameter, coll_name) → mesh
_BOX_MESH_CACHE = {}    # (sx, sy, sz, coll_name) → mesh


def _make_tube(p1, p2, diameter, name, coll):
    """Tube with mesh data SHARED across identical (length, diameter, collection)
    instances within a single generation. Drastically reduces mesh count for poles,
    standard ledgers, etc."""
    p1, p2 = Vector(p1), Vector(p2)
    direction = p2 - p1
    length = direction.length
    if length < 1e-6:
        return None
    mid = (p1 + p2) * 0.5
    key = (round(length, 4), round(diameter, 4), coll.name)
    mesh = _TUBE_MESH_CACHE.get(key)
    if mesh is None:
        mesh = bpy.data.meshes.new(f"TubeM_{coll.name}_{int(length*1000)}x{int(diameter*1000)}")
        bm = bmesh.new()
        bmesh.ops.create_cone(
            bm,
            cap_ends=True,
            segments=12,
            radius1=diameter * 0.5,
            radius2=diameter * 0.5,
            depth=length,
        )
        bm.to_mesh(mesh)
        bm.free()
        _TUBE_MESH_CACHE[key] = mesh
    obj = bpy.data.objects.new(name, mesh)
    coll.objects.link(obj)
    obj.location = mid
    obj.rotation_mode = 'QUATERNION'
    obj.rotation_quaternion = direction.to_track_quat('Z', 'Y')
    return obj


def _make_box(center, size, name, coll, rotation_z=0.0):
    """Box with mesh data SHARED across identical (sx, sy, sz, collection) instances."""
    cx, cy, cz = center
    sx, sy, sz = size
    key = (round(sx, 4), round(sy, 4), round(sz, 4), coll.name)
    mesh = _BOX_MESH_CACHE.get(key)
    if mesh is None:
        mesh = bpy.data.meshes.new(f"BoxM_{coll.name}_{int(sx*1000)}x{int(sy*1000)}x{int(sz*1000)}")
        bm = bmesh.new()
        bmesh.ops.create_cube(bm, size=1.0)
        bmesh.ops.scale(bm, vec=(sx, sy, sz), verts=bm.verts)
        bm.to_mesh(mesh)
        bm.free()
        _BOX_MESH_CACHE[key] = mesh
    obj = bpy.data.objects.new(name, mesh)
    coll.objects.link(obj)
    obj.location = (cx, cy, cz)
    obj.rotation_euler = (0.0, 0.0, rotation_z)
    return obj


def _make_rosette(pos, outer_diameter, inner_diameter, thickness, name, coll):
    """Annular rosette (Layher Allround style) wrapping around a pole.

    The hole has `inner_diameter` (≈ pole diameter) so the pole visually passes through
    the rosette and welds to it. The disc extends outward to `outer_diameter`.
    """
    mesh = bpy.data.meshes.new(name)
    bm = bmesh.new()
    segments = 16
    z_bot = -thickness * 0.5
    z_top = thickness * 0.5
    R_o = outer_diameter * 0.5
    R_i = max(0.001, inner_diameter * 0.5)

    v_ob, v_ot, v_ib, v_it = [], [], [], []
    for s in range(segments):
        ang = 2.0 * pi * s / segments
        cs = cos(ang)
        sn = sin(ang)
        v_ob.append(bm.verts.new((R_o * cs, R_o * sn, z_bot)))
        v_ot.append(bm.verts.new((R_o * cs, R_o * sn, z_top)))
        v_ib.append(bm.verts.new((R_i * cs, R_i * sn, z_bot)))
        v_it.append(bm.verts.new((R_i * cs, R_i * sn, z_top)))
    bm.verts.ensure_lookup_table()
    for i in range(segments):
        j = (i + 1) % segments
        bm.faces.new([v_it[i], v_ot[i], v_ot[j], v_it[j]])           # top annulus
        bm.faces.new([v_ib[j], v_ob[j], v_ob[i], v_ib[i]])           # bottom annulus
        bm.faces.new([v_ob[i], v_ob[j], v_ot[j], v_ot[i]])           # outer side
        bm.faces.new([v_it[i], v_it[j], v_ib[j], v_ib[i]])           # inner side
    bm.normal_update()
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    coll.objects.link(obj)
    obj.location = pos
    return obj

_MATERIAL_COLORS = {
    "Postes":      (0.20, 0.45, 0.85, 1.0),   # azul acero
    "Travesaños":  (0.40, 0.65, 0.95, 1.0),   # azul claro
    "Plataformas": (0.55, 0.35, 0.15, 1.0),   # marrón madera
    "Cruces":      (0.95, 0.45, 0.10, 1.0),   # naranja diagonal
    "Escaleras":   (0.85, 0.15, 0.15, 1.0),   # rojo
    "Barandillas": (1.00, 0.85, 0.00, 1.0),   # amarillo seguridad
    "Trampillas":  (0.20, 0.70, 0.30, 1.0),   # verde (tapa)
    "Anclajes":    (0.85, 0.85, 0.85, 1.0),   # gris claro (ties)
    "Husillos":    (0.55, 0.55, 0.60, 1.0),   # gris oscuro (jacks)
    "Acoples":     (0.30, 0.30, 0.35, 1.0),   # gris muy oscuro (rosettes)
}


_CATEGORY_PROP_MAP = {
    "Postes":      "color_postes",
    "Travesaños":  "color_travesanos",
    "Plataformas": "color_plataformas",
    "Cruces":      "color_cruces",
    "Escaleras":   "color_escaleras",
    "Barandillas": "color_barandillas",
    "Trampillas":  "color_trampillas",
    "Anclajes":    "color_anclajes",
    "Husillos":    "color_husillos",
    "Acoples":     "color_acoples",
}


def _get_category_material(category, props=None):
    name = f"Andamio_{category}"
    mat = bpy.data.materials.get(name)
    if mat is None:
        mat = bpy.data.materials.new(name)
    # Pull color from user-configurable property if available, else fall back to defaults
    col = None
    if props is not None:
        prop_name = _CATEGORY_PROP_MAP.get(category)
        if prop_name and hasattr(props, prop_name):
            col = tuple(getattr(props, prop_name))
    if col is None:
        col = _MATERIAL_COLORS.get(category, (0.7, 0.7, 0.7, 1.0))
    mat.diffuse_color = col
    if mat.use_nodes:
        bsdf = mat.node_tree.nodes.get("Principled BSDF")
        if bsdf is not None:
            bsdf.inputs["Base Color"].default_value = col
    return mat


def _apply_category_materials(root_coll, props=None):
    for sub in root_coll.children:
        mat = _get_category_material(sub.name, props)
        for obj in sub.objects:
            if obj.data is None or not hasattr(obj.data, "materials"):
                continue
            if len(obj.data.materials) == 0:
                obj.data.materials.append(mat)
            else:
                obj.data.materials[0] = mat



def _path_objects(props):
    return [item.obj for item in props.path_points if item.obj is not None]


class BlenderBuilder(_CoreBuilder):
    """Builder que crea objetos de Blender para las piezas que emite el
    generador del núcleo (`andamios_core.generator`). Conserva nombres,
    colecciones, mallas compartidas y materiales de siempre."""

    def __init__(self, props=None):
        self.props = props
        self.root = None
        self.colls = {}

    def begin(self, root, collections):
        # Las mallas de la generación anterior quedan huérfanas al borrar la
        # colección: hay que vaciar las cachés para no reutilizarlas.
        _TUBE_MESH_CACHE.clear()
        _BOX_MESH_CACHE.clear()
        _clear_collection(root)
        self.root = _ensure_collection(root)
        self.colls = {c: _ensure_collection(c, self.root) for c in collections}

    def tube(self, p1, p2, diameter, name, coll):
        return _make_tube(Vector(tuple(p1)), Vector(tuple(p2)), diameter, name, self.colls[coll])

    def box(self, center, size, name, coll, rotation_z=0.0):
        return _make_box(tuple(center), tuple(size), name, self.colls[coll], rotation_z=rotation_z)

    def ring(self, pos, outer_diameter, inner_diameter, thickness, name, coll):
        return _make_rosette(tuple(pos), outer_diameter, inner_diameter, thickness,
                             name, self.colls[coll])

    def prism(self, bottom, top, name, coll, origin=None):
        mesh = bpy.data.meshes.new(name)
        bm = bmesh.new()
        v_bot = [bm.verts.new(tuple(p)) for p in bottom]
        v_top = [bm.verts.new(tuple(p)) for p in top]
        bm.verts.ensure_lookup_table()
        bm.faces.new(list(reversed(v_bot)))
        bm.faces.new(v_top)
        for k in range(4):
            nxt = (k + 1) % 4
            bm.faces.new([v_bot[k], v_bot[nxt], v_top[nxt], v_top[k]])
        bm.normal_update()
        bm.to_mesh(mesh)
        bm.free()
        obj = bpy.data.objects.new(name, mesh)
        self.colls[coll].objects.link(obj)
        if origin is not None:
            obj.location = tuple(origin)
        return obj

    def set_meta(self, handle, key, value):
        if handle is not None:
            handle[key] = value

    def parent(self, child, parent_handle):
        """Emparenta conservando la posición mundo. Calcula la matriz del padre
        a mano porque `matrix_world` no se refresca hasta el siguiente
        depsgraph (devolvería la identidad en un objeto recién creado)."""
        if child is None or parent_handle is None:
            return
        from mathutils import Matrix
        seg_obj = parent_handle
        if seg_obj.rotation_mode == 'QUATERNION':
            rot = seg_obj.rotation_quaternion
        else:
            rot = seg_obj.rotation_euler.to_quaternion()
        seg_world = Matrix.Translation(seg_obj.location) @ rot.to_matrix().to_4x4()
        child.parent = seg_obj
        child.matrix_parent_inverse = seg_world.inverted()

    def finish(self):
        if self.root is not None:
            _apply_category_materials(self.root, self.props)


def scaffold_params_from_props(props):
    """Convierte las propiedades del panel en `ScaffoldParams` del núcleo."""
    params = ScaffoldParams.from_object(props)
    params.ladder_positions = [float(s.position) for s in props.ladder_slots]
    params.cutouts = [_cutout_box_dict(o) for o in _cutout_objects()]
    return params


# ---------------------------------------------------------------------------
# Recortes: cajas en la colección "Andamios_Recortes". Cada celda (vano × planta)
# cuyo centro queda dentro de una caja se quita; el núcleo deja el resto montable
# (postes cortados, barandillas en los bordes, viga puente si hace falta…).
# ---------------------------------------------------------------------------

def _cutout_objects():
    coll = bpy.data.collections.get(CUTOUT_COLLECTION)
    if coll is None:
        return []
    # El ojo de la caja (ocultar) desactiva el recorte sin borrarlo.
    return [o for o in coll.all_objects
            if o.type == 'MESH' and not o.hide_viewport and not o.hide_get()]


def _cutout_box_dict(obj):
    """Caja orientada de un objeto: centro + semiejes en coordenadas mundo."""
    bb = [Vector(c) for c in obj.bound_box]
    lo = Vector((min(c.x for c in bb), min(c.y for c in bb), min(c.z for c in bb)))
    hi = Vector((max(c.x for c in bb), max(c.y for c in bb), max(c.z for c in bb)))
    M = obj.matrix_world
    R = M.to_3x3()
    half = (hi - lo) * 0.5
    axes = [R @ Vector((half.x, 0, 0)), R @ Vector((0, half.y, 0)), R @ Vector((0, 0, half.z))]
    c = M @ ((lo + hi) * 0.5)
    return {"box": {"center": tuple(c), "axes": [tuple(a) for a in axes]}}


def _cutout_collection(context):
    coll = bpy.data.collections.get(CUTOUT_COLLECTION)
    if coll is None:
        coll = bpy.data.collections.new(CUTOUT_COLLECTION)
        context.scene.collection.children.link(coll)
    return coll


def _wrap(text, width=48):
    """Parte un texto largo en líneas para `layout.label` (que no ajusta)."""
    out, line = [], ""
    for w in text.split():
        if line and len(line) + 1 + len(w) > width:
            out.append(line)
            line = w
        else:
            line = f"{line} {w}" if line else w
    if line:
        out.append(line)
    return out


_APPLIED_CUT_SIG = None   # estado de las cajas en la última generación


def _cutout_signature():
    return tuple((o.name,) + tuple(round(v, 4) for row in o.matrix_world for v in row)
                 + tuple(round(v, 4) for v in o.dimensions) for o in _cutout_objects())


def _cutouts_pending():
    """True si las cajas han cambiado desde la última vez que se generó."""
    return _APPLIED_CUT_SIG is not None and _cutout_signature() != _APPLIED_CUT_SIG


def _store_stats(props, stats):
    props.last_summary = _format_summary(stats)
    props.last_warnings = "\n".join(stats.get("warnings", []) or [])


def path_points_from_props(props):
    """Posiciones mundo de los empties de la trayectoria."""
    return [tuple(o.matrix_world.translation) for o in _path_objects(props)]


def generate_scaffold(props, context):
    """Build the scaffold along the polyline. Return a stats dict.

    La geometría la calcula `andamios_core.generator.generate_scaffold`; aquí
    sólo se leen las props/empties y se crean los objetos de Blender."""
    global _APPLIED_CUT_SIG
    params = scaffold_params_from_props(props)
    stats = _core_generate_scaffold(
        path_points_from_props(props),
        params,
        BlenderBuilder(props),
    )
    _APPLIED_CUT_SIG = _cutout_signature()
    return stats




def _audit_decks_in_scene():
    """Walk every Plataformas object that has andamio_deck_id and compute aggregates.
    Returns dict with totals + worst-case utilization (no FEM, just SLS local check)."""
    scaffold = bpy.data.collections.get(SCAFFOLD_COLLECTION)
    if scaffold is None:
        return None
    decks_coll = scaffold.children.get("Plataformas")
    lids_coll = scaffold.children.get("Trampillas")
    pool = list(decks_coll.objects) if decks_coll else []
    if lids_coll:
        pool.extend(lids_coll.objects)
    n_with_id = 0
    n_unmatched = 0
    total_weight_kg = 0.0
    worst_util = 0.0
    worst_name = "—"
    n_pass = 0
    n_fail = 0
    by_id = {}
    for o in pool:
        did = o.get("andamio_deck_id")
        if did is None:
            continue
        spec = _deck_spec(did)
        if spec is None:
            continue
        n_with_id += 1
        if o.get("andamio_deck_exact_match") is False:
            n_unmatched += 1
        total_weight_kg += spec["self_weight_kg"]
        by_id[did] = by_id.get(did, 0) + 1
        # Skip trapdoor lids in bending verification: they are visually small flaps
        # but the catalog spec they reference is the FULL trapdoor deck (the same one
        # already verified via the surrounding deck planks). Verifying twice would
        # double-count and applying nominal_length to the lid mesh inflates utilisation.
        if o.get("andamio_deck_role") == "trapdoor_lid":
            continue
        L = spec["nominal_length"]
        qd = 1.5 * spec["qk_uniform_kN_m2"]
        v = deck_verify_self_bending(did, L, qd)
        if v is not None:
            if v["pass"]:
                n_pass += 1
            else:
                n_fail += 1
            if v["util_max"] > worst_util:
                worst_util = v["util_max"]
                worst_name = o.name
    return {
        "n_with_id": n_with_id,
        "n_unmatched": n_unmatched,
        "total_weight_kg": round(total_weight_kg, 1),
        "n_pass": n_pass,
        "n_fail": n_fail,
        "worst_util": round(worst_util, 3),
        "worst_name": worst_name,
        "by_id": dict(sorted(by_id.items())),
    }


RINGLOCK_DECK_WIDTHS = (0.19, 0.32, 0.61)


def _suggest_deck_cover(depth_m, tol_mm=DECK_GAP_MAX_MM, n_max=6):
    """Search Ringlock plank-width combinations that cover `depth_m`.

    Allowed plank widths: {0.19, 0.32, 0.61} (standard Ringlock EU sizes).
    Prefers (a) within-tol candidates with no overhang, (b) uniform sets, (c) fewer planks.
    Returns dict {widths, sum, gap_mm, uniform, n, within_tol} — never None.
    If no in-tol combo exists, returns the best fallback with within_tol=False."""
    from itertools import combinations_with_replacement
    EPS_MM = 0.5  # absorb float-precision noise (FloatProperty truncates to ~7 digits)
    best = None       # within tolerance, no overhang
    fallback = None   # closest by |gap_mm|, even with overhang
    for n in range(1, n_max + 1):
        for combo in combinations_with_replacement(RINGLOCK_DECK_WIDTHS, n):
            s = sum(combo)
            gap_mm = (depth_m - s) * 1000.0
            uniform = (len(set(combo)) == 1)
            fb_key = (abs(gap_mm), 0 if uniform else 1, n)
            if fallback is None or fb_key < fallback[0]:
                fallback = (fb_key, combo, gap_mm, uniform)
            if gap_mm < -EPS_MM or gap_mm > tol_mm:
                continue
            key = (max(0.0, gap_mm), 0 if uniform else 1, n)
            if best is None or key < best[0]:
                best = (key, combo, gap_mm, uniform)
    chosen, gap_mm, uniform, within = (
        (best[1], best[2], best[3], True) if best is not None
        else (fallback[1], fallback[2], fallback[3], False)
    )
    return {
        "widths": sorted(chosen, reverse=True),
        "sum": round(sum(chosen), 4),
        "gap_mm": round(gap_mm, 1),
        "uniform": uniform,
        "n": len(chosen),
        "within_tol": within,
    }


def _format_summary(stats):
    extra = ""
    n_tc = stats.get('corner_ledgers', 0)
    n_cp = stats.get('corner_planks', 0)
    if n_tc or n_cp:
        extra = f"  (esquina: {n_tc} traveseros TC, {n_cp} plataformas)"
    return (
        f"{stats['vertices']} pts · {stats['segments']} tramos · {stats['bays']} vanos  |  "
        f"L={stats['total_length']:.2f} m  H={stats['total_height']:.2f} m  esquinas:{stats['corners']}{extra}  |  "
        f"Postes:{stats['poles']}  Travesaños:{stats['ledgers']}  "
        f"Plataformas:{stats['decks']}  Cruces:{stats['braces']}  "
        f"Escaleras:{stats['ladders']}  Barandillas:{stats['rails']}"
        + (f"  |  Recortes: {len(stats['cutout_cells'])} celdas quitadas"
           + (f" · {stats['girders']} viga(s) puente" if stats.get('girders') else "")
           if stats.get('cutout_cells') else "")
    )


# ---------------------------------------------------------------------------
# Auto-update handler
# ---------------------------------------------------------------------------

_AUTO_BUSY = False
_AUTO_PENDING = False
_AUTO_LAST = {"path": None}
_AUTO_SUPPRESS = False  # set during preset application to coalesce multiple prop changes


def _path_signature(props):
    sig = []
    for item in props.path_points:
        if item.obj is None:
            sig.append(None)
        else:
            t = item.obj.matrix_world.translation
            sig.append((item.obj.name, round(t.x, 6), round(t.y, 6), round(t.z, 6)))
    # Las cajas de recorte NO entran: mover una caja no regenera (sería muy lento
    # con andamios grandes). Se aplican con el botón «Aplicar recortes».
    return tuple(sig)


def _auto_deferred_regen():
    global _AUTO_BUSY, _AUTO_PENDING
    _AUTO_PENDING = False
    scene = bpy.context.scene
    props = getattr(scene, "andamios_props", None)
    if props is None or not props.auto_update:
        return None
    n_path = len(_path_objects(props))
    if n_path < 2:
        return None
    _AUTO_BUSY = True
    try:
        from calc import diagnostics as _diag
        with _diag.breadcrumb_op(
            "auto_regen",
            n_path=n_path,
            floors=int(getattr(props, "floor_count", 0)),
            depth=float(getattr(props, "scaffold_depth", 0.0)),
            catalog=str(getattr(props, "bay_length_catalog", "?")),
        ):
            stats = generate_scaffold(props, bpy.context)
            _store_stats(props, stats)
    except Exception as e:
        print(f"[Andamios auto-update] {e}")
    finally:
        _AUTO_BUSY = False
    return None


@bpy.app.handlers.persistent
def _auto_on_depsgraph(scene, depsgraph=None):
    global _AUTO_BUSY, _AUTO_PENDING, _AUTO_LAST
    if _AUTO_BUSY or _AUTO_PENDING:
        return
    props = getattr(scene, "andamios_props", None)
    if props is None or not props.auto_update:
        return
    if len(_path_objects(props)) < 2:
        return
    sig = _path_signature(props)
    if _AUTO_LAST.get("path") == sig:
        return
    _AUTO_LAST["path"] = sig
    _AUTO_PENDING = True
    try:
        from calc import diagnostics as _diag
        _diag.log_breadcrumb("auto_depsgraph_fire", path_sig_len=len(sig))
    except Exception:
        pass
    bpy.app.timers.register(_auto_deferred_regen, first_interval=0.0)


def _auto_register():
    if _auto_on_depsgraph not in bpy.app.handlers.depsgraph_update_post:
        bpy.app.handlers.depsgraph_update_post.append(_auto_on_depsgraph)


def _auto_unregister():
    if _auto_on_depsgraph in bpy.app.handlers.depsgraph_update_post:
        bpy.app.handlers.depsgraph_update_post.remove(_auto_on_depsgraph)


_PRESETS = {
    'LAYHER_73':  {'scaffold_depth': 0.732, 'deck_planks_count': 2, 'deck_plank_width': 0.32, 'bay_length_catalog': 'LAYHER'},
    'LAYHER_109': {'scaffold_depth': 1.090, 'deck_planks_count': 3, 'deck_plank_width': 0.32, 'bay_length_catalog': 'LAYHER'},
    'GENERIC_1M': {'scaffold_depth': 1.000, 'deck_planks_count': 3, 'deck_plank_width': 0.32, 'bay_length_catalog': 'GENERIC'},
    'NARROW':     {'scaffold_depth': 0.640, 'deck_planks_count': 2, 'deck_plank_width': 0.32, 'bay_length_catalog': 'GENERIC'},
}


def _apply_preset(self, context):
    global _AUTO_SUPPRESS
    preset = self.preset
    if preset == 'CUSTOM':
        return
    cfg = _PRESETS.get(preset)
    if not cfg:
        return
    _AUTO_SUPPRESS = True
    try:
        for k, v in cfg.items():
            setattr(self, k, v)
    finally:
        _AUTO_SUPPRESS = False
    if self.auto_update and not _AUTO_PENDING and not _AUTO_BUSY:
        bpy.app.timers.register(_auto_deferred_regen, first_interval=0.0)


def _on_color_change(self, context):
    """Color-only update: refresh materials for the existing scaffold without rebuilding
    geometry. Significantly faster than a full regen when the user only tweaks colours."""
    if _AUTO_SUPPRESS:
        return
    root = bpy.data.collections.get(SCAFFOLD_COLLECTION)
    if root is not None:
        _apply_category_materials(root, self)


def _on_prop_change_regen(self, context):
    """Generic property-change callback: triggers auto-regen if auto_update is on.
    Suppressed during preset application via `_AUTO_SUPPRESS` so a preset that touches
    several properties causes only one regen at the end (not one per prop)."""
    if _AUTO_SUPPRESS:
        return
    if getattr(self, "auto_update", False) and not _AUTO_PENDING and not _AUTO_BUSY:
        bpy.app.timers.register(_auto_deferred_regen, first_interval=0.0)


def _on_auto_update_toggle(self, context):
    global _AUTO_LAST
    _AUTO_LAST = {"path": None}
    if self.auto_update and len(_path_objects(self)) >= 2:
        if not _AUTO_PENDING and not _AUTO_BUSY:
            bpy.app.timers.register(_auto_deferred_regen, first_interval=0.0)


# ---------------------------------------------------------------------------
# Properties
# ---------------------------------------------------------------------------

class ANDAMIOS_PathPoint(PropertyGroup):
    obj: PointerProperty(
        type=bpy.types.Object,
        name="Punto",
        description="Empty u objeto cuya posición define un vértice de la trayectoria",
    )


def _polyline_position_at_t(props, t):
    """World XYZ at parameter t (0..1) along the polyline. Honours `closed_loop` and
    `use_terrain_z` (interpolated terrain Z; otherwise base_z)."""
    objs = _path_objects(props)
    if len(objs) < 2:
        return None
    use_terrain = bool(getattr(props, 'use_terrain_z', False))
    base_z_local = props.base_z
    P = []
    for o in objs:
        v = o.matrix_world.translation.copy()
        if not use_terrain:
            v.z = base_z_local
        P.append(v)
    closed = bool(getattr(props, 'closed_loop', False)) and len(P) >= 3
    n_pts = len(P)
    n_segs = n_pts if closed else n_pts - 1
    seg_data = []
    for i in range(n_segs):
        i_next = (i + 1) % n_pts
        seg_data.append((P[i], P[i_next], (P[i_next] - P[i]).length))
    total = sum(s[2] for s in seg_data)
    if total <= 1e-6:
        return P[0].copy()
    target = max(0.0, min(1.0, t)) * total
    cum = 0.0
    for (a, b, L) in seg_data:
        if cum + L >= target - 1e-9:
            local_t = (target - cum) / L if L > 0 else 0.0
            return a.lerp(b, local_t)
        cum += L
    return P[-1].copy()


def _update_ladder_indicator(slot, props):
    """Place a slot's indicator empty at the polyline parameter `slot.position`."""
    if slot.indicator is None:
        return
    pos = _polyline_position_at_t(props, slot.position)
    if pos is None:
        return
    slot.indicator.location = (pos.x, pos.y, pos.z + 0.5)


def _update_all_ladder_indicators(props):
    for slot in props.ladder_slots:
        _update_ladder_indicator(slot, props)


def _on_ladder_slot_change(self, context):
    """Move the slot's indicator immediately, then trigger auto-regen if enabled."""
    props = context.scene.andamios_props
    _update_ladder_indicator(self, props)
    if props.auto_update and not _AUTO_PENDING and not _AUTO_BUSY:
        bpy.app.timers.register(_auto_deferred_regen, first_interval=0.0)


class ANDAMIOS_FailureEntry(PropertyGroup):
    """Una entrada en la lista de elementos críticos del cálculo."""
    member_id: StringProperty(default="")
    utilization: FloatProperty(default=0.0)
    failure_type: StringProperty(default="—")
    severity: StringProperty(default="ok")
    severity_label: StringProperty(default="")
    why: StringProperty(default="")
    fix: StringProperty(default="")
    member_type: StringProperty(default="")
    coords_x: FloatProperty(default=0.0)
    coords_y: FloatProperty(default=0.0)
    coords_z: FloatProperty(default=0.0)


class ANDAMIOS_LadderSlot(PropertyGroup):
    position: FloatProperty(
        name="Pos",
        default=0.5, min=0.0, max=1.0,
        subtype='FACTOR',
        description="Posición a lo largo de la trayectoria (0=inicio, 1=fin). Hace snap al vano más cercano",
        update=_on_ladder_slot_change,
    )
    indicator: PointerProperty(
        type=bpy.types.Object,
        name="Indicador",
        description="Empty visible en el viewport que se mueve con el slider",
    )


class ANDAMIOS_Props(PropertyGroup):
    path_points: CollectionProperty(type=ANDAMIOS_PathPoint)
    active_path_index: IntProperty(default=0, min=0)

    preset: EnumProperty(
        name="Preset",
        items=[
            ('CUSTOM',     "Personalizado", "Sin preset (configura cada propiedad manualmente)"),
            ('LAYHER_73',  "Layher 73",     "Profundidad 0.732 m, 2 bandejas, catálogo Layher"),
            ('LAYHER_109', "Layher 109",    "Profundidad 1.09 m, 3 bandejas, catálogo Layher"),
            ('GENERIC_1M', "Genérico 1 m",  "Profundidad 1.0 m, 3 bandejas, catálogo Genérico"),
            ('NARROW',     "Estrecho",      "Profundidad 0.64 m, 2 bandejas, catálogo Genérico"),
        ],
        default='CUSTOM',
        description="Preset que ajusta profundidad, número/ancho de bandejas y catálogo de longitudes",
        update=_apply_preset,
    )

    floor_count: IntProperty(
        name="Nº de plantas",
        default=2, min=1, max=20,
        update=_on_prop_change_regen,
    )
    floor_height: FloatProperty(
        name="Altura por planta (m)",
        default=2.0, min=1.0, max=4.0, unit='LENGTH',
        update=_on_prop_change_regen,
    )
    scaffold_depth: FloatProperty(
        name="Profundidad (m)",
        default=0.732, min=0.3, max=2.0, unit='LENGTH',
        update=_on_prop_change_regen,
    )
    section_length: FloatProperty(
        name="Longitud de tramo (m)",
        default=2.5, min=0.5, max=4.0, unit='LENGTH',
        description="Longitud objetivo de cada vano. Sólo se usa con catálogo Uniforme.",
        update=_on_prop_change_regen,
    )
    bay_length_catalog: EnumProperty(
        name="Catálogo de longitudes",
        items=[
            ('GENERIC', "Genérico", "Múltiplos limpios: 1.0/1.5/2.0/2.5/3.0 m. Encaja exacto con planificaciones en múltiplos de 0.5 m"),
            ('LAYHER',  "Layher Allround", "Catálogo real: 0.73/1.09/1.40/1.57/1.73/2.07/2.57/3.07 m"),
            ('UNIFORM', "Uniforme",  "Divide cada tramo uniformemente por section_length (ningún vano estandarizado)"),
        ],
        default='GENERIC',
        description="Cómo subdividir cada tramo de la polilínea en vanos. Las dos primeras opciones usan piezas estándar + pieza de compensación al final del tramo si no encaja exacto",
        update=_on_prop_change_regen,
    )
    base_z: FloatProperty(
        name="Z base (m)",
        default=0.0, unit='LENGTH',
        description="Altura del pie del andamio. Anula la Z de los puntos de la trayectoria.",
        update=_on_prop_change_regen,
    )
    closed_loop: BoolProperty(
        name="Trayectoria cerrada",
        default=False,
        description="Conecta el último punto con el primero formando un loop alrededor de un edificio",
        update=_on_prop_change_regen,
    )
    use_terrain_z: BoolProperty(
        name="Terreno irregular",
        default=False,
        description="Cada empty mantiene su Z propia (= cota del terreno). Los husillos se ajustan automáticamente para nivelar el andamio: ref_z = max(P.z) + jack_height",
        update=_on_prop_change_regen,
    )
    jack_height: FloatProperty(
        name="Husillo de base (m)",
        default=0.0, min=0.0, max=1.0, unit='LENGTH',
        description="Altura del husillo de base bajo cada poste (0 = sin husillo)",
        update=_on_prop_change_regen,
    )
    add_rosettes: BoolProperty(
        name="Rosetas (acoples)",
        default=True,
        description="Genera rosetas a lo largo de los postes cada `rosette_pitch` metros",
        update=_on_prop_change_regen,
    )
    rosette_pitch: FloatProperty(
        name="Cada (m)",
        default=0.5, min=0.10, max=2.0, unit='LENGTH',
        description="Distancia vertical entre rosetas soldadas al poste (Layher Allround = 0.5 m)",
        update=_on_prop_change_regen,
    )
    pole_segment_length: FloatProperty(
        name="Longitud poste (m)",
        default=0.0, min=0.0, max=4.0, unit='LENGTH',
        description="Longitud estandarizada (modo Uniforme) de cada segmento de poste. 0 = poste continuo. Ignorado si el catálogo no es Uniforme",
        update=_on_prop_change_regen,
    )
    pole_length_catalog: EnumProperty(
        name="Catálogo postes",
        items=[
            ('UNIFORM', "Uniforme",        "Usa la 'Longitud poste' fija (modo legacy)"),
            ('GENERIC', "Genérico",        "DP con 0.5/1.0/1.5/2.0/2.5/3.0 m"),
            ('LAYHER',  "Layher Allround", "DP con 0.5/1.0/1.5/2.0/3.0/4.0 m (catálogo real)"),
        ],
        default='UNIFORM',
        description="Catálogo de longitudes para los segmentos de poste. Los modos GENERIC/LAYHER combinan piezas estándar para cubrir la altura completa",
        update=_on_prop_change_regen,
    )
    add_ties: BoolProperty(
        name="Anclajes a fachada",
        default=False,
        description="Genera anclajes (ties) desde los postes delanteros hacia la fachada",
        update=_on_prop_change_regen,
    )
    tie_every_bays: IntProperty(
        name="Anclaje cada N vanos",
        default=4, min=1, max=20,
        update=_on_prop_change_regen,
    )
    tie_every_floors: IntProperty(
        name="Anclaje cada M plantas",
        default=2, min=1, max=10,
        update=_on_prop_change_regen,
    )
    tie_length: FloatProperty(
        name="Longitud anclaje (m)",
        default=0.5, min=0.1, max=2.0, unit='LENGTH',
        update=_on_prop_change_regen,
    )
    add_decks: BoolProperty(name="Plataformas", default=True, update=_on_prop_change_regen)
    add_corner_planks: BoolProperty(
        name="Plataforma de esquina",
        default=True,
        description="Genera una pieza de esquina dedicada (trapezoide) en cada vértice interior. Equivale a la 'corner platform' del catálogo Layher",
        update=_on_prop_change_regen,
    )
    deck_planks_count: IntProperty(
        name="Bandejas por vano",
        default=3, min=1, max=6,
        description="Número de bandejas estandarizadas colocadas en paralelo dentro de cada vano",
        update=_on_prop_change_regen,
    )
    deck_plank_width: FloatProperty(
        name="Ancho bandeja (m)",
        default=0.32, min=0.15, max=0.50, unit='LENGTH',
        description="Ancho estandarizado de cada bandeja (e.g. 0.32 m, 0.19 m)",
        update=_on_prop_change_regen,
    )
    deck_material_pref: EnumProperty(
        name="Material bandeja",
        items=[
            ('ANY',      "Cualquiera",  "Cualquier construcción del catálogo"),
            ('STEEL',    "Acero",       "Acero galvanizado S350GD+Z (más pesado, más MRd)"),
            ('ALUMINUM', "Aluminio",    "Aluminio extruido EN AW-6082 T6 (ligero)"),
            ('ALU_LVL',  "Alu+LVL",     "Marco aluminio + tablero LVL fenólico"),
        ],
        default='STEEL',
        description="Preferencia de material al asignar bandejas del catálogo a cada vano",
        update=_on_prop_change_regen,
    )
    guardrails: BoolProperty(name="Barandillas + rodapié", default=True, update=_on_prop_change_regen)
    add_braces: BoolProperty(name="Cruces (diagonales)", default=True, update=_on_prop_change_regen)
    brace_pattern: EnumProperty(
        name="Patrón cruces",
        items=[
            ('FRONT', "Solo frontal",   "Diagonales solo en la cara frontal del andamio"),
            ('BACK',  "Solo posterior", "Diagonales solo en la cara posterior del andamio"),
            ('BOTH',  "Ambas caras",    "Diagonales en ambas caras (mismas bays)"),
            ('ALT',   "Alternadas",     "Frontal y posterior alternando bays (cada 4)"),
        ],
        default='FRONT',
        description="Distribución de las diagonales entre las caras frontal y posterior del andamio",
        update=_on_prop_change_regen,
    )
    brace_subdivision: EnumProperty(
        name="Subdivisión cruces",
        items=[
            ('NONE',    "Cruz completa",
             "Una diagonal por bay×planta esquina-a-esquina (≈2,9 m en Layher 2,07×2 m)"),
            ('HALF',    "Sub-cruces ½ altura (zigzag)",
             "Dos diagonales por bay×planta ancladas a roseta intermedia, formando "
             "patrón en N. Cada pieza ≈2,3 m. Usa más material pero piezas más manejables."),
            ('QUARTER', "Sub-cruces ¼ altura (zigzag fino)",
             "Cuatro diagonales por bay×planta ancladas a rosetas cada 0,5 m. "
             "Cada pieza ≈2,1 m. Sólo recomendado en torres de altura ≥15 m."),
        ],
        default='NONE',
        description="Subdivide cada cruce diagonal en sub-tramos zigzag entre rosetas "
                    "intermedias del poste. Reduce la longitud máxima de pieza a costa "
                    "de más unidades. Patrón N triangulado (estructuralmente válido).",
        update=_on_prop_change_regen,
    )
    add_horizontal_braces: BoolProperty(
        name="Diagonales horizontales (plano)",
        default=False,
        description="Genera diagonales en el plano del deck (rigidizadores en planta) cada N plantas y M vanos",
        update=_on_prop_change_regen,
    )
    h_brace_every_floors: IntProperty(
        name="Diag. horiz. cada N plantas",
        default=2, min=1, max=10,
        update=_on_prop_change_regen,
    )
    h_brace_every_bays: IntProperty(
        name="Diag. horiz. cada M vanos",
        default=4, min=1, max=20,
        update=_on_prop_change_regen,
    )
    add_ladders: BoolProperty(name="Escaleras", default=True, update=_on_prop_change_regen)
    ladder_every: IntProperty(
        name="Escalera cada N vanos",
        default=3, min=1, max=20,
        update=_on_prop_change_regen,
    )
    use_manual_ladders: BoolProperty(
        name="Posición manual de escaleras",
        default=False,
        description="Define la posición de cada escalera con sliders (en vez de cada N vanos). Snap al centro del vano más cercano",
        update=_on_prop_change_regen,
    )
    ladder_slots: CollectionProperty(type=ANDAMIOS_LadderSlot)
    active_ladder_slot: IntProperty(default=0, min=0)
    ladder_length: FloatProperty(
        name="Longitud de escalera (m)",
        default=2.5, min=1.5, max=5.0, unit='LENGTH',
        description="Longitud estándar de cada tramo de escalera. La inclinación se calcula a partir de esta longitud y la altura por planta.",
        update=_on_prop_change_regen,
    )
    ladder_width: FloatProperty(
        name="Anchura escalera (m)",
        default=0.42, min=0.30, max=0.80, unit='LENGTH',
        description="Separación entre rieles (= longitud de los peldaños)",
        update=_on_prop_change_regen,
    )
    lid_open_deg: FloatProperty(
        name="Apertura tapa (°)",
        default=85.0, min=0.0, max=120.0,
        description="Ángulo de apertura visible de la tapa de la trampilla",
        update=_on_prop_change_regen,
    )
    auto_update: BoolProperty(
        name="Auto-actualizar al mover la trayectoria",
        default=False,
        description="Regenera el andamio automáticamente al mover cualquier punto de la polilínea",
        update=_on_auto_update_toggle,
    )

    # Colores por categoría (Fase D, #30) — se aplican al material correspondiente
    color_postes:      FloatVectorProperty(name="Postes",      subtype='COLOR', size=4, default=(0.20, 0.45, 0.85, 1.0), min=0.0, max=1.0, update=_on_color_change)
    color_travesanos:  FloatVectorProperty(name="Travesaños",  subtype='COLOR', size=4, default=(0.40, 0.65, 0.95, 1.0), min=0.0, max=1.0, update=_on_color_change)
    color_plataformas: FloatVectorProperty(name="Plataformas", subtype='COLOR', size=4, default=(0.55, 0.35, 0.15, 1.0), min=0.0, max=1.0, update=_on_color_change)
    color_cruces:      FloatVectorProperty(name="Cruces",      subtype='COLOR', size=4, default=(0.95, 0.45, 0.10, 1.0), min=0.0, max=1.0, update=_on_color_change)
    color_escaleras:   FloatVectorProperty(name="Escaleras",   subtype='COLOR', size=4, default=(0.85, 0.15, 0.15, 1.0), min=0.0, max=1.0, update=_on_color_change)
    color_barandillas: FloatVectorProperty(name="Barandillas", subtype='COLOR', size=4, default=(1.00, 0.85, 0.00, 1.0), min=0.0, max=1.0, update=_on_color_change)
    color_trampillas:  FloatVectorProperty(name="Trampillas",  subtype='COLOR', size=4, default=(0.20, 0.70, 0.30, 1.0), min=0.0, max=1.0, update=_on_color_change)
    color_anclajes:    FloatVectorProperty(name="Anclajes",    subtype='COLOR', size=4, default=(0.85, 0.85, 0.85, 1.0), min=0.0, max=1.0, update=_on_color_change)
    color_husillos:    FloatVectorProperty(name="Husillos",    subtype='COLOR', size=4, default=(0.55, 0.55, 0.60, 1.0), min=0.0, max=1.0, update=_on_color_change)
    color_acoples:     FloatVectorProperty(name="Acoples",     subtype='COLOR', size=4, default=(0.30, 0.30, 0.35, 1.0), min=0.0, max=1.0, update=_on_color_change)

    # ── Catálogo Ringlock EU de bandejas (Fase 1) ───────────────────────────
    deck_filter_width: EnumProperty(
        name="Filtro ancho",
        items=[
            ('ANY',  "Cualquiera", ""),
            ('0.32', "0.32 m",     ""),
            ('0.61', "0.61 m",     ""),
        ],
        default='ANY',
    )
    deck_filter_class: EnumProperty(
        name="Filtro clase",
        items=[
            ('ANY', "Cualquiera", ""),
            ('1',   "Clase 1",    "0.75 kN/m²"),
            ('2',   "Clase 2",    "1.50 kN/m²"),
            ('3',   "Clase 3",    "2.00 kN/m²"),
            ('4',   "Clase 4",    "3.00 kN/m²"),
            ('5',   "Clase 5",    "4.50 kN/m²"),
            ('6',   "Clase 6",    "6.00 kN/m²"),
        ],
        default='ANY',
    )
    deck_filter_material: EnumProperty(
        name="Filtro material",
        items=[
            ('ANY',      "Cualquiera",     ""),
            ('STEEL',    "Acero",          ""),
            ('ALUMINUM', "Aluminio",       ""),
            ('ALU_LVL',  "Alu + LVL",      ""),
        ],
        default='ANY',
    )
    selected_deck_id: EnumProperty(
        name="Bandeja seleccionada",
        items=_deck_catalog_enum_items,
        description="Bandeja del catálogo Ringlock EU. Filtra arriba si quieres reducir la lista",
    )

    last_summary: StringProperty(default="")
    last_warnings: StringProperty(default="")
    clash_collection: PointerProperty(
        name="Edificio",
        type=bpy.types.Collection,
        description="Colección con la geometría del edificio para detectar choques "
                    "(si se deja vacía, se usan los objetos seleccionados)",
    )
    clash_parts: StringProperty(default="")

    # ------------------------------------------------------------------
    # Propiedades del módulo de cálculo estructural (calc/)
    # ------------------------------------------------------------------
    calc_apply_service: BoolProperty(
        name="Carga de uso",
        default=True,
        description=(
            "Considera el peso de los trabajadores y materiales sobre las "
            "plataformas. Sin esto sólo se calcula con el peso del propio "
            "andamio (irrealmente bajo)"
        ),
    )
    calc_service_class: EnumProperty(
        name="Tipo de uso",
        items=[
            ("Q1", "Inspección — 75 kg/m²",
             "Solo se camina por encima, sin herramientas pesadas"),
            ("Q2", "Uso ligero — 150 kg/m²",
             "Pintura, limpieza, instalaciones ligeras"),
            ("Q3", "Uso general — 200 kg/m²",
             "Trabajo habitual de fachada (≈4 trabajadores con herramienta)"),
            ("Q4", "Carga elevada — 300 kg/m²",
             "Albañilería, reparaciones con material acopiado"),
            ("Q5", "Almacenaje pesado — 450 kg/m²",
             "Almacenamiento de materiales pesados sobre el andamio"),
            ("Q6", "Almacenaje muy pesado — 600 kg/m²",
             "Almacenamiento intensivo (raro en andamio de fachada)"),
        ],
        default="Q3",
        description="Clase de servicio EN 12811-1 — selecciona según el uso "
                    "previsto del andamio",
    )
    calc_service_deck_width: FloatProperty(
        name="Ancho de tablón (m)",
        default=0.61,
        min=0.1,
        max=2.0,
        precision=2,
        description=(
            "Ancho útil del paño de plataforma que cada par de travesaños "
            "soporta. 0,61 m es el estándar Layher para 2 tablones de ancho"
        ),
    )

    calc_apply_wind: BoolProperty(
        name="Viento",
        default=True,
        description=(
            "Aplica la presión de viento sobre los postes según el CTE "
            "DB-SE-AE. Necesario para certificar el andamio en exterior"
        ),
    )
    calc_wind_zone: EnumProperty(
        name="Zona del viento",
        items=[
            ("A", "Zona A — costa cantábrica e interior",
             "26 m/s, viento moderado (la mayor parte de España)"),
            ("B", "Zona B — costa atlántica",
             "27 m/s, viento medio (Galicia, Andalucía atlántica)"),
            ("C", "Zona C — Canarias y litoral expuesto",
             "29 m/s, viento fuerte"),
        ],
        default="A",
        description="Zona de viento del CTE DB-SE-AE Anejo D según la "
                    "ubicación geográfica del andamio",
    )
    calc_wind_terrain: EnumProperty(
        name="Tipo de entorno",
        items=[
            ("0", "Mar abierto",   "Sin obstáculos (frente marítimo, lago grande)"),
            ("I", "Campo llano",   "Llanura sin árboles, terrenos costeros"),
            ("II", "Campo abierto", "Lo más habitual: terreno con setos y construcciones aisladas"),
            ("III", "Suburbano",   "Zona urbana con edificaciones bajas dispersas"),
            ("IV", "Urbano denso", "Centros de ciudad con edificios de 5+ plantas"),
        ],
        default="II",
        description="Categoría de terreno EN 1991-1-4: cuanto más expuesto "
                    "al viento, más alta la velocidad efectiva",
    )

    calc_apply_imperfections: BoolProperty(
        name="Tolerancias de montaje",
        default=True,
        description=(
            "Considera que los postes nunca están perfectamente verticales "
            "(EN 1993-1-1 §5.3). Aplica una fuerza horizontal equivalente "
            "≈0,5 % del peso total. Recomendado siempre activado"
        ),
    )

    calc_apply_guardrail: BoolProperty(
        name="Carga en barandilla (EN 12811 §7.2)",
        default=False,
        description=(
            "Aplica 0,3 kN puntuales horizontales en los postes a la altura "
            "de la barandilla, según exige EN 12811-1 §7.2.1 (carga de "
            "protección personal contra caídas). Activar para verificar "
            "que los postes resisten también este cortante adicional"
        ),
    )

    calc_color_mode: EnumProperty(
        name="Visualización",
        items=[
            ("utilization", "Utilización (riesgo de fallo)",
             "Colorea cada barra según su grado de aprovechamiento de la "
             "capacidad. Rojo = al límite o sobrepasada"),
            ("deflection", "Deformación (cuánto se mueve)",
             "Colorea cada barra según cuánto se ha desplazado al cargar. "
             "Rojo = deformación excesiva (>L/100)"),
        ],
        default="utilization",
        description="Qué propiedad muestran los colores en el viewport tras "
                    "ejecutar el cálculo. Cambia el modo y vuelve a pulsar "
                    "Ejecutar para ver la otra capa de información",
    )

    calc_failures: CollectionProperty(type=ANDAMIOS_FailureEntry)
    calc_failures_index: IntProperty(default=0)

    calc_deformation_scale: FloatProperty(
        name="Amplificación deformada (×)",
        default=100.0,
        min=1.0,
        max=1000.0,
        precision=0,
        description=(
            "Factor de exageración para la geometría deformada. "
            "Las deformaciones reales son de pocos milímetros (invisibles a "
            "simple vista); ×100 las hace claramente perceptibles. Sólo "
            "afecta a la visualización: el cálculo no cambia"
        ),
    )

    calc_combo: EnumProperty(
        name="Caso a comprobar",
        items=[
            ("ULS_LeadL", "Resistencia — uso dominante",
             "Comprueba la rotura cuando el peso de trabajo es lo crítico "
             "(útil cuando hay mucha carga sobre las plataformas)"),
            ("ULS_LeadW", "Resistencia — viento dominante",
             "Comprueba la rotura cuando el viento es lo crítico "
             "(el caso más exigente para andamios altos / expuestos)"),
            ("ULS_Uplift", "Resistencia — levantamiento por viento",
             "Verifica que el viento no levanta la estructura "
             "(carga de uso minorada)"),
            ("SLS_char_L", "Servicio — deformación característica",
             "Comprueba flecha y deformaciones bajo cargas habituales"),
            ("SLS_freq_L", "Servicio — deformación frecuente",
             "Como característica pero con cargas reducidas (frecuencia diaria)"),
            ("SLS_quasi", "Servicio — deformación casi-permanente",
             "Cargas que actúan la mayor parte del tiempo"),
        ],
        default="ULS_LeadL",
        description="Selecciona qué tipo de comprobación quieres realizar. "
                    "Para certificar un andamio normalmente se ejecutan "
                    "ULS — uso dominante y ULS — viento dominante",
    )


# ---------------------------------------------------------------------------
# Operators
# ---------------------------------------------------------------------------

def _new_empty(name, location, scene_collection):
    obj = bpy.data.objects.new(name, None)
    obj.empty_display_type = 'PLAIN_AXES'
    obj.empty_display_size = 0.5
    scene_collection.objects.link(obj)
    obj.location = location
    return obj


def _next_point_name(props):
    used = {it.obj.name for it in props.path_points if it.obj is not None}
    i = 0
    while True:
        name = f"Andamio_P{i:02d}"
        if name not in used and name not in bpy.data.objects:
            return name
        i += 1


class ANDAMIOS_OT_path_add(Operator):
    bl_idname = "andamios.path_add"
    bl_label = "Añadir punto a la trayectoria"
    bl_options = {'REGISTER', 'UNDO'}

    at_cursor: BoolProperty(default=False)

    def execute(self, context):
        props = context.scene.andamios_props
        item = props.path_points.add()
        if self.at_cursor:
            cursor = context.scene.cursor.location.copy()
            name = _next_point_name(props)
            obj = _new_empty(name, cursor, context.scene.collection)
            item.obj = obj
        props.active_path_index = len(props.path_points) - 1
        return {'FINISHED'}


class ANDAMIOS_OT_path_remove(Operator):
    bl_idname = "andamios.path_remove"
    bl_label = "Eliminar punto"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return len(context.scene.andamios_props.path_points) > 0

    def execute(self, context):
        props = context.scene.andamios_props
        idx = props.active_path_index
        if 0 <= idx < len(props.path_points):
            props.path_points.remove(idx)
            props.active_path_index = max(0, min(idx, len(props.path_points) - 1))
        return {'FINISHED'}


class ANDAMIOS_OT_path_move(Operator):
    bl_idname = "andamios.path_move"
    bl_label = "Mover punto"
    bl_options = {'REGISTER', 'UNDO'}

    direction: EnumProperty(items=[('UP', "Up", ""), ('DOWN', "Down", "")])

    def execute(self, context):
        props = context.scene.andamios_props
        idx = props.active_path_index
        n = len(props.path_points)
        if n < 2:
            return {'CANCELLED'}
        if self.direction == 'UP' and idx > 0:
            props.path_points.move(idx, idx - 1)
            props.active_path_index = idx - 1
        elif self.direction == 'DOWN' and idx < n - 1:
            props.path_points.move(idx, idx + 1)
            props.active_path_index = idx + 1
        return {'FINISHED'}


def _next_indicator_name():
    i = 0
    while True:
        name = f"Andamio_LadderHandle_{i:02d}"
        if name not in bpy.data.objects:
            return name
        i += 1


class ANDAMIOS_OT_ladder_add(Operator):
    bl_idname = "andamios.ladder_add"
    bl_label = "Añadir escalera"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        props = context.scene.andamios_props
        slot = props.ladder_slots.add()
        n = len(props.ladder_slots)
        # Distribute evenly along the path on add
        for i, s in enumerate(props.ladder_slots):
            s.position = (i + 0.5) / n
        # Create indicator empty (cone pointing up)
        name = _next_indicator_name()
        ind = bpy.data.objects.new(name, None)
        ind.empty_display_type = 'CONE'
        ind.empty_display_size = 0.40
        ind.show_name = True
        context.scene.collection.objects.link(ind)
        slot.indicator = ind
        # Position all indicators (their slot positions just changed)
        _update_all_ladder_indicators(props)
        props.active_ladder_slot = n - 1
        return {'FINISHED'}


class ANDAMIOS_OT_ladder_remove(Operator):
    bl_idname = "andamios.ladder_remove"
    bl_label = "Eliminar escalera"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return len(context.scene.andamios_props.ladder_slots) > 0

    def execute(self, context):
        props = context.scene.andamios_props
        idx = props.active_ladder_slot
        if 0 <= idx < len(props.ladder_slots):
            slot = props.ladder_slots[idx]
            if slot.indicator is not None:
                bpy.data.objects.remove(slot.indicator, do_unlink=True)
            props.ladder_slots.remove(idx)
            props.active_ladder_slot = max(0, min(idx, len(props.ladder_slots) - 1))
        return {'FINISHED'}


class ANDAMIOS_OT_generate(Operator):
    bl_idname = "andamios.generate"
    bl_label = "Generar / Actualizar andamios"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        props = context.scene.andamios_props
        try:
            from calc import diagnostics as _diag
            with _diag.breadcrumb_op(
                "manual_generate",
                n_path=len(_path_objects(props)),
                floors=int(getattr(props, "floor_count", 0)),
                catalog=str(getattr(props, "bay_length_catalog", "?")),
            ):
                stats = generate_scaffold(props, context)
        except Exception as e:
            self.report({'ERROR'}, str(e))
            return {'CANCELLED'}
        _store_stats(props, stats)
        self.report({'INFO'}, props.last_summary)
        return {'FINISHED'}


class ANDAMIOS_OT_cutout_add(Operator):
    """Añade una caja de recorte junto al cursor 3D, del tamaño de un vano y una
    planta. Muévela (G) y escálala (S): lo que tape se quita del andamio"""
    bl_idname = "andamios.cutout_add"
    bl_label = "Añadir caja de recorte"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        props = context.scene.andamios_props
        pts = [Vector(p) for p in path_points_from_props(props)]
        if len(pts) < 2:
            self.report({'WARNING'}, "Define primero la trayectoria (al menos 2 puntos).")
            return {'CANCELLED'}
        cur = context.scene.cursor.location.copy()
        # Tramo del recorrido más cercano al cursor (en planta)
        best = None
        segs = list(zip(pts[:-1], pts[1:]))
        if props.closed_loop and len(pts) >= 3:
            segs.append((pts[-1], pts[0]))
        for a, b in segs:
            ab = (b - a).to_2d()
            L2 = ab.length_squared
            if L2 < 1e-12:
                continue
            t = max(0.0, min(1.0, (cur.to_2d() - a.to_2d()).dot(ab) / L2))
            q = a.to_2d() + ab * t
            d = (cur.to_2d() - q).length
            if best is None or d < best[0]:
                best = (d, a, b, t)
        _, a, b, t = best
        fwd = (b - a).to_2d().normalized()
        perp = Vector((-fwd.y, fwd.x))
        h = max(0.5, props.floor_height)
        bay = max(0.5, props.section_length)
        depth = props.scaffold_depth
        base = props.base_z
        band = max(0, min(props.floor_count - 1, int((cur.z - base) // h)))
        p2 = a.to_2d() + (b - a).to_2d() * t + perp * (depth * 0.5)
        center = Vector((p2.x, p2.y, base + (band + 0.5) * h))

        mesh = bpy.data.meshes.new("Recorte")
        bm = bmesh.new()
        bmesh.ops.create_cube(bm, size=1.0)
        bm.to_mesh(mesh)
        bm.free()
        obj = bpy.data.objects.new("Recorte", mesh)
        _cutout_collection(context).objects.link(obj)
        obj.location = center
        obj.rotation_euler = (0.0, 0.0, atan2(fwd.y, fwd.x))
        obj.scale = (bay, depth + 0.6, h)
        obj.display_type = 'WIRE'
        obj.show_in_front = True
        obj.color = (0.9, 0.1, 0.1, 1.0)
        obj.hide_render = True
        obj["andamio_recorte"] = True
        for o in context.selected_objects:
            o.select_set(False)
        obj.select_set(True)
        context.view_layer.objects.active = obj
        self.report({'INFO'}, "Caja de recorte añadida: colócala con G (mover) y S (escalar) "
                              "y pulsa «Aplicar recortes».")
        return {'FINISHED'}


# ---------------------------------------------------------------------------
# Choques con el edificio
# ---------------------------------------------------------------------------

_CLASH_INSET = 0.03          # m: un roce de menos de 3 cm no cuenta como choque
_CLASH_TAG = "andamio_choque"


def _clash_building_objects(props, context):
    """Mallas del edificio: la colección elegida o, si no hay, la selección."""
    skip = set()
    for name in (SCAFFOLD_COLLECTION, CUTOUT_COLLECTION):
        coll = bpy.data.collections.get(name)
        if coll:
            skip.update(o.name for o in coll.all_objects)
    skip.update(o.name for o in _path_objects(props))
    if props.clash_collection is not None:
        pool = props.clash_collection.all_objects
    else:
        pool = context.selected_objects
    return [o for o in pool if o.type == 'MESH' and o.name not in skip]


def _clash_bvh(objs, context):
    from mathutils.bvhtree import BVHTree
    dg = context.evaluated_depsgraph_get()
    verts, polys = [], []
    for o in objs:
        ev = o.evaluated_get(dg)
        me = ev.to_mesh()
        try:
            mw = ev.matrix_world
            base = len(verts)
            verts.extend(mw @ v.co for v in me.vertices)
            polys.extend(tuple(base + i for i in p.vertices) for p in me.polygons)
        finally:
            ev.to_mesh_clear()
    if not polys:
        return None
    return BVHTree.FromPolygons(verts, polys)


def _cell_hits_building(bvh, cell):
    """True si la celda (prisma vano × planta, encogido 3 cm) toca el edificio
    o está metida dentro."""
    from mathutils.bvhtree import BVHTree
    quad = [Vector((x, y)) for x, y in cell["quad"]]
    ctr = sum(quad, Vector((0.0, 0.0))) / 4.0
    q2 = []
    for v in quad:
        d = v - ctr
        L = d.length
        q2.append(v - d * min(0.45, _CLASH_INSET / L) if L > 1e-9 else v)
    z0, z1 = cell["z0"] + _CLASH_INSET, cell["z1"] - _CLASH_INSET
    verts = [Vector((v.x, v.y, z0)) for v in q2] + [Vector((v.x, v.y, z1)) for v in q2]
    faces = [(0, 1, 2, 3), (4, 7, 6, 5), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)]
    if bvh.overlap(BVHTree.FromPolygons(verts, faces)):
        return True
    c3 = Vector((ctr.x, ctr.y, (z0 + z1) * 0.5))
    loc, nrm, _i, dist = bvh.find_nearest(c3)
    return loc is not None and (c3 - loc).dot(nrm) < 0.0


def _parts_touching_building(bvh, parts):
    """Barras (tubos) que atraviesan una superficie del edificio. Se ignoran
    anclajes y husillos, que tocan la fachada / el suelo a propósito."""
    out = []
    for p in parts:
        if p.kind != "tube" or p.name.startswith(("Tie_", "Jack_")):
            continue
        a, b = Vector(p.geom["p1"]), Vector(p.geom["p2"])
        d = b - a
        L = d.length
        if L < 0.05:
            continue
        d.normalize()
        hit = bvh.ray_cast(a + d * 0.02, d, L - 0.04)
        if hit[0] is not None:
            out.append(p.name)
    return out


_CLASH_LABELS = (("Pole_", "postes"), ("Ledger_", "travesaños"), ("Girder_", "vigas puente"),
                 ("Brace_", "cruces"), ("HBrace_", "cruces"), ("Rail_", "barandillas"),
                 ("Toe_", "rodapiés"), ("Ladder_", "escaleras"))


def _clash_summary(names):
    counts = {}
    for n in names:
        lab = next((l for pre, l in _CLASH_LABELS if n.startswith(pre)), "otras piezas")
        counts[lab] = counts.get(lab, 0) + 1
    return ", ".join(f"{v} {k}" for k, v in counts.items())


def _remove_auto_clash_boxes():
    coll = bpy.data.collections.get(CUTOUT_COLLECTION)
    n = 0
    for o in list(coll.all_objects) if coll else []:
        if o.get(_CLASH_TAG):
            mesh = o.data
            bpy.data.objects.remove(o, do_unlink=True)
            if mesh and mesh.users == 0:
                bpy.data.meshes.remove(mesh)
            n += 1
    return n


def _new_box_object(context, box, name, color, tag=None):
    """Objeto caja (cubo de 1 m escalado) a partir de {"center", "axes"} (semiejes)."""
    from mathutils import Matrix
    mesh = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    _cutout_collection(context).objects.link(obj)
    a = [Vector(v) * 2.0 for v in box["axes"]]
    M = Matrix.Identity(4)
    for r in range(3):
        M[r][0], M[r][1], M[r][2], M[r][3] = a[0][r], a[1][r], a[2][r], box["center"][r]
    obj.matrix_world = M
    obj.display_type = 'WIRE'
    obj.show_in_front = True
    obj.color = color
    obj.hide_render = True
    obj["andamio_recorte"] = True
    if tag:
        obj[tag] = True
    return obj


class ANDAMIOS_OT_clash_detect(Operator):
    """Busca qué vanos y plantas del andamio se meten en el edificio, los quita con
    cajas de recorte (naranjas) y avisa de las barras que aún lo tocan"""
    bl_idname = "andamios.clash_detect"
    bl_label = "Detectar choques y recortar"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        from andamios_core.clash import clash_boxes
        from andamios_core.parts import PartsBuilder
        props = context.scene.andamios_props
        if len(_path_objects(props)) < 2:
            self.report({'WARNING'}, "Define primero la trayectoria (al menos 2 puntos).")
            return {'CANCELLED'}
        objs = _clash_building_objects(props, context)
        if not objs:
            self.report({'WARNING'}, "Elige la colección del edificio (o selecciona sus objetos).")
            return {'CANCELLED'}
        bvh = _clash_bvh(objs, context)
        if bvh is None:
            self.report({'WARNING'}, "El edificio no tiene caras.")
            return {'CANCELLED'}
        _remove_auto_clash_boxes()
        pts = path_points_from_props(props)
        cells = []
        _core_generate_scaffold(pts, scaffold_params_from_props(props), PartsBuilder(),
                                cells_out=cells)
        hits = {(c["bay"], c["floor"]) for c in cells if _cell_hits_building(bvh, c)}
        boxes = clash_boxes(cells, hits)
        for b in boxes:
            _new_box_object(context, b, "Choque", (1.0, 0.55, 0.0, 1.0), _CLASH_TAG)
        # Aplicar y comprobar lo que queda
        stats = generate_scaffold(props, context)
        _store_stats(props, stats)
        pb = PartsBuilder()
        _core_generate_scaffold(pts, scaffold_params_from_props(props), pb)
        touching = _parts_touching_building(bvh, pb.parts)
        props.clash_parts = ",".join(touching)
        msgs = []
        if hits:
            msgs.append(f"Choques con el edificio: {len(hits)} celdas (vano × planta) quitadas "
                        f"con {len(boxes)} caja{'s' if len(boxes) != 1 else ''} naranja"
                        f"{'s' if len(boxes) != 1 else ''}.")
        if touching:
            msgs.append(f"Aún tocan el edificio: {_clash_summary(touching)}. Pulsa «Seleccionar "
                        f"piezas que chocan» para verlas; mueve la trayectoria o añade una caja.")
        if msgs:
            props.last_warnings = "\n".join(msgs + ([props.last_warnings] if props.last_warnings else []))
        if not hits and not touching:
            self.report({'INFO'}, "Sin choques con el edificio.")
        else:
            self.report({'WARNING'} if touching else {'INFO'}, " ".join(msgs))
        return {'FINISHED'}


class ANDAMIOS_OT_clash_clear(Operator):
    """Borra las cajas de recorte creadas por «Detectar choques» y regenera"""
    bl_idname = "andamios.clash_clear"
    bl_label = "Quitar recortes por choque"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        props = context.scene.andamios_props
        n = _remove_auto_clash_boxes()
        props.clash_parts = ""
        if n and len(_path_objects(props)) >= 2:
            _store_stats(props, generate_scaffold(props, context))
        self.report({'INFO'}, f"{n} caja(s) de choque borradas.")
        return {'FINISHED'}


class ANDAMIOS_OT_clash_select(Operator):
    """Selecciona las barras del andamio que todavía tocan el edificio"""
    bl_idname = "andamios.clash_select"
    bl_label = "Seleccionar piezas que chocan"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        names = [n for n in context.scene.andamios_props.clash_parts.split(",") if n]
        for o in context.selected_objects:
            o.select_set(False)
        found = [bpy.data.objects.get(n) for n in names]
        found = [o for o in found if o is not None]
        for o in found:
            o.hide_set(False)
            o.select_set(True)
        if found:
            context.view_layer.objects.active = found[0]
        self.report({'INFO'}, f"{len(found)} pieza(s) seleccionadas (pulsa . del teclado numérico para centrar).")
        return {'FINISHED'}


class ANDAMIOS_OT_cutout_apply(Operator):
    """Regenera el andamio quitando lo que tapan las cajas de recorte"""
    bl_idname = "andamios.cutout_apply"
    bl_label = "Aplicar recortes"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        props = context.scene.andamios_props
        if len(_path_objects(props)) < 2:
            self.report({'WARNING'}, "Define primero la trayectoria (al menos 2 puntos).")
            return {'CANCELLED'}
        try:
            _store_stats(props, generate_scaffold(props, context))
        except Exception as e:  # noqa: BLE001
            self.report({'ERROR'}, str(e))
            return {'CANCELLED'}
        self.report({'INFO'}, props.last_summary)
        return {'FINISHED'}


class ANDAMIOS_OT_cutout_remove(Operator):
    """Borra las cajas de recorte seleccionadas (o la última si no hay ninguna seleccionada)"""
    bl_idname = "andamios.cutout_remove"
    bl_label = "Quitar caja de recorte"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        coll = bpy.data.collections.get(CUTOUT_COLLECTION)
        boxes = [o for o in (coll.all_objects if coll else []) if o.type == 'MESH']
        if not boxes:
            return {'CANCELLED'}
        sel = [o for o in boxes if o.select_get()] or [boxes[-1]]
        for o in sel:
            mesh = o.data
            bpy.data.objects.remove(o, do_unlink=True)
            if mesh and mesh.users == 0:
                bpy.data.meshes.remove(mesh)
        return {'FINISHED'}


class ANDAMIOS_OT_cutout_select(Operator):
    """Selecciona esta caja de recorte"""
    bl_idname = "andamios.cutout_select"
    bl_label = "Seleccionar caja de recorte"
    bl_options = {'REGISTER', 'UNDO'}
    name: StringProperty()

    def execute(self, context):
        obj = bpy.data.objects.get(self.name)
        if obj is None:
            return {'CANCELLED'}
        for o in context.selected_objects:
            o.select_set(False)
        if obj.hide_get():
            obj.hide_set(False)
        obj.select_set(True)
        context.view_layer.objects.active = obj
        return {'FINISHED'}


class ANDAMIOS_OT_diag_export(Operator):
    """Exporta un informe de diagnóstico del addon (breadcrumbs +
    faulthandler log + estado actual) a un .txt para enviar."""
    bl_idname = "andamios.diag_export"
    bl_label = "Exportar diagnóstico (.txt)"
    bl_description = (
        "Genera un informe con las últimas operaciones del addon, "
        "los crashes capturados por faulthandler y un snapshot del "
        "estado actual. Útil cuando Blender se cierra de golpe — "
        "envía este fichero para diagnosticar la causa."
    )

    filepath: StringProperty(subtype='FILE_PATH')
    filename_ext = ".txt"

    def invoke(self, context, event):
        if not self.filepath:
            self.filepath = bpy.path.abspath("//andamios_diag.txt")
        context.window_manager.fileselect_add(self)
        return {'RUNNING_MODAL'}

    def execute(self, context):
        try:
            from calc import diagnostics as _diag
            text = _diag.export_diagnostic_text(context.scene)
        except Exception as e:
            self.report({'ERROR'}, f"No se pudo generar el informe: {e}")
            return {'CANCELLED'}
        try:
            with open(bpy.path.abspath(self.filepath), 'w', encoding='utf-8') as f:
                f.write(text)
        except OSError as e:
            self.report({'ERROR'}, f"No se pudo escribir: {e}")
            return {'CANCELLED'}
        self.report({'INFO'}, f"Diagnóstico escrito en {self.filepath}")
        return {'FINISHED'}


class ANDAMIOS_OT_diag_clear(Operator):
    """Borra el log de breadcrumbs (empezar de cero)."""
    bl_idname = "andamios.diag_clear"
    bl_label = "Limpiar log de diagnóstico"
    bl_description = "Borra el historial de operaciones registradas por el addon"
    bl_options = {'REGISTER'}

    def execute(self, context):
        try:
            from calc import diagnostics as _diag
            _diag.clear_breadcrumbs()
            _diag.log_breadcrumb("diag_log_cleared")
        except Exception as e:
            self.report({'ERROR'}, f"Error: {e}")
            return {'CANCELLED'}
        self.report({'INFO'}, "Log de diagnóstico limpiado")
        return {'FINISHED'}


class ANDAMIOS_OT_clear(Operator):
    bl_idname = "andamios.clear"
    bl_label = "Borrar andamios"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        _clear_collection(SCAFFOLD_COLLECTION)
        context.scene.andamios_props.last_summary = ""
        context.scene.andamios_props.last_warnings = ""
        return {'FINISHED'}


class ANDAMIOS_OT_deck_audit(Operator):
    bl_idname = "andamios.deck_audit"
    bl_label = "Auditoría bandejas"
    bl_description = "Recorre todas las bandejas, verifica EN 12811-1 y reporta utilizaciones"
    bl_options = {'REGISTER'}

    def execute(self, context):
        audit = _audit_decks_in_scene()
        if audit is None:
            self.report({'ERROR'}, "Genera el andamio primero")
            return {'CANCELLED'}
        msg = (
            f"{audit['n_with_id']} bandejas catalogadas · "
            f"peso {audit['total_weight_kg']:.1f} kg · "
            f"OK {audit['n_pass']} / FAIL {audit['n_fail']} · "
            f"peor util = {audit['worst_util']:.3f} ({audit['worst_name']})"
        )
        self.report({'INFO'}, msg)
        # Detailed breakdown to system console
        print("\n=== AUDITORÍA RINGLOCK EU ===")
        print(f"  Bandejas catalogadas: {audit['n_with_id']}")
        print(f"  Peso total:           {audit['total_weight_kg']:.1f} kg")
        print(f"  No-match (>5 mm):     {audit['n_unmatched']}")
        print(f"  Verificación SLS:     {audit['n_pass']} OK / {audit['n_fail']} FAIL")
        print(f"  Peor utilización:     {audit['worst_util']:.3f} → {audit['worst_name']}")
        print(f"  Distribución por id:")
        for did, n in audit['by_id'].items():
            spec = _deck_spec(did)
            print(f"    {n:3d}× {did:30s}  ({spec['self_weight_kg']:.1f} kg/u, clase {spec['load_class']})")
        # Save into the scene props so the panel can show a snapshot
        context.scene.andamios_props.last_summary = msg
        return {'FINISHED'}


class ANDAMIOS_OT_deck_auto_cover(Operator):
    bl_idname = "andamios.deck_auto_cover"
    bl_label = "Auto-cubrir bandejas"
    bl_description = (
        "Busca la mejor combinación de bandejas Ringlock (0.19/0.32/0.61 m) que cubra "
        "scaffold_depth con hueco ≤ 25 mm (EN 12811-1). "
        "Si la combinación es uniforme la aplica y regenera; si es mixta sólo la reporta."
    )
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        props = context.scene.andamios_props
        sug = _suggest_deck_cover(props.scaffold_depth, DECK_GAP_MAX_MM)
        widths_txt = " + ".join(f"{w:.2f}" for w in sug["widths"])
        gap = sug["gap_mm"]
        gap_disp = max(0.0, gap) if sug["within_tol"] else gap
        if sug["uniform"] and sug["within_tol"]:
            props.deck_planks_count = sug["n"]
            props.deck_plank_width = sug["widths"][0]
            bpy.ops.andamios.generate()
            self.report(
                {'INFO'},
                f"Aplicado {sug['n']}× {sug['widths'][0]:.2f} m → hueco {gap_disp:.0f} mm",
            )
            return {'FINISHED'}
        if sug["within_tol"]:
            self.report(
                {'WARNING'},
                f"Mejor combinación: {widths_txt} m (hueco {gap_disp:.0f} mm). "
                f"Es mixta — props uniformes no la pueden aplicar; ajusta manualmente.",
            )
        else:
            self.report(
                {'WARNING'},
                f"Sin combinación dentro de tolerancia. "
                f"Mejor aproximación: {widths_txt} m (gap {gap:+.0f} mm).",
            )
        return {'FINISHED'}


class ANDAMIOS_OT_export_bom(Operator):
    bl_idname = "andamios.export_bom"
    bl_label = "Exportar lista de materiales (CSV)"

    filepath: StringProperty(subtype='FILE_PATH')

    def invoke(self, context, event):
        self.filepath = bpy.path.abspath("//andamios_bom.csv")
        context.window_manager.fileselect_add(self)
        return {'RUNNING_MODAL'}

    def execute(self, context):
        coll = bpy.data.collections.get(SCAFFOLD_COLLECTION)
        if coll is None:
            self.report({'ERROR'}, "Genera primero el andamio.")
            return {'CANCELLED'}
        counts = {sub.name: len(sub.objects) for sub in coll.children}
        try:
            with open(bpy.path.abspath(self.filepath), 'w', encoding='utf-8') as f:
                f.write("Categoria,Cantidad\n")
                for k, v in counts.items():
                    f.write(f"{k},{v}\n")
        except OSError as e:
            self.report({'ERROR'}, f"No se pudo escribir: {e}")
            return {'CANCELLED'}
        self.report({'INFO'}, f"Exportado a {self.filepath}")
        return {'FINISHED'}


# ---------------------------------------------------------------------------
# UI
# ---------------------------------------------------------------------------

class ANDAMIOS_UL_path(UIList):
    def draw_item(self, context, layout, data, item, icon, active_data, active_propname, index):
        if self.layout_type in {'DEFAULT', 'COMPACT'}:
            row = layout.row(align=True)
            row.label(text=f"P{index}", icon='EMPTY_AXIS')
            row.prop(item, "obj", text="")
        elif self.layout_type == 'GRID':
            layout.alignment = 'CENTER'
            layout.label(text=f"P{index}")


class ANDAMIOS_UL_ladders(UIList):
    def draw_item(self, context, layout, data, item, icon, active_data, active_propname, index):
        if self.layout_type in {'DEFAULT', 'COMPACT'}:
            row = layout.row(align=True)
            row.label(text=f"L{index}", icon='MOD_DECIM')
            row.prop(item, "position", text="", slider=True)
        elif self.layout_type == 'GRID':
            layout.alignment = 'CENTER'
            layout.label(text=f"L{index}")


class ANDAMIOS_PT_panel(Panel):
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "Andamios"
    bl_label = "Andamios trayectoria"

    def draw(self, context):
        layout = self.layout
        props = context.scene.andamios_props

        # Preset rápido en lo alto del panel
        layout.prop(props, "preset")

        box = layout.box()
        box.label(text="Trayectoria (polilínea)", icon='IPO_LINEAR')
        row = box.row()
        row.template_list(
            "ANDAMIOS_UL_path", "",
            props, "path_points",
            props, "active_path_index",
            rows=4,
        )
        col = row.column(align=True)
        op = col.operator("andamios.path_add", icon='ADD', text="")
        op.at_cursor = False
        col.operator("andamios.path_remove", icon='REMOVE', text="")
        col.separator()
        op = col.operator("andamios.path_move", icon='TRIA_UP', text="")
        op.direction = 'UP'
        op = col.operator("andamios.path_move", icon='TRIA_DOWN', text="")
        op.direction = 'DOWN'
        col.separator()
        op = col.operator("andamios.path_add", icon='CURSOR', text="")
        op.at_cursor = True
        box.prop(props, "base_z")
        box.prop(props, "jack_height")
        # Catálogo de postes (selector en línea como con bays)
        row_pc = box.row(align=True)
        row_pc.prop(props, "pole_length_catalog", expand=True)
        sub_pl = box.row()
        sub_pl.enabled = (props.pole_length_catalog == 'UNIFORM')
        sub_pl.prop(props, "pole_segment_length")
        row_r = box.row(align=True)
        row_r.prop(props, "add_rosettes")
        sub_r = row_r.row()
        sub_r.enabled = props.add_rosettes
        sub_r.prop(props, "rosette_pitch")
        box.prop(props, "closed_loop")
        box.prop(props, "use_terrain_z")

        box = layout.box()
        box.label(text="Dimensiones", icon='ARROW_LEFTRIGHT')
        # Catálogo de longitudes como botones expandidos
        row = box.row(align=True)
        row.prop(props, "bay_length_catalog", expand=True)
        # section_length sólo aplica con UNIFORM
        sec = box.row()
        sec.enabled = (props.bay_length_catalog == 'UNIFORM')
        sec.prop(props, "section_length")
        box.prop(props, "scaffold_depth")
        box.prop(props, "floor_count")
        box.prop(props, "floor_height")
        # Validation warnings
        n_planks_fit = int(props.scaffold_depth / max(0.05, props.deck_plank_width)) if props.add_decks else 0
        if props.add_decks and n_planks_fit < props.deck_planks_count:
            box.label(text=f"⚠ Solo entran {n_planks_fit} bandejas en {props.scaffold_depth:.2f} m", icon='ERROR')
        if props.add_ladders:
            from math import sqrt as _sqrt
            try:
                _tilt = _sqrt(max(0.0, props.ladder_length ** 2 - props.floor_height ** 2))
                est_bay_len = props.section_length
                if _tilt > est_bay_len - 0.1:
                    box.label(text=f"⚠ tilt {_tilt:.2f} m > vano {est_bay_len:.2f} m: la base puede salir", icon='ERROR')
            except ValueError:
                pass

        box = layout.box()
        box.label(text="Componentes", icon='MOD_BUILD')
        box.prop(props, "add_decks")
        sub_d = box.row(align=True)
        sub_d.enabled = props.add_decks
        sub_d.prop(props, "deck_planks_count")
        sub_d.prop(props, "deck_plank_width")
        sub_cp = box.row()
        sub_cp.enabled = props.add_decks
        sub_cp.prop(props, "add_corner_planks")
        sub_dm = box.row()
        sub_dm.enabled = props.add_decks
        sub_dm.prop(props, "deck_material_pref")
        box.prop(props, "guardrails")
        box.prop(props, "add_braces")
        sub_bp = box.row()
        sub_bp.enabled = props.add_braces
        sub_bp.prop(props, "brace_pattern")
        sub_sd = box.row()
        sub_sd.enabled = props.add_braces
        sub_sd.prop(props, "brace_subdivision")
        box.prop(props, "add_horizontal_braces")
        sub_h = box.row(align=True)
        sub_h.enabled = props.add_horizontal_braces
        sub_h.prop(props, "h_brace_every_floors")
        sub_h.prop(props, "h_brace_every_bays")
        row = box.row(align=True)
        row.prop(props, "add_ladders")
        sub = row.row()
        sub.enabled = props.add_ladders and not props.use_manual_ladders
        sub.prop(props, "ladder_every")
        sub_m = box.row()
        sub_m.enabled = props.add_ladders
        sub_m.prop(props, "use_manual_ladders")
        if props.use_manual_ladders:
            ladder_box = box.box()
            ladder_box.enabled = props.add_ladders
            row_l = ladder_box.row()
            row_l.template_list(
                "ANDAMIOS_UL_ladders", "",
                props, "ladder_slots",
                props, "active_ladder_slot",
                rows=3,
            )
            col_l = row_l.column(align=True)
            col_l.operator("andamios.ladder_add", icon='ADD', text="")
            col_l.operator("andamios.ladder_remove", icon='REMOVE', text="")
        sub2 = box.row(align=True)
        sub2.enabled = props.add_ladders
        sub2.prop(props, "ladder_length")
        sub2.prop(props, "ladder_width")
        sub3 = box.row()
        sub3.enabled = props.add_ladders
        sub3.prop(props, "lid_open_deg")

        box.prop(props, "add_ties")
        sub_t = box.row(align=True)
        sub_t.enabled = props.add_ties
        sub_t.prop(props, "tie_every_bays")
        sub_t.prop(props, "tie_every_floors")
        sub_t2 = box.row()
        sub_t2.enabled = props.add_ties
        sub_t2.prop(props, "tie_length")

        # ── Recortes (huecos) ───────────────────────────────────────────────
        box = layout.box()
        box.label(text="Recortes (huecos)", icon='MOD_BOOLEAN')
        hint = box.column(align=True)
        hint.scale_y = 0.75
        for ln in _wrap("Quita un trozo del andamio con una caja: lo que tape se elimina "
                        "y el resto queda montable (postes cortados, barandillas en los "
                        "bordes y viga puente si quitas la parte de abajo)."):
            hint.label(text=ln)
        row = box.row(align=True)
        row.operator("andamios.cutout_add", icon='ADD', text="Añadir caja")
        row.operator("andamios.cutout_remove", icon='REMOVE', text="Quitar")
        coll = bpy.data.collections.get(CUTOUT_COLLECTION)
        boxes = [o for o in (coll.all_objects if coll else []) if o.type == 'MESH']
        if boxes:
            col = box.column(align=True)
            for o in boxes:
                r = col.row(align=True)
                op = r.operator("andamios.cutout_select", text=o.name, icon='CUBE',
                                depress=o.select_get())
                op.name = o.name
                r.prop(o, "hide_viewport", text="", emboss=False)
            tip = box.column(align=True)
            tip.scale_y = 0.75
            tip.label(text="Colócala con G (mover) y S (escalar).", icon='INFO')
        pending = _cutouts_pending()
        if boxes or pending:
            if pending:
                warn = box.row()
                warn.alert = True
                warn.label(text="Cambios en las cajas sin aplicar", icon='ERROR')
            row = box.row()
            row.scale_y = 1.3
            row.operator("andamios.cutout_apply", icon='MOD_BOOLEAN', depress=pending)

        # ── Choques con el edificio ─────────────────────────────────────────
        box = layout.box()
        box.label(text="Choques con el edificio", icon='MOD_PHYSICS')
        hint = box.column(align=True)
        hint.scale_y = 0.75
        for ln in _wrap("Quita automáticamente los vanos y plantas que se meten en el "
                        "edificio (balcones, cornisas…) con cajas naranjas, y avisa de "
                        "las barras que aún lo tocan."):
            hint.label(text=ln)
        box.prop(props, "clash_collection")
        row = box.row()
        row.scale_y = 1.3
        row.operator("andamios.clash_detect", icon='VIEWZOOM')
        coll = bpy.data.collections.get(CUTOUT_COLLECTION)
        if coll and any(o.get("andamio_choque") for o in coll.all_objects):
            box.operator("andamios.clash_clear", icon='TRASH')
        if props.clash_parts:
            n = len([x for x in props.clash_parts.split(",") if x])
            r = box.row()
            r.alert = True
            r.label(text=f"{n} barra(s) aún tocan el edificio", icon='ERROR')
            box.operator("andamios.clash_select", icon='RESTRICT_SELECT_OFF')

        # ── Catálogo Ringlock EU de bandejas (Fase 1) ───────────────────────
        box = layout.box()
        box.label(text="Bandejas — Catálogo Ringlock EU", icon='MESH_PLANE')
        rowf = box.row(align=True)
        rowf.prop(props, "deck_filter_width", text="Ancho")
        rowf.prop(props, "deck_filter_class", text="Clase")
        rowf.prop(props, "deck_filter_material", text="Material")
        box.prop(props, "selected_deck_id", text="")
        spec = _deck_spec(props.selected_deck_id)
        if spec is not None:
            info = box.column(align=True)
            info.label(text=f"{spec['nominal_length']:.2f} m × {spec['deck_width']:.2f} m · {spec['construction_type']}", icon='INFO')
            info.label(text=f"Clase {spec['load_class']} → qk = {spec['qk_uniform_kN_m2']:.2f} kN/m²")
            info.label(text=f"Peso: {spec['self_weight_kg']:.1f} kg · MRd = {spec['MRd_kNm']:.2f} kN·m · VRd = {spec['VRd_kN']:.1f} kN")
            info.label(text=f"Sistema: {spec['system_compatibility']} · CE")
            if spec.get("is_estimated"):
                info.label(text="⚠ Valores estructurales conservadores estimados", icon='ERROR')
        # Indicador de cobertura: hueco perp entre las N bandejas y el back row.
        if props.add_decks:
            tot_planks_w = props.deck_planks_count * props.deck_plank_width
            gap_perp_mm = (props.scaffold_depth - tot_planks_w) * 1000.0
            cov = box.row()
            if gap_perp_mm > DECK_GAP_MAX_MM:
                cov.label(text=f"⚠ Hueco perp {gap_perp_mm:.0f} mm > {int(DECK_GAP_MAX_MM)} mm (EN 12811-1)", icon='ERROR')
            elif gap_perp_mm < -1:
                cov.label(text=f"⚠ Bandejas exceden depth en {-gap_perp_mm:.0f} mm", icon='ERROR')
            else:
                cov.label(text=f"Hueco perp {gap_perp_mm:.0f} mm ≤ {int(DECK_GAP_MAX_MM)} mm ✓", icon='CHECKMARK')
        # Sugerencia de combinación (visible siempre que el hueco esté fuera de tolerancia)
        if props.add_decks:
            sug = _suggest_deck_cover(props.scaffold_depth, DECK_GAP_MAX_MM)
            current_gap_in_tol = 0 <= gap_perp_mm <= DECK_GAP_MAX_MM
            if not current_gap_in_tol and sug["within_tol"]:
                w_txt = " + ".join(f"{w:.2f}" for w in sug["widths"])
                box.label(
                    text=f"💡 Sugerido: {w_txt} m → hueco {sug['gap_mm']:.0f} mm",
                    icon='LIGHT',
                )
        # Botones de auditoría y auto-cubrir
        row_da = box.row(align=True)
        row_da.operator("andamios.deck_audit", icon='VIEWZOOM')
        row_da.operator("andamios.deck_auto_cover", icon='SHADERFX')

        # Colores por categoría (colapsable)
        box = layout.box()
        box.label(text="Colores", icon='COLOR')
        cgrid = box.grid_flow(row_major=True, columns=2, even_columns=True, even_rows=True, align=True)
        cgrid.prop(props, "color_postes", text="Postes")
        cgrid.prop(props, "color_travesanos", text="Travesaños")
        cgrid.prop(props, "color_plataformas", text="Plataformas")
        cgrid.prop(props, "color_cruces", text="Cruces")
        cgrid.prop(props, "color_escaleras", text="Escaleras")
        cgrid.prop(props, "color_barandillas", text="Barandillas")
        cgrid.prop(props, "color_trampillas", text="Trampillas")
        cgrid.prop(props, "color_anclajes", text="Anclajes")
        cgrid.prop(props, "color_husillos", text="Husillos")
        cgrid.prop(props, "color_acoples", text="Acoples")

        col = layout.column(align=True)
        col.scale_y = 1.4
        col.operator("andamios.generate", text="Generar / Actualizar", icon='FILE_REFRESH')
        row = layout.row(align=True)
        row.operator("andamios.clear", icon='X')
        row.operator("andamios.export_bom", icon='EXPORT')
        layout.prop(props, "auto_update", icon='AUTO')

        if props.last_summary:
            box = layout.box()
            box.label(text="Resumen:", icon='INFO')
            for line in props.last_summary.split("  |  "):
                box.label(text=line)
        if props.last_warnings:
            box = layout.box()
            box.label(text="Avisos", icon='ERROR')
            col = box.column(align=True)
            col.scale_y = 0.8
            for w in props.last_warnings.split("\n"):
                for k, ln in enumerate(_wrap(w)):
                    col.label(text=ln, icon='DOT' if k == 0 else 'BLANK1')

        # Reporte de errores del addon (no confundir con "Comprobar modelo"
        # del cálculo, que valida la geometría). Esta sección es solo para
        # cuando Blender ha fallado o se ha cerrado y necesitamos depurar.
        diag_box = layout.box()
        diag_box.label(text="Reporte de errores", icon='CONSOLE')
        diag_box.label(text="(Solo para depurar fallos)", icon='INFO')
        diag_row = diag_box.row(align=True)
        diag_row.operator("andamios.diag_export", text="Exportar log", icon='TEXT')
        diag_row.operator("andamios.diag_clear", text="", icon='TRASH')


# ---------------------------------------------------------------------------
# Register
# ---------------------------------------------------------------------------

CLASSES = (
    ANDAMIOS_PathPoint,
    ANDAMIOS_LadderSlot,
    ANDAMIOS_FailureEntry,
    ANDAMIOS_Props,
    ANDAMIOS_OT_path_add,
    ANDAMIOS_OT_path_remove,
    ANDAMIOS_OT_path_move,
    ANDAMIOS_OT_ladder_add,
    ANDAMIOS_OT_ladder_remove,
    ANDAMIOS_OT_generate,
    ANDAMIOS_OT_cutout_add,
    ANDAMIOS_OT_cutout_apply,
    ANDAMIOS_OT_clash_detect,
    ANDAMIOS_OT_clash_clear,
    ANDAMIOS_OT_clash_select,
    ANDAMIOS_OT_cutout_remove,
    ANDAMIOS_OT_cutout_select,
    ANDAMIOS_OT_clear,
    ANDAMIOS_OT_deck_audit,
    ANDAMIOS_OT_deck_auto_cover,
    ANDAMIOS_OT_export_bom,
    ANDAMIOS_OT_diag_export,
    ANDAMIOS_OT_diag_clear,
    ANDAMIOS_UL_path,
    ANDAMIOS_UL_ladders,
    ANDAMIOS_PT_panel,
)


def _ensure_calc_on_path():
    """Asegura que el directorio que contiene este archivo (donde vive calc/)
    está en sys.path. Necesario al ejecutar desde el Text Editor de Blender,
    que NO añade automáticamente la carpeta del script al path."""
    import os
    import sys
    here = None
    try:
        here = os.path.dirname(os.path.abspath(__file__))
    except NameError:
        # __file__ no definido (text block en memoria). Probamos a localizarlo
        # a través del Text Editor activo.
        try:
            text = bpy.context.space_data.text
            if text and text.filepath:
                here = os.path.dirname(os.path.abspath(bpy.path.abspath(text.filepath)))
        except Exception:
            pass
    if here and here not in sys.path:
        sys.path.insert(0, here)
        print(f"[andamios] sys.path += {here}")


def _ensure_user_site_packages():
    """Añade el directorio de paquetes de usuario (~/.local/.../site-packages)
    a sys.path. Blender embebe Python con `ENABLE_USER_SITE = False`, así que
    los módulos instalados con `pip install --user` (PyNite, scipy, etc.)
    no son visibles por defecto. Esta función los expone manualmente."""
    import os
    import site
    import sys
    user_site = site.getusersitepackages()
    if user_site and os.path.isdir(user_site) and user_site not in sys.path:
        sys.path.append(user_site)
        print(f"[andamios] sys.path += {user_site}")


def _ensure_pynite():
    """Auto-instala PyNiteFEA y numpy usando el pip de Blender si no están presentes."""
    try:
        from Pynite import FEModel3D  # noqa: F401
        return True
    except ImportError:
        pass
    import sys
    import subprocess
    python_exe = sys.executable
    print("[andamios] PyNiteFEA no encontrado — instalando dependencias de cálculo…")
    try:
        subprocess.run(
            [python_exe, "-m", "pip", "install", "--user", "--quiet",
             "PyNiteFEA", "numpy"],
            check=True,
            capture_output=True,
        )
        _ensure_user_site_packages()
        from Pynite import FEModel3D  # noqa: F401
        print("[andamios] PyNiteFEA instalado correctamente")
        return True
    except Exception as exc:
        print(f"[andamios] No se pudo instalar PyNiteFEA automáticamente: {exc}")
        return False


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)
    bpy.types.Scene.andamios_props = PointerProperty(type=ANDAMIOS_Props)
    _auto_register()
    _ensure_calc_on_path()
    _ensure_user_site_packages()
    _ensure_pynite()
    # Diagnóstico: faulthandler + breadcrumb del registro. Antes de cualquier
    # otra cosa que pueda romper, para no perder el rastro del propio
    # arranque.
    try:
        from calc import diagnostics as _diag
        log_path = _diag.enable_faulthandler()
        _diag.log_breadcrumb(
            "addon_register",
            version=".".join(str(x) for x in bl_info["version"]),
            faulthandler_log=str(log_path) if log_path else None,
        )
    except Exception as e:
        print(f"[andamios] Diagnóstico no disponible: {e}")
    try:
        from calc import ui as _calc_ui
        _calc_ui.register()
        print("[andamios] Cálculo estructural registrado correctamente")
    except Exception as e:
        import traceback
        print(f"[andamios] Cálculo estructural no disponible: {type(e).__name__}: {e}")
        traceback.print_exc()
    # Tutorial guiado in-Blender (overlay + state machine). Independiente
    # del cálculo: si el usuario no tiene PyNiteFEA, esto sigue funcionando.
    try:
        import tutorial_guide as _tut
        _tut.register()
        print("[andamios] Tutorial guiado registrado")
    except Exception as e:
        print(f"[andamios] Tutorial guiado no disponible: {e}")


def unregister():
    try:
        from calc import diagnostics as _diag
        _diag.log_breadcrumb("addon_unregister")
        _diag.disable_faulthandler()
    except Exception:
        pass
    try:
        import tutorial_guide as _tut
        _tut.unregister()
    except Exception:
        pass
    try:
        from calc import ui as _calc_ui
        _calc_ui.unregister()
    except Exception:
        pass
    _auto_unregister()
    del bpy.types.Scene.andamios_props
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)


if __name__ == "__main__":
    register()
