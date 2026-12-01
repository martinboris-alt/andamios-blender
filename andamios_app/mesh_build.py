"""Piezas del núcleo → mallas (numpy / pyvista) para el visor y la exportación.

Las mallas se construyen vectorizadas por tipo de pieza y se agrupan por
categoría (Postes, Travesaños…), de modo que un andamio de miles de piezas son
sólo ~10 actores VTK: rápido de dibujar y de regenerar.
"""

from __future__ import annotations

from math import cos, pi, sin
from typing import Dict, Iterable, List, Tuple

import numpy as np

TUBE_SEGMENTS = 12
RING_SEGMENTS = 16


def _unit(v):
    n = np.linalg.norm(v, axis=-1, keepdims=True)
    n[n == 0] = 1.0
    return v / n


def tubes_mesh(p1: np.ndarray, p2: np.ndarray, diam: np.ndarray, seg: int = TUBE_SEGMENTS):
    """Cilindros con tapas entre p1[i] y p2[i]. Devuelve (verts, tris)."""
    n = len(p1)
    if n == 0:
        return np.zeros((0, 3)), np.zeros((0, 3), np.int64)
    d = _unit(p2 - p1)
    ref = np.where(np.abs(d[:, 1:2]) < 0.9, [[0.0, 1.0, 0.0]], [[1.0, 0.0, 0.0]])
    u = _unit(np.cross(ref, d))
    w = np.cross(d, u)
    ang = np.linspace(0.0, 2 * pi, seg, endpoint=False)
    ca, sa = np.cos(ang), np.sin(ang)
    r = (diam * 0.5)[:, None, None]
    ring = (u[:, None, :] * ca[None, :, None] + w[:, None, :] * sa[None, :, None]) * r  # n,seg,3
    bot = p1[:, None, :] + ring
    top = p2[:, None, :] + ring
    centers = np.stack([p1, p2], axis=1)  # n,2,3
    verts = np.concatenate([bot, top, centers], axis=1)  # n, 2seg+2, 3
    nv = 2 * seg + 2
    # triángulos de una pieza
    k = np.arange(seg)
    k1 = (k + 1) % seg
    side1 = np.stack([k, k1, seg + k1], axis=1)
    side2 = np.stack([k, seg + k1, seg + k], axis=1)
    cap_b = np.stack([np.full(seg, 2 * seg), k1, k], axis=1)
    cap_t = np.stack([np.full(seg, 2 * seg + 1), seg + k, seg + k1], axis=1)
    tri = np.concatenate([side1, side2, cap_b, cap_t])
    offs = (np.arange(n) * nv)[:, None, None]
    tris = (tri[None, :, :] + offs).reshape(-1, 3)
    return verts.reshape(-1, 3), tris


_BOX_TRIS = np.array([
    [0, 2, 1], [0, 3, 2],   # z-
    [4, 5, 6], [4, 6, 7],   # z+
    [0, 1, 5], [0, 5, 4],
    [1, 2, 6], [1, 6, 5],
    [2, 3, 7], [2, 7, 6],
    [3, 0, 4], [3, 4, 7],
])


def prisms_mesh(bottom: np.ndarray, top: np.ndarray):
    """Prismas de 4 lados: bottom/top (n,4,3). Devuelve (verts, tris)."""
    n = len(bottom)
    if n == 0:
        return np.zeros((0, 3)), np.zeros((0, 3), np.int64)
    verts = np.concatenate([bottom, top], axis=1)  # n,8,3
    offs = (np.arange(n) * 8)[:, None, None]
    tris = (_BOX_TRIS[None] + offs).reshape(-1, 3)
    return verts.reshape(-1, 3), tris


def boxes_mesh(center: np.ndarray, size: np.ndarray, yaw: np.ndarray):
    n = len(center)
    if n == 0:
        return np.zeros((0, 3)), np.zeros((0, 3), np.int64)
    sx, sy, sz = (size[:, 0] / 2, size[:, 1] / 2, size[:, 2] / 2)
    lx = np.stack([-sx, sx, sx, -sx], axis=1)
    ly = np.stack([-sy, -sy, sy, sy], axis=1)
    c, s = np.cos(yaw)[:, None], np.sin(yaw)[:, None]
    wx = lx * c - ly * s + center[:, 0:1]
    wy = lx * s + ly * c + center[:, 1:2]
    zb = (center[:, 2] - sz)[:, None].repeat(4, 1)
    zt = (center[:, 2] + sz)[:, None].repeat(4, 1)
    bottom = np.stack([wx, wy, zb], axis=2)
    top = np.stack([wx, wy, zt], axis=2)
    return prisms_mesh(bottom, top)


