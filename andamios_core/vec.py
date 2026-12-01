"""Vector 3D mínimo en Python puro.

Sustituye a `mathutils.Vector` de Blender en el núcleo geométrico. Implementa
sólo lo que usa el generador: aritmética, `length`, `normalized()`, `dot`,
`cross`, `lerp`, `copy()` y acceso/asignación por `.x/.y/.z` o índice.
"""

from __future__ import annotations

from math import sqrt


class Vector:
    __slots__ = ("x", "y", "z")

    def __init__(self, xyz=(0.0, 0.0, 0.0)):
        x, y, z = xyz
        self.x = float(x)
        self.y = float(y)
        self.z = float(z)

    # --- contenedor -----------------------------------------------------
    def __iter__(self):
        yield self.x
        yield self.y
        yield self.z

    def __len__(self):
        return 3

    def __getitem__(self, i):
        return (self.x, self.y, self.z)[i]

    def __setitem__(self, i, v):
        if i == 0 or i == -3:
            self.x = float(v)
        elif i == 1 or i == -2:
            self.y = float(v)
        elif i == 2 or i == -1:
            self.z = float(v)
        else:
            raise IndexError(i)

    def __repr__(self):
        return f"Vector(({self.x:.6g}, {self.y:.6g}, {self.z:.6g}))"

    def __eq__(self, other):
        try:
            ox, oy, oz = other
        except (TypeError, ValueError):
            return NotImplemented
        return self.x == ox and self.y == oy and self.z == oz

    __hash__ = None  # mutable

    def to_tuple(self, ndigits=None):
        if ndigits is None:
            return (self.x, self.y, self.z)
        return (round(self.x, ndigits), round(self.y, ndigits), round(self.z, ndigits))

    def copy(self):
        return Vector((self.x, self.y, self.z))

    # --- aritmética -----------------------------------------------------
    def __add__(self, o):
        ox, oy, oz = o
        return Vector((self.x + ox, self.y + oy, self.z + oz))

    __radd__ = __add__

    def __sub__(self, o):
        ox, oy, oz = o
        return Vector((self.x - ox, self.y - oy, self.z - oz))

    def __rsub__(self, o):
        ox, oy, oz = o
        return Vector((ox - self.x, oy - self.y, oz - self.z))

    def __mul__(self, k):
        k = float(k)
        return Vector((self.x * k, self.y * k, self.z * k))

    __rmul__ = __mul__

    def __truediv__(self, k):
        k = float(k)
        return Vector((self.x / k, self.y / k, self.z / k))

    def __neg__(self):
        return Vector((-self.x, -self.y, -self.z))

    # --- geometría ------------------------------------------------------
    @property
    def length(self):
        return sqrt(self.x * self.x + self.y * self.y + self.z * self.z)

    def normalized(self):
        L = self.length
        if L == 0.0:
            return Vector((0.0, 0.0, 0.0))
        return Vector((self.x / L, self.y / L, self.z / L))

    def dot(self, o):
        ox, oy, oz = o
        return self.x * ox + self.y * oy + self.z * oz

    def cross(self, o):
        ox, oy, oz = o
        return Vector((self.y * oz - self.z * oy,
                       self.z * ox - self.x * oz,
                       self.x * oy - self.y * ox))

    def lerp(self, o, t):
        ox, oy, oz = o
        return Vector((self.x + (ox - self.x) * t,
                       self.y + (oy - self.y) * t,
                       self.z + (oz - self.z) * t))
