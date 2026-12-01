"""Adaptador: piezas del núcleo (`andamios_core.Part`) → "objetos" tipo Blender.

Los extractores de `calc/` (modelo FEM, BOM, plano CAD) se escribieron para
recorrer objetos de Blender: leen `name`, `type`, `bound_box` (caja local),
`matrix_world`, `scale` y propiedades personalizadas (`obj.get(...)`).
`PartObject` expone esa misma interfaz a partir de una `Part` neutra, de modo
que la app de escritorio reutiliza exactamente el mismo código y obtiene los
mismos resultados que el add-on.

La caja local y la matriz reproducen cómo el add-on construye cada objeto:
- tubo: cilindro en Z local de longitud L, girado hacia la dirección p1→p2;
- caja: cubo escalado con giro `yaw` alrededor de Z;
- anillo: disco en el plano XY local;
- prisma: vértices relativos a `origin` (matriz = traslación).
"""

from __future__ import annotations

from math import cos, sin, sqrt
from typing import Iterable, List


class Mat4:
    """Matriz 4×4 afín mínima (filas). `M @ p` devuelve un punto con .x/.y/.z."""

    __slots__ = ("m",)

    def __init__(self, rows):
        self.m = [list(map(float, r)) for r in rows]

    def __matmul__(self, p):
        from andamios_core.vec import Vector
        x, y, z = float(p[0]), float(p[1]), float(p[2])
        m = self.m
        return Vector((
            m[0][0] * x + m[0][1] * y + m[0][2] * z + m[0][3],
            m[1][0] * x + m[1][1] * y + m[1][2] * z + m[1][3],
            m[2][0] * x + m[2][1] * y + m[2][2] * z + m[2][3],
        ))

    def __iter__(self):
        return iter(self.m)

    @property
    def translation(self):
        from andamios_core.vec import Vector
        return Vector((self.m[0][3], self.m[1][3], self.m[2][3]))


def _frame_from_z(d):
    """Base ortonormal (X, Y, Z) con Z = d normalizado (columnas de rotación)."""
    L = sqrt(d[0] * d[0] + d[1] * d[1] + d[2] * d[2])
    z = (d[0] / L, d[1] / L, d[2] / L)
    ref = (0.0, 1.0, 0.0) if abs(z[1]) < 0.9 else (1.0, 0.0, 0.0)
    # x = ref × z
    x = (ref[1] * z[2] - ref[2] * z[1], ref[2] * z[0] - ref[0] * z[2], ref[0] * z[1] - ref[1] * z[0])
    lx = sqrt(x[0] ** 2 + x[1] ** 2 + x[2] ** 2)
    x = (x[0] / lx, x[1] / lx, x[2] / lx)
    y = (z[1] * x[2] - z[2] * x[1], z[2] * x[0] - z[0] * x[2], z[0] * x[1] - z[1] * x[0])
    return x, y, z


def _bbox_corners(lo, hi):
    """8 esquinas en el mismo orden que `bpy.types.Object.bound_box`."""
    (x0, y0, z0), (x1, y1, z1) = lo, hi
    return [
        (x0, y0, z0), (x0, y0, z1), (x0, y1, z1), (x0, y1, z0),
        (x1, y0, z0), (x1, y0, z1), (x1, y1, z1), (x1, y1, z0),
    ]


class PartObject:
    """Vista "tipo objeto de Blender" de una `Part`."""

    type = "MESH"

    def __init__(self, part):
        self.part = part
        self.name = part.name
        self.collection = part.collection
        from andamios_core.vec import Vector
        self.scale = Vector((1.0, 1.0, 1.0))
        self.bound_box, self.matrix_world = self._local_frame(part)

    # --- propiedades personalizadas (obj["clave"]) ----------------------
    def get(self, key, default=None):
        return self.part.meta.get(key, default)

    def __getitem__(self, key):
        return self.part.meta[key]

    def __contains__(self, key):
        return key in self.part.meta

    def items(self):
        return self.part.meta.items()

    # --- geometría -------------------------------------------------------
    @staticmethod
    def _local_frame(part):
        g = part.geom
        if part.kind == "tube":
            p1, p2 = g["p1"], g["p2"]
            d = (p2[0] - p1[0], p2[1] - p1[1], p2[2] - p1[2])
            L = sqrt(d[0] ** 2 + d[1] ** 2 + d[2] ** 2)
            r = g["diameter"] * 0.5
            x, y, z = _frame_from_z(d)
            c = ((p1[0] + p2[0]) * 0.5, (p1[1] + p2[1]) * 0.5, (p1[2] + p2[2]) * 0.5)
            M = Mat4([[x[0], y[0], z[0], c[0]],
                      [x[1], y[1], z[1], c[1]],
                      [x[2], y[2], z[2], c[2]],
                      [0, 0, 0, 1]])
            return _bbox_corners((-r, -r, -L * 0.5), (r, r, L * 0.5)), M
        if part.kind == "box":
            sx, sy, sz = g["size"]
            yaw = g.get("yaw", 0.0)
            c, s = cos(yaw), sin(yaw)
            cx, cy, cz = g["center"]
            M = Mat4([[c, -s, 0, cx], [s, c, 0, cy], [0, 0, 1, cz], [0, 0, 0, 1]])
            return _bbox_corners((-sx / 2, -sy / 2, -sz / 2), (sx / 2, sy / 2, sz / 2)), M
        if part.kind == "ring":
            R = g["outer_diameter"] * 0.5
            t = g["thickness"] * 0.5
            cx, cy, cz = g["center"]
            M = Mat4([[1, 0, 0, cx], [0, 1, 0, cy], [0, 0, 1, cz], [0, 0, 0, 1]])
            return _bbox_corners((-R, -R, -t), (R, R, t)), M
        # prism
        ox, oy, oz = g.get("origin", (0.0, 0.0, 0.0))
        pts = [(p[0] - ox, p[1] - oy, p[2] - oz) for p in list(g["bottom"]) + list(g["top"])]
        xs, ys, zs = zip(*pts)
        M = Mat4([[1, 0, 0, ox], [0, 1, 0, oy], [0, 0, 1, oz], [0, 0, 0, 1]])
        return _bbox_corners((min(xs), min(ys), min(zs)), (max(xs), max(ys), max(zs))), M


def as_objects(parts: Iterable) -> List[PartObject]:
    """Convierte una lista de `Part` (o de dicts `Part.to_dict()`) en
    `PartObject`."""
    from andamios_core.parts import Part
    out = []
    for p in parts:
        if isinstance(p, dict):
            p = Part.from_dict(p)
        out.append(p if isinstance(p, PartObject) else PartObject(p))
    return out


def vec(xyz=(0.0, 0.0, 0.0)):
    """`mathutils.Vector` si existe (Blender), si no el Vector del núcleo."""
    try:
        from mathutils import Vector
    except ImportError:
        from andamios_core.vec import Vector
    return Vector(tuple(xyz))