def rings_mesh(center, od, idia, thk, seg: int = RING_SEGMENTS):
    n = len(center)
    if n == 0:
        return np.zeros((0, 3)), np.zeros((0, 3), np.int64)
    ang = np.linspace(0, 2 * pi, seg, endpoint=False)
    ca, sa = np.cos(ang), np.sin(ang)
    Ro, Ri, t = (od / 2)[:, None], (idia / 2)[:, None], (thk / 2)[:, None]
    def ringpts(R, z):
        return np.stack([center[:, 0:1] + R * ca, center[:, 1:2] + R * sa,
                         center[:, 2:3] + z + 0 * ca], axis=2)
    ob, ot, ib, it = ringpts(Ro, -t), ringpts(Ro, t), ringpts(Ri, -t), ringpts(Ri, t)
    verts = np.concatenate([ob, ot, ib, it], axis=1)  # n, 4seg, 3
    k = np.arange(seg)
    k1 = (k + 1) % seg
    OB, OT, IB, IT = 0, seg, 2 * seg, 3 * seg
    quads = [
        (IT + k, OT + k, OT + k1, IT + k1),
        (IB + k1, OB + k1, OB + k, IB + k),
        (OB + k, OB + k1, OT + k1, OT + k),
        (IT + k, IT + k1, IB + k1, IB + k),
    ]
    tri = np.concatenate([np.concatenate([np.stack([a, b, c], 1), np.stack([a, c, d], 1)])
                          for a, b, c, d in quads])
    offs = (np.arange(n) * 4 * seg)[:, None, None]
    return verts.reshape(-1, 3), (tri[None] + offs).reshape(-1, 3)


def parts_to_arrays(parts: Iterable) -> Tuple[np.ndarray, np.ndarray, List[str], np.ndarray]:
    """Malla única de una lista de piezas.

    Devuelve (verts, tris, names, part_index_per_triangle)."""
    parts = list(parts)
    groups: Dict[str, list] = {"tube": [], "box": [], "ring": [], "prism": []}
    for i, p in enumerate(parts):
        groups[p.kind].append((i, p.geom))
    chunks = []

    if groups["tube"]:
        idx, gs = zip(*groups["tube"])
        v, t = tubes_mesh(np.array([g["p1"] for g in gs], float),
                          np.array([g["p2"] for g in gs], float),
                          np.array([g["diameter"] for g in gs], float))
        chunks.append((v, t, np.repeat(idx, len(t) // len(idx))))
    if groups["box"]:
        idx, gs = zip(*groups["box"])
        v, t = boxes_mesh(np.array([g["center"] for g in gs], float),
                          np.array([g["size"] for g in gs], float),
                          np.array([g.get("yaw", 0.0) for g in gs], float))
        chunks.append((v, t, np.repeat(idx, len(t) // len(idx))))
    if groups["ring"]:
        idx, gs = zip(*groups["ring"])
        v, t = rings_mesh(np.array([g["center"] for g in gs], float),
                          np.array([g["outer_diameter"] for g in gs], float),
                          np.array([g["inner_diameter"] for g in gs], float),
                          np.array([g["thickness"] for g in gs], float))
        chunks.append((v, t, np.repeat(idx, len(t) // len(idx))))
    if groups["prism"]:
        idx, gs = zip(*groups["prism"])
        v, t = prisms_mesh(np.array([g["bottom"] for g in gs], float),
                           np.array([g["top"] for g in gs], float))
        chunks.append((v, t, np.repeat(idx, len(t) // len(idx))))

    if not chunks:
        return np.zeros((0, 3)), np.zeros((0, 3), np.int64), [], np.zeros(0, np.int64)
    verts, tris, pidx, off = [], [], [], 0
    for v, t, pi_ in chunks:
        verts.append(v)
        tris.append(t + off)
        pidx.append(pi_)
        off += len(v)
    return (np.concatenate(verts), np.concatenate(tris),
            [p.name for p in parts], np.concatenate(pidx).astype(np.int64))


def to_polydata(verts: np.ndarray, tris: np.ndarray):
    import pyvista as pv
    faces = np.hstack([np.full((len(tris), 1), 3, np.int64), tris.astype(np.int64)]).ravel()
    return pv.PolyData(verts, faces)


def parts_by_collection_polydata(parts) -> Dict[str, "object"]:
    """{categoría: PolyData} con array de celda 'part' (índice de la pieza)
    para poder colorear por utilización o seleccionar piezas."""
    by: Dict[str, list] = {}
    for i, p in enumerate(parts):
        by.setdefault(p.collection, []).append((i, p))
    out = {}
    for coll, lst in by.items():
        idx = [i for i, _ in lst]
        v, t, _names, local = parts_to_arrays([p for _, p in lst])
        if len(t) == 0:
            continue
        pd = to_polydata(v, t)
        pd.cell_data["part"] = np.asarray(idx, np.int64)[local]
        out[coll] = pd
    return out


def export_mesh(parts, path: str) -> str:
    """Exporta el andamio como malla (OBJ, STL, PLY, glTF/GLB) con trimesh,
    un nodo por categoría y color de categoría."""
    import trimesh
    from andamios_core import CATEGORY_COLORS
    scene = trimesh.Scene()
    by: Dict[str, list] = {}
    for p in parts:
        by.setdefault(p.collection, []).append(p)
    for coll, lst in by.items():
        v, t, _n, _i = parts_to_arrays(lst)
        if len(t) == 0:
            continue
        rgba = [int(255 * c) for c in CATEGORY_COLORS.get(coll, (0.7, 0.7, 0.7, 1.0))]
        m = trimesh.Trimesh(vertices=v, faces=t, process=False)
        m.visual.face_colors = np.tile(rgba, (len(t), 1))
        scene.add_geometry(m, node_name=coll, geom_name=coll)
    ext = path.lower().rsplit(".", 1)[-1]
    if ext in ("stl", "ply"):
        trimesh.util.concatenate(list(scene.geometry.values())).export(path)
    else:
        scene.export(path)
    return path
