"""Generador procedural del andamio (núcleo, sin Blender).

Construye un andamio multidireccional a lo largo de una polilínea 3D: postes
(con husillos y empalmes), travesaños, plataformas con bandejas de catálogo,
trampillas, escaleras, barandillas y rodapiés, cruces de arriostramiento,
rosetas y anclajes. Las piezas se emiten a través de un `Builder`
(ver `parts.py`), así que el mismo código sirve para Blender y para la app.

Movido desde `andamios_addon.py` (v0.7.15) sin cambiar la geometría: los
nombres, posiciones y tamaños de cada pieza son los mismos.
"""

from __future__ import annotations

from math import atan2, ceil, cos, pi, radians, sin, sqrt

from .catalog import (
    PLANK_THICKNESS, TOEBOARD_HEIGHT, TUBE_DIAM,
    _BAY_LENGTH_CATALOGS, _POLE_LENGTH_CATALOGS, _RINGLOCK_DECK_CATALOG,
    _bay_lengths_for_segment, _deck_spec, _find_matching_deck,
)
from .parts import COLLECTIONS, ROOT_COLLECTION
from .vec import Vector


def _make_jack_base(B, top_pos, jack_height, name, coll):
    """Husillo de base: vástago + plato cuadrado bajo el pole.

    top_pos: posición donde el pole empieza (= top del husillo).
    El husillo se extiende hacia abajo por jack_height; el plato apoya en el suelo.
    """
    if jack_height <= 0.001:
        return None
    plate_z_bottom = top_pos.z - jack_height
    plate_thickness = 0.02
    plate_center = Vector((top_pos.x, top_pos.y, plate_z_bottom + plate_thickness * 0.5))
    plate = B.box(plate_center, (0.15, 0.15, plate_thickness), f"{name}_plate", coll)
    rod_bot = Vector((top_pos.x, top_pos.y, plate_z_bottom + plate_thickness))
    B.tube(rod_bot, top_pos, TUBE_DIAM * 0.85, f"{name}_rod", coll)
    return plate


def _make_quad_plank(B, quad_xy, name, coll, thickness, z_top):
    """Create a planar 4-vertex plank from XY-positions. Top face at z_top."""
    z_bot = z_top - thickness
    v_bot = [(p.x, p.y, z_bot) for p in quad_xy]
    v_top = [(p.x, p.y, z_top) for p in quad_xy]
    return B.prism(v_bot, v_top, name, coll, origin=None)


def _make_trapdoor_lid(B, hinge_world, hinge_dir_xy, away_dir_xy, length, width, thickness, open_angle_rad, name, coll):
    """Create a hinged trapdoor lid as a tilted-up plank.

    hinge_world: world position of the hinge edge midpoint (Vector)
    hinge_dir_xy: unit XY vector along the hinge edge (mesh-local +x)
    away_dir_xy:  unit XY vector pointing from the hinge into the lid when CLOSED
    length:       lid dimension along the hinge
    width:        lid dimension from hinge to free edge (when closed)
    open_angle_rad: 0 = lid lying flat on the deck, pi/2 = vertical
    """
    h = Vector(hinge_dir_xy).normalized()
    a_closed = Vector(away_dir_xy).normalized()
    up = Vector((0.0, 0.0, 1.0))
    # Rotation around the hinge axis: y' = y cos θ + z sin θ, z' = -y sin θ + z cos θ
    a_tilted = a_closed * cos(open_angle_rad) + up * sin(open_angle_rad)
    z_tilted = -a_closed * sin(open_angle_rad) + up * cos(open_angle_rad)

    half_l = length * 0.5
    base = [
        h * (-half_l),
        h * ( half_l),
        h * ( half_l) + a_tilted * width,
        h * (-half_l) + a_tilted * width,
    ]
    top = [v + z_tilted * thickness for v in base]

    return B.prism([p.to_tuple() for p in base], [p.to_tuple() for p in top],
                   name, coll, origin=hinge_world)


def _make_hinge_marker(B, hinge_world, hinge_axis_xy, lid_length, name, coll):
    """Two cylindrical knuckles + a thin pin going through them along the hinge axis.

    The pin makes the hinge geometry obvious from any angle — workers can see at a
    glance which way the trapdoor opens.
    """
    a = Vector(hinge_axis_xy).normalized()
    knuckle_len = 0.06
    knuckle_diam = 0.035
    pin_diam = TUBE_DIAM * 0.20
    pin_len = lid_length * 0.85
    objs = []
    for offset_factor, suffix in ((-0.30, "L"), (+0.30, "R")):
        center = hinge_world + a * (offset_factor * lid_length)
        p1 = center - a * (knuckle_len * 0.5)
        p2 = center + a * (knuckle_len * 0.5)
        o = B.tube(p1, p2, knuckle_diam, f"{name}_{suffix}", coll)
        if o is not None:
            objs.append(o)
    p1 = hinge_world - a * (pin_len * 0.5)
    p2 = hinge_world + a * (pin_len * 0.5)
    o = B.tube(p1, p2, pin_diam, f"{name}_pin", coll)
    if o is not None:
        objs.append(o)
    return objs


def _make_lid_handle(B, hinge_world, hinge_dir_xy, away_dir_xy, lid_length, lid_width,
                     open_angle_rad, name, coll):
    """U-shaped handle on the free edge of the trapdoor lid.

    Two short posts perpendicular to the lid surface joined by a horizontal bar.
    Spans ~40 % of the hinge-edge length.
    """
    h = Vector(hinge_dir_xy).normalized()
    a_closed = Vector(away_dir_xy).normalized()
    up = Vector((0.0, 0.0, 1.0))
    a_tilted = a_closed * cos(open_angle_rad) + up * sin(open_angle_rad)
    z_tilted = -a_closed * sin(open_angle_rad) + up * cos(open_angle_rad)
    free_mid = hinge_world + a_tilted * (lid_width * 0.92)
    handle_height = 0.05
    handle_span = lid_length * 0.40
    p_left = free_mid + h * (-handle_span * 0.5)
    p_right = free_mid + h * (+handle_span * 0.5)
    p_left_top = p_left + z_tilted * handle_height
    p_right_top = p_right + z_tilted * handle_height
    handle_d = TUBE_DIAM * 0.30
    B.tube(p_left, p_left_top, handle_d, f"{name}_l", coll)
    B.tube(p_right, p_right_top, handle_d, f"{name}_r", coll)
    B.tube(p_left_top, p_right_top, handle_d, f"{name}_bar", coll)


def _ladder(B, p_bottom, p_top, width, rung_count, name, coll, side_axis=None):
    p_bot = Vector(p_bottom)
    p_top = Vector(p_top)
    up = p_top - p_bot
    if up.length < 1e-6 or rung_count <= 0:
        return []
    if side_axis is not None:
        side_v = Vector(side_axis)
        side_v.z = 0.0
        if side_v.length < 1e-6:
            side_v = Vector((1.0, 0.0, 0.0))
        side = side_v.normalized() * (width * 0.5)
    else:
        side = Vector((up.y, -up.x, 0.0))
        if side.length < 1e-6:
            side = Vector((1.0, 0.0, 0.0))
        side = side.normalized() * (width * 0.5)

    rail_d = TUBE_DIAM * 0.6
    rung_d = TUBE_DIAM * 0.5

    objs = []
    rail_a = B.tube(p_bot + side, p_top + side, rail_d, f"{name}_rail_a", coll)
    rail_b = B.tube(p_bot - side, p_top - side, rail_d, f"{name}_rail_b", coll)
    objs += [o for o in (rail_a, rail_b) if o]

    # Distribute rungs leaving a clearance from each extremity (~0.15 m, capped at 10 % of L
    # so very short ladders still get rungs).
    total_length = up.length
    clearance = min(0.15, total_length * 0.10)
    usable = max(1e-3, total_length - 2.0 * clearance)
    for i in range(rung_count):
        t = (clearance + (i + 0.5) * usable / rung_count) / total_length
        center_low = p_bot + (p_top - p_bot) * t
        a = center_low + side
        b = center_low - side
        r = B.tube(a, b, rung_d, f"{name}_rung_{i:02d}", coll)
        if r:
            objs.append(r)
    return objs


