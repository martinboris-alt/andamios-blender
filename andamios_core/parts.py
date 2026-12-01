"""Piezas del andamio y constructores ("builders").

El generador no crea objetos directamente: llama a un *builder* con cuatro
primitivas geométricas (tubo, caja, anillo y prisma de 4 lados). Cada interfaz
aporta el suyo:

- `PartsBuilder` (aquí): guarda una lista de `Part` neutras, en coordenadas
  mundo. Lo usan la aplicación de escritorio, el cálculo y los tests.
- `BlenderBuilder` (en `andamios_addon.py`): crea objetos de Blender con los
  mismos nombres y colecciones que siempre.

Así hay un único generador para todas las interfaces.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from math import atan2, cos, sin
from typing import Dict, List, Optional, Tuple

from .vec import Vector

ROOT_COLLECTION = "Scaffold"

# Sub-colecciones (categorías) en el orden en que las crea el generador.
COLLECTIONS = (
    "Postes", "Travesaños", "Plataformas", "Cruces", "Escaleras",
    "Barandillas", "Trampillas", "Anclajes", "Husillos", "Acoples",
)

# Colores por defecto de cada categoría (RGBA 0..1).
CATEGORY_COLORS = {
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

Vec3 = Tuple[float, float, float]


def _t(v) -> Vec3:
    return (float(v[0]), float(v[1]), float(v[2]))


@dataclass
class Part:
    """Una pieza del andamio en coordenadas mundo.

    kind:
      - "tube":  geom = {p1, p2, diameter}
      - "box":   geom = {center, size (sx, sy, sz), yaw}   (yaw alrededor de Z)
      - "ring":  geom = {center, outer_diameter, inner_diameter, thickness}
      - "prism": geom = {bottom: 4 puntos, top: 4 puntos, origin}
    """
    name: str
    collection: str
    kind: str
    geom: Dict
    meta: Dict = field(default_factory=dict)
    parent: Optional[str] = None

    # --- utilidades ----------------------------------------------------
    @property
    def is_tube(self) -> bool:
        return self.kind == "tube"

    def endpoints(self) -> Optional[Tuple[Vec3, Vec3]]:
        if self.kind != "tube":
            return None
        return self.geom["p1"], self.geom["p2"]

    def length(self) -> float:
        if self.kind == "tube":
            return (Vector(self.geom["p2"]) - Vector(self.geom["p1"])).length
        if self.kind == "box":
            return float(max(self.geom["size"]))
        return 0.0

    def center(self) -> Vec3:
        g = self.geom
        if self.kind == "tube":
            return _t((Vector(g["p1"]) + Vector(g["p2"])) * 0.5)
        if self.kind in ("box", "ring"):
            return g["center"]
        pts = list(g["bottom"]) + list(g["top"])
        n = float(len(pts))
        return (sum(p[0] for p in pts) / n, sum(p[1] for p in pts) / n,
                sum(p[2] for p in pts) / n)

    def main_axis_segment(self) -> Tuple[Vec3, Vec3]:
        """Segmento a lo largo del eje principal de la pieza (para planos y
        BOM): el eje del tubo, o el lado más largo de la caja/prisma."""
        g = self.geom
        if self.kind == "tube":
            return g["p1"], g["p2"]
        if self.kind == "box":
            sx, sy, sz = g["size"]
            c = Vector(g["center"])
            yaw = g.get("yaw", 0.0)
            ax = Vector((cos(yaw), sin(yaw), 0.0))
            ay = Vector((-sin(yaw), cos(yaw), 0.0))
            az = Vector((0.0, 0.0, 1.0))
            axis, half = max(((ax, sx), (ay, sy), (az, sz)), key=lambda t: t[1])
            return _t(c - axis * (half * 0.5)), _t(c + axis * (half * 0.5))
        if self.kind == "ring":
            c = g["center"]
            return c, c
        bot = [Vector(p) for p in g["bottom"]]
        best = (bot[0], bot[1])
        for i in range(4):
            a, b = bot[i], bot[(i + 1) % 4]
            if (b - a).length > (best[1] - best[0]).length:
                best = (a, b)
        return _t(best[0]), _t(best[1])

    def to_dict(self) -> dict:
        return {"name": self.name, "collection": self.collection, "kind": self.kind,
                "geom": self.geom, "meta": self.meta, "parent": self.parent}

    @classmethod
    def from_dict(cls, d: dict) -> "Part":
        def fix(v):
            if isinstance(v, list):
                if v and isinstance(v[0], list):
                    return [tuple(p) for p in v]
                return tuple(v)
            return v
        geom = {k: fix(v) for k, v in d["geom"].items()}
        return cls(d["name"], d["collection"], d["kind"], geom,
                   dict(d.get("meta", {})), d.get("parent"))


class Builder:
    """Interfaz que el generador usa para emitir piezas.

    Las primitivas devuelven un *handle* opaco (o None si la pieza es
    degenerada) que sirve para `set_meta` y `parent`.
    """

    def begin(self, root: str, collections) -> None:  # pragma: no cover - interfaz
        raise NotImplementedError

    def tube(self, p1, p2, diameter, name, coll):  # pragma: no cover
        raise NotImplementedError

    def box(self, center, size, name, coll, rotation_z=0.0):  # pragma: no cover
        raise NotImplementedError

    def ring(self, pos, outer_diameter, inner_diameter, thickness, name, coll):  # pragma: no cover
        raise NotImplementedError

    def prism(self, bottom, top, name, coll, origin=None):  # pragma: no cover
        """Prisma de 4 lados. `bottom`/`top` son 4 puntos relativos a
        `origin` (o absolutos si origin es None)."""
        raise NotImplementedError

    def set_meta(self, handle, key, value) -> None:
        pass

    def parent(self, child, parent_handle) -> None:
        pass

    def finish(self) -> None:
        pass


class PartsBuilder(Builder):
    """Builder neutro: acumula `Part` en `self.parts`."""

    def __init__(self):
        self.parts: List[Part] = []
        self.root = ROOT_COLLECTION
        self.collections: List[str] = []

    def begin(self, root, collections):
        self.parts = []
        self.root = root
        self.collections = list(collections)

    def _add(self, part: Part) -> Part:
        self.parts.append(part)
        return part

    def tube(self, p1, p2, diameter, name, coll):
        p1, p2 = Vector(p1), Vector(p2)
        if (p2 - p1).length < 1e-6:
            return None
        return self._add(Part(name, coll, "tube",
                              {"p1": _t(p1), "p2": _t(p2), "diameter": float(diameter)}))

    def box(self, center, size, name, coll, rotation_z=0.0):
        return self._add(Part(name, coll, "box",
                              {"center": _t(center), "size": _t(size), "yaw": float(rotation_z)}))

    def ring(self, pos, outer_diameter, inner_diameter, thickness, name, coll):
        return self._add(Part(name, coll, "ring",
                              {"center": _t(pos), "outer_diameter": float(outer_diameter),
                               "inner_diameter": float(inner_diameter),
                               "thickness": float(thickness)}))

    def prism(self, bottom, top, name, coll, origin=None):
        o = Vector(origin) if origin is not None else Vector((0.0, 0.0, 0.0))
        return self._add(Part(name, coll, "prism",
                              {"bottom": [_t(o + Vector(p)) for p in bottom],
                               "top": [_t(o + Vector(p)) for p in top],
                               "origin": _t(o)}))

    def set_meta(self, handle, key, value):
        if handle is not None:
            handle.meta[key] = value

    def parent(self, child, parent_handle):
        if child is not None and parent_handle is not None:
            child.parent = parent_handle.name

    # --- consultas -------------------------------------------------------
    def by_collection(self) -> Dict[str, List[Part]]:
        out: Dict[str, List[Part]] = {c: [] for c in self.collections}
        for p in self.parts:
            out.setdefault(p.collection, []).append(p)
        return out


def yaw_of(v) -> float:
    return atan2(v[1], v[0])