def _compute_path_geometry(points, params):
    """Return (P, forwards, perps, seg_lens, front_corners, back_corners).

    P: world positions flattened to base_z (length n_verts).
    forwards/perps/seg_lens: per-segment unit vectors and lengths (length n_segs).
    front_corners: same as P (vertex positions on the front row).
    back_corners: per-vertex back-row positions, with bisector offset at interior corners
                  so the perpendicular distance to each adjacent segment equals depth.

    The "back" side is to the left of forward (90° CCW perp). Build your polyline
    so the scaffold extends to that side relative to the path direction.
    """
    if len(points) < 2:
        raise RuntimeError("Añade al menos 2 puntos a la trayectoria.")

    use_terrain = bool(getattr(params, 'use_terrain_z', False))
    base_z = params.base_z
    P = []
    for o in points:
        v = Vector(o)
        if not use_terrain:
            v.z = base_z
        # Otherwise keep each empty's actual Z (= terrain elevation at that point)
        P.append(v)

    closed = bool(getattr(params, 'closed_loop', False)) and len(P) >= 3
    n_pts = len(P)
    n_segs = n_pts if closed else n_pts - 1
    forwards = []
    perps = []
    seg_lens = []
    for i in range(n_segs):
        i_next = (i + 1) % n_pts
        d = P[i_next] - P[i]
        L = d.length
        if L < 1e-3:
            raise RuntimeError(f"Los puntos {i} y {i_next} coinciden — sepáralos.")
        f = d / L
        forwards.append(f)
        perps.append(Vector((-f.y, f.x, 0.0)).normalized())
        seg_lens.append(L)

    depth = max(0.3, params.scaffold_depth)
    front_corners = list(P)
    back_corners = []
    for i, p in enumerate(P):
        if closed:
            i_prev = (i - 1) % n_pts
            n1, n2 = perps[i_prev], perps[i]
            cos_a = max(-1.0, min(1.0, forwards[i_prev].dot(forwards[i])))
            cos_half = sqrt(max(0.0, (1.0 + cos_a) * 0.5))
            bis = n1 + n2
            if cos_half < 1e-3 or bis.length < 1e-6:
                back_corners.append(p + n1 * depth)
            else:
                back_corners.append(p + bis.normalized() * (depth / cos_half))
        else:
            if i == 0:
                back_corners.append(p + perps[0] * depth)
            elif i == n_segs:
                back_corners.append(p + perps[-1] * depth)
            else:
                n1, n2 = perps[i - 1], perps[i]
                cos_a = max(-1.0, min(1.0, forwards[i - 1].dot(forwards[i])))
                cos_half = sqrt(max(0.0, (1.0 + cos_a) * 0.5))
                bis = n1 + n2
                if cos_half < 1e-3 or bis.length < 1e-6:
                    back_corners.append(p + n1 * depth)
                else:
                    back_corners.append(p + bis.normalized() * (depth / cos_half))

    # For closed loops, append a wrap-around so front_corners[i+1] works for the last segment
    if closed:
        front_corners.append(front_corners[0])
        back_corners.append(back_corners[0])

    return P, forwards, perps, seg_lens, front_corners, back_corners


GIRDER_HEIGHT = 0.5   # canto de la viga puente de celosía (m)
GIRDER_MAX_SPAN = 6.0  # luz a partir de la cual se avisa (m)


def _bays_label(a, b):
    """«el vano 3» / «los vanos 3–5» (índices desde 0)."""
    return f"el vano {a + 1}" if a == b else f"los vanos {a + 1}–{b + 1}"


def _cutout_cells(params, nodes_front, n_bays, floor_count, nodes_back=None,
                  ref_z=0.0, floor_h=2.0):
    """Celdas (vano, planta) que quitan los recortes de `params.cutouts`.

    Cada recorte es un dict de una de estas dos formas:
      - {"s0", "s1", "f0", "f1"}: tramo a lo largo del recorrido (m desde el
        primer punto) y plantas (1 = la más baja), ambas incluidas. Se ajusta a
        vanos completos: entra un vano si el tramo cubre al menos la mitad de su
        largo, o si el tramo cae entero dentro de él.
      - {"box": {"center": (x, y, z), "axes": [a1, a2, a3]}}: caja orientada
        (a1..a3 = semiejes en coordenadas mundo, p. ej. una caja de Blender).
        Se quita cada celda cuyo centro cae dentro de la caja.
    Devuelve (set de (i, f), lista de avisos)."""
    cuts = list(getattr(params, "cutouts", None) or [])
    out, warnings = set(), []
    if not cuts:
        return out, warnings
    starts, ends = [], []
    cum = 0.0
    for i in range(n_bays):
        L = (nodes_front[i + 1] - nodes_front[i]).length
        starts.append(cum)
        cum += L
        ends.append(cum)
    for k, c in enumerate(cuts, 1):
        if isinstance(c, dict) and "box" in c:
            got = _box_cells(c["box"], nodes_front, nodes_back or nodes_front, n_bays,
                             floor_count, ref_z, floor_h)
            if got is None:
                warnings.append(f"Recorte {k}: caja no válida, se ignora.")
            elif not got:
                warnings.append(f"Recorte {k}: la caja no tapa el centro de ningún vano; "
                                f"agrándala o muévela sobre el andamio.")
            out.update(got or ())
            continue
        try:
            s0, s1 = float(c.get("s0", 0.0)), float(c.get("s1", 0.0))
            f0, f1 = int(c.get("f0", 1)), int(c.get("f1", floor_count))
        except (TypeError, ValueError, AttributeError):
            warnings.append(f"Recorte {k}: datos no válidos, se ignora.")
            continue
        lo, hi = min(s0, s1), max(s0, s1)
        f0, f1 = max(1, min(f0, f1)), min(floor_count, max(f0, f1))
        bays = []
        for i in range(n_bays):
            a, b = starts[i], ends[i]
            overlap = min(b, hi) - max(a, lo)
            if overlap >= 0.5 * (b - a) - 1e-6 or (a + 1e-6 < hi and lo < b - 1e-6 and a - 1e-6 <= lo and hi <= b + 1e-6):
                bays.append(i)
        if not bays or f0 > f1:
            warnings.append(f"Recorte {k}: no abarca ningún vano completo; amplía el tramo.")
            continue
        out.update((i, f) for i in bays for f in range(f0, f1 + 1))
    return out, warnings


def _box_cells(box, nodes_front, nodes_back, n_bays, floor_count, ref_z, floor_h):
    try:
        c = [float(v) for v in box["center"]]
        axes = [[float(v) for v in a] for a in box["axes"]]
        assert len(c) == 3 and len(axes) == 3 and all(len(a) == 3 for a in axes)
    except (KeyError, TypeError, ValueError, AssertionError):
        return None
    sq = [sum(v * v for v in a) for a in axes]
    if min(sq) < 1e-12:
        return None
    got = set()
    for i in range(n_bays):
        q = (nodes_front[i] + nodes_front[i + 1] + nodes_back[i] + nodes_back[i + 1]) * 0.25
        for f in range(1, floor_count + 1):
            d = (q.x - c[0], q.y - c[1], ref_z + (f - 0.5) * floor_h - c[2])
            if all(abs(d[0] * a[0] + d[1] * a[1] + d[2] * a[2]) <= s2 + 1e-9
                   for a, s2 in zip(axes, sq)):
                got.add((i, f))
    return got


def generate_scaffold(points, params, builder, cells_out=None):
    """Build the scaffold along the polyline `points` (list of XYZ) using
    `params` (ScaffoldParams or any object with the same attributes) and emit
    every piece through `builder`. Return a stats dict.

    `cells_out` (lista, opcional): se rellena con la cuadrícula completa de
    celdas vano × planta, haya o no recortes, como dicts
    {"bay", "floor", "segment", "quad": [(x, y) × 4], "z0", "z1"} (quad = delante
    i, delante i+1, detrás i+1, detrás i). Sirve para detectar choques."""
    B = builder
    P, forwards, perps, seg_lens, front_corners, back_corners = _compute_path_geometry(points, params)
    n_segs = len(seg_lens)  # accounts for the closing segment in loop mode

    floor_count = max(1, params.floor_count)
    floor_h = max(0.5, params.floor_height)
    depth = max(0.3, params.scaffold_depth)
    total_height = floor_count * floor_h
    total_length = sum(seg_lens)

    # Per-segment bay subdivisions: GENERIC / LAYHER use a catalog of standard lengths
    # plus a compensation piece at the end; UNIFORM divides evenly by section_length.
    catalog_key = params.bay_length_catalog
    if catalog_key == 'UNIFORM':
        seg_bay_lengths = []
        for i in range(n_segs):
            bc = max(1, int(ceil(seg_lens[i] / max(0.1, params.section_length))))
            bl = seg_lens[i] / bc
            seg_bay_lengths.append([bl] * bc)
    else:
        catalog = _BAY_LENGTH_CATALOGS.get(catalog_key, _BAY_LENGTH_CATALOGS['GENERIC'])
        seg_bay_lengths = [_bay_lengths_for_segment(seg_lens[i], catalog) for i in range(n_segs)]

    # Build the ordered list of node positions along the path. With non-uniform bay lengths
    # we interpolate by accumulated distance instead of by index ratio.
    nodes_front = [front_corners[0]]
    nodes_back = [back_corners[0]]
    bay_segment = []
    is_corner = [True]
    bay_is_compensation = []  # True if a bay is the leftover compensation piece

    for i in range(n_segs):
        bay_list = seg_bay_lengths[i]
        cumulative = 0.0
        seg_total = sum(bay_list) if bay_list else seg_lens[i]
        if seg_total <= 1e-6:
            seg_total = seg_lens[i]
        # Identify which bay is the compensation: leftover whose length isn't in the catalog
        comp_idx = None
        if catalog_key != 'UNIFORM':
            cat_set = {round(L, 4) for L in _BAY_LENGTH_CATALOGS[catalog_key]}
            for k, bl in enumerate(bay_list):
                if round(bl, 4) not in cat_set:
                    comp_idx = k
                    break
        for j, bl in enumerate(bay_list):
            cumulative += bl
            bay_is_compensation.append(j == comp_idx)
            if j < len(bay_list) - 1:
                t = cumulative / seg_total
                f_pos = front_corners[i] + (front_corners[i + 1] - front_corners[i]) * t
                b_pos = back_corners[i] + (back_corners[i + 1] - back_corners[i]) * t
                nodes_front.append(f_pos)
                nodes_back.append(b_pos)
                is_corner.append(False)
                bay_segment.append(i)
            else:
                nodes_front.append(front_corners[i + 1])
                nodes_back.append(back_corners[i + 1])
                is_corner.append(True)
                bay_segment.append(i)

    n_nodes = len(nodes_front)
    n_bays = n_nodes - 1
    closed = bool(getattr(params, 'closed_loop', False)) and len(P) >= 3
    # In closed mode, the last node is a duplicate of node 0 (added via the front_corners
    # wrap). For pole placement and node-indexed loops we use n_unique_nodes; for bay loops
    # we keep n_bays unchanged so `nodes_front[i+1]` naturally wraps at the duplicate.
    n_unique_nodes = n_nodes - 1 if closed else n_nodes

    # ── Terrain Z handling ──────────────────────────────────────────────
    # When `use_terrain_z` is on, each empty's Z is treated as the terrain elevation at
    # that point. The scaffold must remain LEVEL (all platforms at the same height), so:
    #   ref_z = max(p.z for p in P) + jack_height   (highest pole gets the minimum jack)
    #   per-pole jack length = ref_z - terrain_z[i]
    # All node Z values are then snapped to ref_z so the rest of the geometry (ledgers,
    # planks, ladders) generates LEVEL automatically.
    use_terrain = bool(getattr(params, 'use_terrain_z', False))
    if use_terrain:
        ground_max = max(p.z for p in P)
        ref_z = ground_max + max(0.0, params.jack_height)
        # Save original Z per node (the actual terrain elevation under each pole)
        ground_z_front = [n.z for n in nodes_front]
        ground_z_back = [n.z for n in nodes_back]
        # Snap all nodes to the level reference so the rest of the generation builds level
        nodes_front = [Vector((n.x, n.y, ref_z)) for n in nodes_front]
        nodes_back = [Vector((n.x, n.y, ref_z)) for n in nodes_back]
    else:
        ref_z = params.base_z
        ground_z_front = [ref_z] * n_nodes
        ground_z_back = [ref_z] * n_nodes

    # Reset and create collections
    B.begin(ROOT_COLLECTION, COLLECTIONS)
    (coll_poles, coll_ledgers, coll_decks, coll_braces, coll_ladders,
     coll_rails, coll_lids, coll_ties, coll_jacks, coll_rosettes) = COLLECTIONS

    stats = {
        "vertices": len(P),
        "segments": n_segs,
        "bays": n_bays,
        "total_length": total_length,
        "floor_count": floor_count,
        "floor_height": floor_h,
        "depth": depth,
        "total_height": total_height,
        "poles": 0,
        "ledgers": 0,
        "decks": 0,
        "braces": 0,
        "ladders": 0,
        "rails": 0,
        "corners": (sum(1 for c in is_corner[:n_unique_nodes] if c)
                    if closed else sum(1 for c in is_corner if c) - 2),
        "corner_ledgers": 0,   # transverse ledgers at corners (non-standard length)
        "corner_planks": 0,    # corner deck pieces (dedicated trapezoidal platform)
        "decks_unmatched": 0,  # planks whose bay length doesn't fit any catalog deck (±5 mm)
        "deck_total_weight_kg": 0.0,
    }
    deck_mat_pref_local = params.deck_material_pref

    # The pole reaches EXACTLY the top rail rosette (= +1.0 m above the top deck) when
    # guardrails are on; without guardrails, the pole stops at the top deck. No extra
    # round-up: the DP / uniform splitting in `_emit_pole_stack` absorbs leftovers into
    # the last segment so we never overshoot into a phantom piece above the structure.
    if params.guardrails:
        pole_top_offset = 1.0
    else:
        pole_top_offset = 0.0
    pole_height = total_height + pole_top_offset

    # Bays that get an internal ladder + trapdoors in their decks.
    # Two modes: auto (every N bays) or manual (per-ladder slider with snap to nearest bay).
    ladder_bays = set()
    if params.add_ladders and n_bays >= 1:
        ladder_positions = list(getattr(params, "ladder_positions", None) or [])
        if params.use_manual_ladders and len(ladder_positions) > 0:
            # Snap each slider position to the nearest bay center along the polyline
            bay_center_dists = []
            cum = 0.0
            for k in range(n_bays):
                bay_len_k = (nodes_front[k + 1] - nodes_front[k]).length
                bay_center_dists.append(cum + bay_len_k * 0.5)
                cum += bay_len_k
            total_path = cum if cum > 0 else 1.0
            for slot_pos in ladder_positions:
                target = max(0.0, min(1.0, slot_pos)) * total_path
                best_idx = min(range(n_bays), key=lambda k: abs(bay_center_dists[k] - target))
                ladder_bays.add(best_idx)
        else:
            every = max(1, params.ladder_every)
            ladder_bays.update(range(0, n_bays, every))

    # ── Recortes (huecos) ──────────────────────────────────────────────────
    # El andamio es una cuadrícula de celdas (vano i, planta f): la celda es el vano i
    # entre el nivel f-1 y el f, con su plataforma en el nivel f. Un recorte quita
    # celdas; todo lo demás se deduce de las que quedan para que sea montable:
    #   - postes sólo donde hay celdas al lado (del nivel más bajo al más alto);
    #   - travesaños sólo donde sostienen una plataforma o arrancan una planta;
    #   - barandilla + rodapié transversales en cada borde que queda abierto;
    #   - escaleras sólo si se puede subir desde la planta de abajo;
    #   - si se quita la parte baja y queda andamio encima: viga puente de celosía
    #     entre los postes que siguen apoyados en el suelo (si no hay apoyo a los dos
    #     lados, esa parte colgada también se quita, con aviso).
    cut, cut_warnings = _cutout_cells(params, nodes_front, n_bays, floor_count,
                                      nodes_back, ref_z, floor_h)
    if cut or cut_warnings:      # sin recortes, las estadísticas no cambian
        stats["warnings"] = list(cut_warnings)
        stats["girders"] = 0
        stats["cutout_cells"] = []

    def cell(i, f):
        return 1 <= f <= floor_count and 0 <= i < n_bays and (i, f) not in cut

    def adj_bays(n):
        if closed:
            return ((n - 1) % n_bays, n % n_bays)
        return tuple(b for b in (n - 1, n) if 0 <= b < n_bays)

    def _first_band(i):
        for ff in range(1, floor_count + 1):
            if cell(i, ff):
                return ff
        return None

    girder_runs = []      # (a, b, L): vanos a..b colgados de una viga con cordón superior en el nivel L
    run_level = {}        # vano -> L
    node_hang = {}        # nodo -> nivel de arranque del poste colgado
    grounded = set()      # esquinas dentro de un hueco inferior: su poste baja al suelo

    def _inner_corner(n):
        n = n % n_unique_nodes if closed else n
        return is_corner[n] and (closed or 0 < n < n_nodes - 1)

    if cut:
        # Las vigas puente son rectas: un hueco inferior que dobla una esquina se
        # parte en tramos rectos y el poste de la esquina baja al suelo como apoyo.
        i = 0
        while i < n_bays:
            fb = _first_band(i)
            if fb is None or fb == 1:
                i += 1
                continue
            a = i
            while i + 1 < n_bays and (_first_band(i + 1) or 1) > 1 and not _inner_corner(i + 1):
                i += 1
            b = i
            i += 1
            right_n = (b + 1) % n_unique_nodes if closed else b + 1
            left_ok = any(cell(bb, 1) for bb in adj_bays(a)) or _inner_corner(a)
            right_ok = any(cell(bb, 1) for bb in adj_bays(right_n)) or _inner_corner(right_n)
            for n in (a, right_n):
                if _inner_corner(n) and left_ok and right_ok:
                    grounded.add(n % n_unique_nodes if closed else n)
            if not (left_ok and right_ok):
                cut.update((k, ff) for k in range(a, b + 1) for ff in range(1, floor_count + 1))
                stats["warnings"].append(
                    f"Hueco inferior en {_bays_label(a, b)}: llega a un extremo y no hay postes a los "
                    f"dos lados para apoyar una viga puente; se quita también lo de encima.")
                continue
            L = min(_first_band(k) for k in range(a, b + 1)) - 1
            girder_runs.append((a, b, L))
            for k in range(a, b + 1):
                run_level[k] = L
            for n in range(a + 1, b + 1):
                node_hang[n % n_unique_nodes if closed else n] = L

    def need_ledger(i, f):
        """Travesaño longitudinal del vano i en el nivel f (también lo usan los transversales)."""
        return cell(i, f) or cell(i, f + 1) or run_level.get(i) == f

    def ladder_ok(i, f):
        """Tramo de escalera del vano i que sube a la planta f."""
        return cell(i, f) and (f == 1 or cell(i, f - 1))

    def pole_levels(n):
        """(nivel de arranque, nivel superior) del poste del nodo n, o None si no hay."""
        bands = [ff for bb in adj_bays(n) for ff in range(1, floor_count + 1) if cell(bb, ff)]
        if not bands:
            return None
        lo, hi = min(bands), max(bands)
        if lo == 1 or n in grounded:
            return 0, hi
        return node_hang.get(n, lo - 1), hi

    if cells_out is not None:
        for ci in range(n_bays):
            q = [nodes_front[ci], nodes_front[ci + 1], nodes_back[ci + 1], nodes_back[ci]]
            for cf in range(1, floor_count + 1):
                z0 = nodes_front[ci].z + (cf - 1) * floor_h
                cells_out.append({"bay": ci, "floor": cf, "segment": bay_segment[ci],
                                  "quad": [(v.x, v.y) for v in q], "z0": z0, "z1": z0 + floor_h})

    if cut:
        for (ci, cf) in sorted(cut):
            if not (0 <= ci < n_bays):
                continue
            q = [nodes_front[ci], nodes_front[ci + 1], nodes_back[ci + 1], nodes_back[ci]]
            z0 = nodes_front[ci].z + (cf - 1) * floor_h
            stats["cutout_cells"].append(([(v.x, v.y) for v in q], z0, z0 + floor_h))
        for i in sorted(ladder_bays):
            if any(cell(i, ff) for ff in range(1, floor_count + 1)) and \
                    not all(ladder_ok(i, ff) for ff in range(1, floor_count + 1) if cell(i, ff)):
                stats["warnings"].append(
                    f"La escalera del vano {i + 1} queda interrumpida por un recorte: "
                    f"revisa el acceso a las plantas de encima.")

    # Inclined ladders with a STANDARD length: the user-defined ladder_length determines the
    # tilt for the given floor_h. Each ladder spans one floor (rise = floor_h, hypotenuse =
    # ladder_length). Rungs are TRANSVERSE (across the bay, perpendicular to the path).
    # Trapdoors ZIG-ZAG per floor: a ladder leaning +forward tops at the +fwd half of the bay
    # (so its trapdoor lands there); the next ladder leans -forward, topping at the -fwd half.
    # The hinge of each lid sits on the side OPPOSITE the ladder lean (the "support / closing"
    # edge that the ladder rests against), so the lid opens away from the climber.
    LADDER_WIDTH = max(0.30, params.ladder_width)
    HOLE_ALONG = 0.55
    HOLE_PERP = 0.50
    LID_OPEN_DEG = max(0.0, params.lid_open_deg)
    LADDER_GRIP_EXT = 0.0  # rails terminate exactly at the deck edge so the lid can close
    L_LEN = max(floor_h + 0.05, params.ladder_length)
    tilt_dx = sqrt(max(0.0001, L_LEN * L_LEN - floor_h * floor_h))  # horizontal span per floor

    def _ladder_dirn(n_idx):
        """All ladders lean in the same +fwd direction; trapdoors stack vertically.
        (Kept as a function so a future zig-zag option can override per-floor easily.)"""
        return 1.0

    # 1) Vertical poles at every node, both rows. Optional jack base under each pole.
    # If pole_segment_length > 0, the pole is split into standard segments with a sleeve
    # (slightly larger cylinder) at each splice — matches real construction (Layher poles
    # come in 0.5 / 1.0 / 2.0 / 3.0 / 4.0 m lengths joined by a manguito).
    jack_h = max(0.0, params.jack_height)
    seg_L = max(0.0, params.pole_segment_length)
    SLEEVE_LEN = 0.18   # length of the sleeve on each splice
    SLEEVE_DIAM = TUBE_DIAM * 1.15

    pole_catalog_key = params.pole_length_catalog

    def _emit_pole_stack(bot, top, name_root, side_coll):
        """Generate one pole as a stack of standard-length segments + sleeves.

        Three modes:
        - UNIFORM (legacy): uses `pole_segment_length` as a single fixed size.
        - GENERIC / LAYHER: DP combines several standard sizes (0.5/1.0/1.5/2.0/3.0/4.0 m
          for Layher) so the stack uses real catalog pieces instead of one repeated size.

        Returns list of (z_lo, z_hi, segment_obj) per emitted segment.
        """
        out = []
        height = (top - bot).z
        if height < 0.05:
            return out
        # Determine the segment length sequence
        if pole_catalog_key == 'UNIFORM':
            if seg_L < 0.05:
                obj = B.tube(bot, top, TUBE_DIAM, name_root, side_coll)
                out.append((bot.z, top.z, obj))
                return out
            n_full = int(height // seg_L)
            leftover = height - n_full * seg_L
            if leftover < 0.10 and n_full > 0:
                seg_lengths_p = [seg_L] * (n_full - 1) + [seg_L + leftover]
            else:
                seg_lengths_p = [seg_L] * n_full + ([leftover] if leftover > 0.05 else [])
        else:
            catalog = _POLE_LENGTH_CATALOGS.get(pole_catalog_key, _POLE_LENGTH_CATALOGS['GENERIC'])
            seg_lengths_p = _bay_lengths_for_segment(height, catalog)
        # Emit segments + sleeves at splices
        z_cum = bot.z
        for s_idx, sl in enumerate(seg_lengths_p):
            seg_bot = Vector((bot.x, bot.y, z_cum))
            seg_top = Vector((bot.x, bot.y, z_cum + sl))
            seg_obj = B.tube(seg_bot, seg_top, TUBE_DIAM, f"{name_root}_s{s_idx}", side_coll)
            out.append((z_cum, z_cum + sl, seg_obj))
            z_cum += sl
            if s_idx < len(seg_lengths_p) - 1:
                splice_bot = Vector((bot.x, bot.y, z_cum - SLEEVE_LEN * 0.5))
                splice_top = Vector((bot.x, bot.y, z_cum + SLEEVE_LEN * 0.5))
                B.tube(splice_bot, splice_top, SLEEVE_DIAM, f"{name_root}_sleeve{s_idx}", side_coll)
        return out

    pole_F_segments = {}
    pole_B_segments = {}
    for i in range(n_unique_nodes):
        span = pole_levels(i)
        if span is None:
            continue
        p = nodes_front[i]
        bot = p.copy() if span[0] == 0 else p + Vector((0, 0, span[0] * floor_h))
        top = p + Vector((0, 0, pole_height)) if span[1] == floor_count else \
            p + Vector((0, 0, span[1] * floor_h + pole_top_offset))
        tag = "C" if is_corner[i] else "_"
        pole_F_segments[i] = _emit_pole_stack(bot, top, f"Pole_F{tag}_{i:03d}", coll_poles)
        if use_terrain:
            j_len = ref_z - ground_z_front[i]
        else:
            j_len = jack_h
        if j_len > 0.001 and span[0] == 0:
            _make_jack_base(B, bot, j_len, f"Jack_F{tag}_{i:03d}", coll_jacks)
        stats["poles"] += 1
    for i in range(n_unique_nodes):
        span = pole_levels(i)
        if span is None:
            continue
        p = nodes_back[i]
        bot = p.copy() if span[0] == 0 else p + Vector((0, 0, span[0] * floor_h))
        top = p + Vector((0, 0, pole_height)) if span[1] == floor_count else \
            p + Vector((0, 0, span[1] * floor_h + pole_top_offset))
        tag = "C" if is_corner[i] else "_"
        pole_B_segments[i] = _emit_pole_stack(bot, top, f"Pole_B{tag}_{i:03d}", coll_poles)
        if use_terrain:
            j_len = ref_z - ground_z_back[i]
        else:
            j_len = jack_h
        if j_len > 0.001 and span[0] == 0:
            _make_jack_base(B, bot, j_len, f"Jack_B{tag}_{i:03d}", coll_jacks)
        stats["poles"] += 1

    def _parent_to_segment(child_obj, segments_list, z_value):
        """Parent the child to the pole segment whose z-range contains z_value
        (the builder keeps the child's world position)."""
        if child_obj is None:
            return
        for z_lo, z_hi, seg_obj in segments_list:
            if seg_obj is None:
                continue
            if z_lo - 0.001 <= z_value <= z_hi + 0.001:
                B.parent(child_obj, seg_obj)
                return

    # 2) Per floor: longitudinal ledgers, transverse ledgers, decks, rails, toe boards
    for f in range(1, floor_count + 1):
        z = f * floor_h
        zv = Vector((0, 0, z))

        # Longitudinal ledgers along front and back, per bay
        for i in range(n_bays):
            if not need_ledger(i, f) or run_level.get(i) == f:
                continue      # sin uso, o lo sustituye el cordón superior de la viga puente
            a = nodes_front[i] + zv
            b = nodes_front[i + 1] + zv
            B.tube(a, b, TUBE_DIAM, f"Ledger_F_F{f}_{i:03d}", coll_ledgers)
            a2 = nodes_back[i] + zv
            b2 = nodes_back[i + 1] + zv
            B.tube(a2, b2, TUBE_DIAM, f"Ledger_B_F{f}_{i:03d}", coll_ledgers)
            stats["ledgers"] += 2

        # Transverse ledgers at every node (front to back). At interior corners, the back
        # node sits at the bisector offset, so the transverse length is depth/cos(α/2)
        # instead of `depth` — a non-standard piece tagged `Ledger_TC_` for the BOM.
        for i in range(n_unique_nodes):
            if cut and not any(need_ledger(bb, f) for bb in adj_bays(i)):
                continue
            a = nodes_front[i] + zv
            b = nodes_back[i] + zv
            # In closed mode, EVERY polyline vertex is an interior corner; in open mode,
            # only the ones strictly inside the polyline (not the two endpoints).
            if closed:
                is_interior_corner = is_corner[i]
            else:
                is_interior_corner = is_corner[i] and 0 < i < n_nodes - 1
            tag = "TC" if is_interior_corner else "T"
            B.tube(a, b, TUBE_DIAM, f"Ledger_{tag}_F{f}_{i:03d}", coll_ledgers)
            stats["ledgers"] += 1
            if is_interior_corner:
                stats["corner_ledgers"] = stats.get("corner_ledgers", 0) + 1

        # Decks per bay — solid, or pierced with a trapdoor when the bay carries an internal ladder
        if params.add_decks:
            for i in range(n_bays):
                if not cell(i, f):
                    continue
                seg = bay_segment[i]
                fwd = forwards[seg]
                prp = perps[seg]
                yaw = atan2(fwd.y, fwd.x)
                bay_len = (nodes_front[i + 1] - nodes_front[i]).length
                bay_center = (nodes_front[i] + nodes_front[i + 1]) * 0.5 + prp * (depth * 0.5)
                bay_center.z = ref_z + z + TUBE_DIAM * 0.5 + PLANK_THICKNESS * 0.5

                if i in ladder_bays and ladder_ok(i, f):
                    # Trapdoor for floor f is the top of ladder index (f-1).
                    # Zig-zag: dirn alternates per floor, putting the hole at +fwd or -fwd
                    # half of the bay. Hinge is on the OPPOSITE side from the ladder's lean
                    # (the "closing/support edge" the ladder top rests against), so the lid
                    # opens away from the climber.
                    dirn = _ladder_dirn(f - 1)
                    h_a = min(HOLE_ALONG, max(0.3, bay_len * 0.5 - 0.1))
                    h_p = min(HOLE_PERP, max(0.3, depth - 0.2))
                    # Ladder top rests at the FREE edge of the hole (= dirn*tilt_dx/2).
                    # Hinge is OPPOSITE the lean direction so the lid opens away from the
                    # climber. Hole spans from free edge (top_x) BACK toward the hinge by h_a.
                    free_edge_x = dirn * (tilt_dx * 0.5)
                    hinge_local_x = free_edge_x - dirn * h_a
                    hole_cx = (free_edge_x + hinge_local_x) * 0.5  # = dirn*(tilt_dx-h_a)/2
                    hole_cy = 0.0
                    xL, xR = -bay_len * 0.5, bay_len * 0.5
                    yL, yR = -depth * 0.5, depth * 0.5
                    hxL, hxR = hole_cx - h_a * 0.5, hole_cx + h_a * 0.5
                    hyL, hyR = hole_cy - h_p * 0.5, hole_cy + h_p * 0.5
                    # Standardised planks: split a plank into two forward-segments only if
                    # its perp range overlaps the hole's perp range; otherwise full plank.
                    n_planks = max(1, params.deck_planks_count)
                    plank_w = max(0.05, params.deck_plank_width)
                    half_total = n_planks * plank_w * 0.5
                    half_depth = depth * 0.5
                    for k in range(n_planks):
                        plank_perp = -half_total + (k + 0.5) * plank_w
                        py_min = plank_perp - plank_w * 0.5
                        py_max = plank_perp + plank_w * 0.5
                        if py_min < -half_depth - 1e-6 or py_max > half_depth + 1e-6:
                            continue
                        overlaps_hole = (py_min < hyR and py_max > hyL)
                        deck_z = ref_z + z + TUBE_DIAM * 0.5 + PLANK_THICKNESS * 0.5
                        if overlaps_hole:
                            for tag, x_min, x_max in (("a", xL, hxL), ("b", hxR, xR)):
                                seg_len = x_max - x_min
                                if seg_len <= 0.05:
                                    continue
                                seg_cx = (x_min + x_max) * 0.5
                                seg_c = bay_center + fwd * seg_cx + prp * plank_perp
                                seg_c.z = deck_z
                                B.box(
                                    seg_c,
                                    (seg_len - 0.005, plank_w - 0.005, PLANK_THICKNESS),
                                    f"Deck_F{f}_{i:03d}_p{k}{tag}",
                                    coll_decks,
                                    rotation_z=yaw,
                                )
                                stats["decks"] += 1
                        else:
                            plank_c = bay_center + prp * plank_perp
                            plank_c.z = deck_z
                            B.box(
                                plank_c,
                                (max(0.1, bay_len - 0.01), plank_w - 0.005, PLANK_THICKNESS),
                                f"Deck_F{f}_{i:03d}_p{k}",
                                coll_decks,
                                rotation_z=yaw,
                            )
                            stats["decks"] += 1
                    # Hinge sits OPPOSITE the lean: for dirn=+1 the hinge is on the -fwd
                    # side of the hole, for dirn=-1 on the +fwd side. The lid extends from
                    # the hinge in +dirn*fwd direction when closed and lifts up opening in
                    # -dirn*fwd direction (= opposite to ladder lean) — matching the safety
                    # rule the user described.
                    hinge_world = bay_center + fwd * hinge_local_x
                    hinge_world.z = ref_z + z + PLANK_THICKNESS
                    away = fwd.copy() * dirn
                    lid_obj = _make_trapdoor_lid(
                        B,
                        hinge_world=hinge_world,
                        hinge_dir_xy=prp,
                        away_dir_xy=away,
                        length=h_p,
                        width=h_a,
                        thickness=PLANK_THICKNESS,
                        open_angle_rad=radians(LID_OPEN_DEG),
                        name=f"Lid_F{f}_{i:03d}",
                        coll=coll_lids,
                    )
                    # Catalog binding for the lid: the trapdoor deck variant from the
                    # catalog matches a real Layher/PERI/ULMA Trapdoor_AluLVL piece.
                    if lid_obj is not None:
                        td_id, _, _, td_exact = _find_matching_deck(
                            bay_len, 0.61, 'ALU_LVL')
                        # Force-search a Trapdoor_* variant that matches bay_len
                        for did, sp in _RINGLOCK_DECK_CATALOG.items():
                            if "Trapdoor" in did and abs(sp["nominal_length"] - bay_len) < 0.05:
                                td_id, td_exact = did, True
                                break
                        if td_id is not None:
                            B.set_meta(lid_obj, "andamio_deck_id", td_id)
                            B.set_meta(lid_obj, "andamio_deck_role", "trapdoor_lid")
                    _make_hinge_marker(
                        B,
                        hinge_world=hinge_world,
                        hinge_axis_xy=prp,
                        lid_length=h_p,
                        name=f"Hinge_F{f}_{i:03d}",
                        coll=coll_lids,
                    )
                    _make_lid_handle(
                        B,
                        hinge_world=hinge_world,
                        hinge_dir_xy=prp,
                        away_dir_xy=away,
                        lid_length=h_p,
                        lid_width=h_a,
                        open_angle_rad=radians(LID_OPEN_DEG),
                        name=f"LidHandle_F{f}_{i:03d}",
                        coll=coll_lids,
                    )
                else:
                    # Solid decking — N standardised planks placed side-by-side in perp.
                    # Planks that don't fit within `depth` are skipped (so the user sees how
                    # many fit for the chosen scaffold_depth).
                    n_planks = max(1, params.deck_planks_count)
                    plank_w = max(0.05, params.deck_plank_width)
                    half_total = n_planks * plank_w * 0.5
                    half_depth = depth * 0.5
                    for k in range(n_planks):
                        plank_perp = -half_total + (k + 0.5) * plank_w
                        # Skip if plank exceeds the bay's perp range
                        if (plank_perp - plank_w * 0.5) < -half_depth - 1e-6 \
                           or (plank_perp + plank_w * 0.5) > half_depth + 1e-6:
                            continue
                        plank_center = bay_center + prp * plank_perp
                        plank_center.z = ref_z + z + TUBE_DIAM * 0.5 + PLANK_THICKNESS * 0.5
                        plank_obj = B.box(
                            plank_center,
                            (max(0.1, bay_len - 0.01), plank_w - 0.005, PLANK_THICKNESS),
                            f"Deck_F{f}_{i:03d}_p{k}",
                            coll_decks,
                            rotation_z=yaw,
                        )
                        # Catalog binding (Fase 2): each solid plank gets a Ringlock EU
                        # catalog deck_id that best matches its (length, width, material).
                        deck_id, len_err_mm, w_err_mm, exact = _find_matching_deck(
                            bay_len, plank_w, deck_mat_pref_local)
                        if plank_obj is not None and deck_id is not None:
                            B.set_meta(plank_obj, "andamio_deck_id", deck_id)
                            B.set_meta(plank_obj, "andamio_deck_len_err_mm", len_err_mm)
                            B.set_meta(plank_obj, "andamio_deck_w_err_mm", w_err_mm)
                            B.set_meta(plank_obj, "andamio_deck_exact_match", exact)
                            sp = _deck_spec(deck_id)
                            if sp is not None:
                                stats["deck_total_weight_kg"] += sp["self_weight_kg"]
                            if not exact:
                                stats["decks_unmatched"] += 1
                        stats["decks"] += 1

            # Corner planks — dedicated piece at each interior vertex, equivalent to the
            # manufacturer's "corner platform" (Layher Allround has these as catalog parts).
            # Single quadrilateral (A, B, C, D) sat on top of the transverse ledger.
            if params.add_corner_planks:
                # In closed loop, all vertices are interior corners; in open mode skip endpoints.
                k_range = range(0, n_unique_nodes) if closed else range(1, n_nodes - 1)
                for k in k_range:
                    if not is_corner[k]:
                        continue
                    seg_in = bay_segment[(k - 1) % n_bays] if closed else bay_segment[k - 1]
                    seg_out = bay_segment[k % n_bays] if closed else bay_segment[k]
                    if seg_in == seg_out:
                        continue
                    if cut and not all(cell(bb, f) for bb in adj_bays(k)):
                        continue
                    qA = nodes_front[k]
                    qB = qA + perps[seg_in] * depth
                    qC = nodes_back[k]
                    qD = qA + perps[seg_out] * depth
                    # Sit on top of the ledger (small offset above the deck z so the plank
                    # rests on the transverse ledger instead of intersecting it)
                    _make_quad_plank(
                        B,
                        [qA, qB, qC, qD],
                        f"Corner_Plank_F{f}_{k:03d}",
                        coll_decks,
                        PLANK_THICKNESS,
                        z_top=ref_z + z + PLANK_THICKNESS + 0.005,
                    )
                    stats["decks"] += 1
                    stats["corner_planks"] += 1

        # Guardrails (top + mid) and toe boards
        if params.guardrails:
            for rail_h, tag in ((0.5, "mid"), (1.0, "top")):
                rz = Vector((0, 0, rail_h))
                for i in range(n_bays):
                    if not cell(i, f):
                        continue
                    a = nodes_front[i] + zv + rz
                    b = nodes_front[i + 1] + zv + rz
                    B.tube(a, b, TUBE_DIAM * 0.85, f"Rail_F_{tag}_F{f}_{i:03d}", coll_rails)
                    a2 = nodes_back[i] + zv + rz
                    b2 = nodes_back[i + 1] + zv + rz
                    B.tube(a2, b2, TUBE_DIAM * 0.85, f"Rail_B_{tag}_F{f}_{i:03d}", coll_rails)
                    stats["rails"] += 2
            for i in range(n_bays):
                if not cell(i, f):
                    continue
                seg = bay_segment[i]
                fwd = forwards[seg]
                yaw = atan2(fwd.y, fwd.x)
                bay_len = (nodes_front[i + 1] - nodes_front[i]).length
                # Toeboards extend the FULL bay length so adjacent bays meet exactly at the
                # poles (no 5 cm gap at the corner). Standardised piece length stays = bay_len.
                cf = (nodes_front[i] + nodes_front[i + 1]) * 0.5 + zv + Vector((0, 0, TOEBOARD_HEIGHT * 0.5 + PLANK_THICKNESS))
                B.box(
                    cf,
                    (max(0.1, bay_len), 0.025, TOEBOARD_HEIGHT),
                    f"Toe_F_F{f}_{i:03d}",
                    coll_rails,
                    rotation_z=yaw,
                )
                # Back toeboard length matches the back row's actual segment length, which at
                # interior corners may be slightly different from bay_len (bisector offset).
                back_len = (nodes_back[i + 1] - nodes_back[i]).length
                cb = (nodes_back[i] + nodes_back[i + 1]) * 0.5 + zv + Vector((0, 0, TOEBOARD_HEIGHT * 0.5 + PLANK_THICKNESS))
                # Re-derive yaw for the back toeboard so it rotates along the back-row chord
                back_dir = (nodes_back[i + 1] - nodes_back[i])
                back_yaw = atan2(back_dir.y, back_dir.x) if back_dir.length > 1e-6 else yaw
                B.box(
                    cb,
                    (max(0.1, back_len), 0.025, TOEBOARD_HEIGHT),
                    f"Toe_B_F{f}_{i:03d}",
                    coll_rails,
                    rotation_z=back_yaw,
                )
                stats["rails"] += 2

            # End-cap rails AND toeboard at the open ends of the polyline. Closed loops
            # have no endpoints to close, so this is skipped there.
            # …y en cada borde que deja abierto un recorte (plataforma a un lado, hueco al otro).
            cap_nodes = [] if closed else [k for k in (0, n_nodes - 1)
                                           if cell(0 if k == 0 else n_bays - 1, f)]
            if cut:
                for k in range(n_unique_nodes):
                    ab = adj_bays(k)
                    if len(ab) == 2 and cell(ab[0], f) != cell(ab[1], f):
                        cap_nodes.append(k)
            if params.guardrails:
                for end_idx in cap_nodes:
                    # Top + mid transverse rails
                    for rail_h, tag in ((0.5, "mid"), (1.0, "top")):
                        rz = Vector((0, 0, rail_h))
                        a = nodes_front[end_idx] + zv + rz
                        b = nodes_back[end_idx] + zv + rz
                        B.tube(a, b, TUBE_DIAM * 0.85, f"Rail_E_{tag}_F{f}_{end_idx:03d}", coll_rails)
                        stats["rails"] += 1
                    # Transverse toeboard at the open end
                    fp = nodes_front[end_idx] + zv
                    bp = nodes_back[end_idx] + zv
                    end_dir = (bp - fp)
                    end_len = end_dir.length
                    if end_len > 0.05:
                        end_yaw = atan2(end_dir.y, end_dir.x)
                        center_t = (fp + bp) * 0.5 + Vector((0, 0, TOEBOARD_HEIGHT * 0.5 + PLANK_THICKNESS))
                        B.box(
                            center_t,
                            (max(0.1, end_len), 0.025, TOEBOARD_HEIGHT),
                            f"Toe_E_F{f}_{end_idx:03d}",
                            coll_rails,
                            rotation_z=end_yaw,
                        )
                        stats["rails"] += 1

            # Corner toeboard wedge: at each interior polyline vertex, add a small toeboard
            # piece centred at back_corner_k along the bisector to bridge the kink between
            # the two adjacent back-row toeboards.
            # End-cap pieces for top + mid rails at corners: short tubes that bridge the
            # angle change between adjacent segments' rails (otherwise the rails meet at
            # an unfinished L-joint at each corner pole).
            corner_range_rails = range(0, n_unique_nodes) if closed else range(1, n_nodes - 1)
            for k in corner_range_rails:
                if not is_corner[k]:
                    continue
                seg_in = bay_segment[(k - 1) % n_bays] if closed else bay_segment[k - 1]
                seg_out = bay_segment[k % n_bays] if closed else bay_segment[k]
                if seg_in == seg_out:
                    continue
                if cut and not all(cell(bb, f) for bb in adj_bays(k)):
                    continue
                bis = perps[seg_in] + perps[seg_out]
                if bis.length < 1e-6:
                    continue
                bis = bis.normalized()
                for rail_h, tag in ((0.5, "mid"), (1.0, "top")):
                    rz = Vector((0, 0, rail_h))
                    # Front rail caps: at the polyline vertex (front_corner = nodes_front[k])
                    cf_pos = nodes_front[k] + zv + rz
                    f_dir = (forwards[seg_in] + forwards[seg_out])
                    if f_dir.length > 1e-6:
                        f_dir = f_dir.normalized()
                        a = cf_pos - f_dir * 0.10
                        b = cf_pos + f_dir * 0.10
                        B.tube(a, b, TUBE_DIAM * 0.85, f"Rail_C_{tag}_F{f}_{k:03d}_F", coll_rails)
                        stats["rails"] += 1
                    # Back rail caps along the bisector at back_corner_k
                    cb_pos = nodes_back[k] + zv + rz
                    a2 = cb_pos - bis * 0.10
                    b2 = cb_pos + bis * 0.10
                    B.tube(a2, b2, TUBE_DIAM * 0.85, f"Rail_C_{tag}_F{f}_{k:03d}_B", coll_rails)
                    stats["rails"] += 1

            wedge_range = range(0, n_unique_nodes) if closed else range(1, n_nodes - 1)
            for k in wedge_range:
                if not is_corner[k]:
                    continue
                seg_in = bay_segment[(k - 1) % n_bays] if closed else bay_segment[k - 1]
                seg_out = bay_segment[k % n_bays] if closed else bay_segment[k]
                if seg_in == seg_out:
                    continue
                if cut and not all(cell(bb, f) for bb in adj_bays(k)):
                    continue
                bis = perps[seg_in] + perps[seg_out]
                if bis.length < 1e-6:
                    continue
                bis = bis.normalized()
                bc_pos = nodes_back[k] + zv + Vector((0, 0, TOEBOARD_HEIGHT * 0.5 + PLANK_THICKNESS))
                bis_yaw = atan2(bis.y, bis.x)
                B.box(
                    bc_pos,
                    (0.18, 0.025, TOEBOARD_HEIGHT),
                    f"Toe_C_F{f}_{k:03d}",
                    coll_rails,
                    rotation_z=bis_yaw,
                )
                stats["rails"] += 1

    # 3) Diagonal braces — alternating bays per floor (i+f even). Distribution between
    # front and back rows depends on `brace_pattern`. Skip ladder + compensation bays.
    HEAD_LEN = 0.06
    HEAD_DIAM = TUBE_DIAM * 1.20

    def _emit_brace(a, b, name_prefix):
        B.tube(a, b, TUBE_DIAM * 0.85, name_prefix, coll_braces)
        axis = b - a
        if axis.length > 1e-6:
            axis_n = axis.normalized()
            a_head = a + axis_n * (HEAD_LEN * 0.5)
            b_head = b - axis_n * (HEAD_LEN * 0.5)
            B.tube(a - axis_n * 0.005, a_head, HEAD_DIAM, f"{name_prefix}_capA", coll_braces)
            B.tube(b_head, b + axis_n * 0.005, HEAD_DIAM, f"{name_prefix}_capB", coll_braces)

    # Subdivisión de la cruce en sub-tramos zigzag entre rosetas intermedias.
    # subdivs=1 → cruce esquina a esquina (default). subdivs=2/4 → patrón N
    # alternando dirección up-right / up-left para formar red triangulada.
    _SUBDIVS_MAP = {'NONE': 1, 'HALF': 2, 'QUARTER': 4}
    subdivs = _SUBDIVS_MAP.get(getattr(params, 'brace_subdivision', 'NONE'), 1)

    def _emit_brace_set(node_a, node_b, base_z, name_prefix):
        """Genera 1 (subdivs=1) o N sub-cruces zigzag entre `node_a` (poste
        izquierdo) y `node_b` (poste derecho), de `base_z` a `base_z+floor_h`.

        Patrón N: el sub-tramo k va de (lado_alt, z_k) → (lado_alt+1, z_{k+1})
        con `lado_alt` alternando A↔B en cada paso. Forma una zigzag
        triangulada estructuralmente equivalente a la cruz completa.
        """
        if subdivs <= 1:
            a = node_a + Vector((0, 0, base_z))
            b = node_b + Vector((0, 0, base_z + floor_h))
            _emit_brace(a, b, name_prefix)
            return 1
        step = floor_h / subdivs
        n_emitted = 0
        for k in range(subdivs):
            z_low = base_z + k * step
            z_hi = base_z + (k + 1) * step
            # Alternar dirección: par → up-right, impar → up-left
            if k % 2 == 0:
                a = node_a + Vector((0, 0, z_low))
                b = node_b + Vector((0, 0, z_hi))
            else:
                a = node_b + Vector((0, 0, z_low))
                b = node_a + Vector((0, 0, z_hi))
            _emit_brace(a, b, f"{name_prefix}s{k}")
            n_emitted += 1
        return n_emitted

    braced_bays = set()
    if params.add_braces:
        pattern = params.brace_pattern
        for f in range(floor_count):
            base_z = f * floor_h
            for i in range(n_bays):
                if (i + f) % 2 != 0:
                    continue
                if not cell(i, f + 1):
                    continue
                if i in ladder_bays:
                    continue
                if i < len(bay_is_compensation) and bay_is_compensation[i]:
                    continue
                # Decide which face(s) get the diagonal based on the pattern
                if pattern == 'FRONT':
                    do_front, do_back = True, False
                elif pattern == 'BACK':
                    do_front, do_back = False, True
                elif pattern == 'BOTH':
                    do_front, do_back = True, True
                elif pattern == 'ALT':
                    parity4 = (i + f) % 4
                    do_front = (parity4 == 0)
                    do_back = (parity4 == 2)
                else:
                    do_front, do_back = True, False
                if do_front or do_back:
                    braced_bays.add(i)
                if do_front:
                    n = _emit_brace_set(
                        nodes_front[i], nodes_front[i + 1],
                        base_z, f"Brace_F{f}_{i:03d}_F",
                    )
                    stats["braces"] += n
                if do_back:
                    n = _emit_brace_set(
                        nodes_back[i], nodes_back[i + 1],
                        base_z, f"Brace_F{f}_{i:03d}_B",
                    )
                    stats["braces"] += n

    # 3b) Horizontal in-plane diagonals (rigidizadores). They lie flat at floor level
    # going from one corner of a bay to the diagonally-opposite corner, bracing the deck
    # plane against racking. Configurable cadence per-floor and per-bay.
    if params.add_horizontal_braces:
        h_every_f = max(1, params.h_brace_every_floors)
        h_every_b = max(1, params.h_brace_every_bays)
        for f in range(1, floor_count + 1):
            if (f - 1) % h_every_f != 0:
                continue
            zv_h = Vector((0, 0, f * floor_h))
            for i in range(n_bays):
                if i % h_every_b != 0:
                    continue
                if not cell(i, f):
                    continue
                if i in ladder_bays:
                    continue
                if i < len(bay_is_compensation) and bay_is_compensation[i]:
                    continue
                a = nodes_front[i] + zv_h
                b = nodes_back[i + 1] + zv_h
                B.tube(a, b, TUBE_DIAM * 0.85, f"HBrace_F{f}_{i:03d}", coll_braces)
                stats["braces"] += 1

    # 4) Inclined ladders — one per floor, tilted LADDER_TILT_DEG° in the +forward direction.
    # Rungs are TRANSVERSE (perpendicular to the path) because the rails are separated along
    # the perp direction. The ladder TOP reaches the -fwd edge of the trapdoor at each floor.
    if ladder_bays:
        rungs_per_floor = max(2, int(round(floor_h / 0.28)))
        for i in sorted(ladder_bays):
            seg = bay_segment[i]
            fwd = forwards[seg]
            prp = perps[seg]
            center_xy = (nodes_front[i] + nodes_front[i + 1]) * 0.5 + prp * (depth * 0.5)
            for f_idx in range(floor_count):
                if not ladder_ok(i, f_idx + 1):
                    continue
                d = _ladder_dirn(f_idx)
                bot_xy = center_xy - fwd * (d * tilt_dx * 0.5)
                top_xy = center_xy + fwd * (d * tilt_dx * 0.5)
                # First ladder rests on the actual terrain (not the level base of the
                # scaffold) so the worker steps off onto the ground, not a phantom Z.
                # Higher-floor ladders rest on the deck below at the level reference.
                if f_idx == 0 and use_terrain:
                    if closed:
                        i_n = (i + 1) % n_unique_nodes
                    else:
                        i_n = min(i + 1, len(ground_z_front) - 1)
                    z_bot = (ground_z_front[i] + ground_z_front[i_n]) * 0.5
                else:
                    z_bot = ref_z + f_idx * floor_h
                z_top = ref_z + (f_idx + 1) * floor_h
                base = Vector((bot_xy.x, bot_xy.y, z_bot))
                top = Vector((top_xy.x, top_xy.y, z_top))
                # Extend the rails LADDER_GRIP_EXT past the deck along the rise so the
                # rails reach above the trapdoor edge for the climber to grab.
                rise = (top - base)
                top = top + rise.normalized() * LADDER_GRIP_EXT
                _ladder(
                    B,
                    base, top,
                    width=LADDER_WIDTH,
                    rung_count=rungs_per_floor,
                    name=f"Ladder_{i:03d}_F{f_idx}",
                    coll=coll_ladders,
                    side_axis=prp,
                )
                # Foot plate under the ladder base on the floor below (visual support)
                foot_z = z_bot + 0.01
                foot_center = Vector((bot_xy.x, bot_xy.y, foot_z))
                B.box(
                    foot_center,
                    (0.20, 0.20, 0.02),
                    f"Ladder_{i:03d}_F{f_idx}_foot",
                    coll_ladders,
                )
                stats["ladders"] += 1

    # 4b) Rosettes welded every `rosette_pitch` (default 0.5 m) along the FULL pole height.
    # Layher Allround real poles carry one rosette every 0.5 m regardless of which
    # structural element attaches there. This guarantees that any horizontal (ledger,
    # rail, brace) at any 0.5 m increment finds an anchor — modular for any config.
    # Each rosette is parented to the pole segment containing its Z so the assembly
    # behaves as discrete pieces.
    if params.add_rosettes:
        ROSETTE_DIAM = 0.13
        ROSETTE_INNER = TUBE_DIAM   # hole matches pole diameter so it visually wraps
        ROSETTE_THK = 0.010
        ROSETTE_PITCH = max(0.05, params.rosette_pitch)
        # Build the list of Z heights at which to weld rosettes (from ref_z up to pole top).
        pole_top_z = ref_z + pole_height
        rosette_zs = []
        z_step = 0.0
        # Round pole_top to avoid float drift losing the last increment
        while ref_z + z_step <= pole_top_z + 1e-3:
            rosette_zs.append(ref_z + z_step)
            z_step += ROSETTE_PITCH
        def _rose_on_pole(n, z_at):
            span = pole_levels(n)
            if span is None:
                return False
            dz = z_at - ref_z
            return span[0] * floor_h - 1e-3 <= dz <= span[1] * floor_h + pole_top_offset + 1e-3

        for z_at in rosette_zs:
            z_off_cm = round((z_at - ref_z) * 100)
            for i in range(n_unique_nodes):
                if cut and not _rose_on_pole(i, z_at):
                    continue
                p = nodes_front[i]
                pos = Vector((p.x, p.y, z_at))
                rose = B.ring(pos, ROSETTE_DIAM, ROSETTE_INNER, ROSETTE_THK,
                                     f"Rose_F_Z{z_off_cm:04d}_{i:03d}", coll_rosettes)
                _parent_to_segment(rose, pole_F_segments.get(i, []), z_at)
            for i in range(n_unique_nodes):
                if cut and not _rose_on_pole(i, z_at):
                    continue
                p = nodes_back[i]
                pos = Vector((p.x, p.y, z_at))
                rose = B.ring(pos, ROSETTE_DIAM, ROSETTE_INNER, ROSETTE_THK,
                                     f"Rose_B_Z{z_off_cm:04d}_{i:03d}", coll_rosettes)
                _parent_to_segment(rose, pole_B_segments.get(i, []), z_at)

    # 5) Façade ties — small tubes from each front pole pointing inward (-perp) toward the
    # building, every N bays × every M floors. Required by EN 12810 to stabilise the scaffold.
    if params.add_ties:
        every_b = max(1, params.tie_every_bays)
        every_m = max(1, params.tie_every_floors)
        tie_len = max(0.05, params.tie_length)
        # Use polyline-vertex nodes preferentially (every corner gets a tie); also stride
        # through the rest of the front nodes by every_b.
        tie_node_indices = set(range(0, n_unique_nodes, every_b))
        tie_node_indices.update(k for k, c in enumerate(is_corner[:n_unique_nodes]) if c)
        for i in sorted(tie_node_indices):
            seg = bay_segment[min(i, n_bays - 1)]
            prp = perps[seg]
            for f in range(every_m, floor_count + 1, every_m):
                if cut:
                    span = pole_levels(i)
                    if span is None or not (span[0] <= f <= span[1]):
                        continue
                front_anchor = nodes_front[i].copy()
                front_anchor.z = ref_z + f * floor_h
                wall_point = front_anchor - prp * tie_len
                B.tube(front_anchor, wall_point, TUBE_DIAM * 0.7, f"Tie_F{f}_{i:03d}", coll_ties)

    # 5b) Vigas puente de celosía bajo los vanos colgados (huecos inferiores con andamio
    # encima). Cordón superior en el nivel L (sustituye al travesaño longitudinal),
    # cordón inferior GIRDER_HEIGHT más abajo, montantes en cada nodo y diagonales en
    # zigzag (~45°). Se apoya en los postes de los extremos, que llegan al suelo.
    for (a, b, L) in girder_runs:
        zt_off = L * floor_h
        zb_off = zt_off - GIRDER_HEIGHT
        for row, nodes in (("F", nodes_front), ("B", nodes_back)):
            def at(n, off, t=None, n2=None):
                p0 = nodes[n]
                if t is not None:
                    p0 = p0.lerp(nodes[n2], t)
                return Vector((p0.x, p0.y, p0.z + off))
            for k in range(a, b + 1):
                B.tube(at(k, zt_off), at(k + 1, zt_off), TUBE_DIAM, f"Girder_{row}_{k:03d}_top", coll_ledgers)
                B.tube(at(k, zb_off), at(k + 1, zb_off), TUBE_DIAM, f"Girder_{row}_{k:03d}_bot", coll_ledgers)
                bay_len_k = (nodes[k + 1] - nodes[k]).length
                n_pan = max(1, int(round(bay_len_k / GIRDER_HEIGHT)))
                for j in range(n_pan):
                    t0, t1 = j / n_pan, (j + 1) / n_pan
                    if j % 2 == 0:
                        pa, pb = at(k, zb_off, t0, k + 1), at(k, zt_off, t1, k + 1)
                    else:
                        pa, pb = at(k, zt_off, t0, k + 1), at(k, zb_off, t1, k + 1)
                    B.tube(pa, pb, TUBE_DIAM * 0.85, f"Girder_{row}_{k:03d}_d{j}", coll_ledgers)
            for k in range(a, b + 2):
                B.tube(at(k, zb_off), at(k, zt_off), TUBE_DIAM * 0.85, f"Girder_{row}_{k:03d}_v", coll_ledgers)
        span_m = sum((nodes_front[k + 1] - nodes_front[k]).length for k in range(a, b + 1))
        stats["girders"] += 1
        stats["warnings"].append(
            f"Viga puente en {_bays_label(a, b)}: luz {span_m:.2f} m, "
            f"gálibo libre bajo la viga {zb_off:.2f} m.")
        if span_m > GIRDER_MAX_SPAN + 1e-6:
            stats["warnings"].append(
                f"La viga puente de {_bays_label(a, b)} salva {span_m:.1f} m (más de "
                f"{GIRDER_MAX_SPAN:.0f} m): comprueba el cálculo o deja un poste intermedio "
                f"partiendo el hueco en dos.")

    # Cada tramo de andamio separado por los recortes necesita sus propias cruces.
    if cut and params.add_braces:
        groups, cur = [], []
        for i in range(n_bays):
            if _first_band(i) is not None:
                cur.append(i)
            elif cur:
                groups.append(cur)
                cur = []
        if cur:
            groups.append(cur)
        for g in groups:
            if not any(i in braced_bays for i in g):
                stats["warnings"].append(
                    f"{_bays_label(g[0], g[-1]).capitalize()} {'se queda' if g[0] == g[-1] else 'se quedan'} sin cruces de arriostramiento: "
                    f"añade cruces o une ese tramo al resto.")

    # 6) Apply per-category viewport colours so each component type is distinguishable
    B.finish()

    return stats
