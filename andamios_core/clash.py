"""Choques con el edificio: de celdas que chocan a cajas de recorte.

La detección en sí (qué celdas tocan la geometría) la hace quien tiene la
geometría (Blender con BVHTree); aquí sólo está la parte geométrica pura:

- `cell_box(cell, inset)`: caja orientada de una celda de `cells_out`.
- `clash_boxes(cells, clashing)`: agrupa las celdas que chocan en el menor
  número razonable de cajas de recorte (plantas seguidas de un vano, y vanos
  seguidos del mismo tramo recto con las mismas plantas).
"""

from typing import Dict, Iterable, List, Sequence, Set, Tuple

Cell = Dict
Key = Tuple[int, int]


def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1])


def _half(v, k=0.5):
    return (v[0] * k, v[1] * k)


def _norm(v):
    return (v[0] * v[0] + v[1] * v[1]) ** 0.5


def cell_box(cell: Cell, inset: float = 0.0) -> Dict:
    """Caja orientada {"center", "axes"} de la celda, encogida `inset` m por
    cada cara (para no contar como choque un simple roce)."""
    return _box_from(cell["quad"][0], cell["quad"][1], cell["quad"][3],
                     cell["z0"], cell["z1"], inset)


def _box_from(front_a, front_b, back_a, z0, z1, inset=0.0, extra_depth=0.0):
    """Caja rectangular sobre el borde delantero front_a→front_b, con fondo
    hasta la fila trasera (medido en perpendicular: en las esquinas las celdas
    son trapecios)."""
    along = _sub(front_b, front_a)
    la = _norm(along)
    ua = (along[0] / la, along[1] / la) if la > 1e-9 else (1.0, 0.0)
    across = _sub(back_a, front_a)
    uc = (-ua[1], ua[0])
    lc = across[0] * uc[0] + across[1] * uc[1]
    if lc < 0:
        uc, lc = (-uc[0], -uc[1]), -lc
    ha = max(1e-3, la * 0.5 - inset)
    hc = max(1e-3, lc * 0.5 - inset + extra_depth)
    hz = max(1e-3, (z1 - z0) * 0.5 - inset)
    cx = front_a[0] + along[0] * 0.5 + uc[0] * lc * 0.5
    cy = front_a[1] + along[1] * 0.5 + uc[1] * lc * 0.5
    return {"center": (cx, cy, (z0 + z1) * 0.5),
            "axes": [(ua[0] * ha, ua[1] * ha, 0.0), (uc[0] * hc, uc[1] * hc, 0.0), (0.0, 0.0, hz)]}


def box_corners(box: Dict) -> List[Tuple[float, float, float]]:
    """Las 8 esquinas de una caja orientada (orden: -x-y-z, +x-y-z, +x+y-z, -x+y-z, y arriba)."""
    c, (a, b, z) = box["center"], box["axes"]
    out = []
    for sz in (-1, 1):
        for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
            out.append(tuple(c[k] + sx * a[k] + sy * b[k] + sz * z[k] for k in range(3)))
    return out


def clash_boxes(cells: Sequence[Cell], clashing: Iterable[Key],
                extra_depth: float = 0.15) -> List[Dict]:
    """Cajas de recorte que tapan exactamente las celdas `clashing` ((vano, planta)).

    Cada caja es {"center", "axes", "bays": (a, b), "floors": (f0, f1)} con
    semiejes un poco más anchos hacia los lados (`extra_depth`) para que el
    centro de cada celda quede claramente dentro."""
    by_key = {(c["bay"], c["floor"]): c for c in cells}
    hit: Set[Key] = {k for k in clashing if k in by_key}
    if not hit:
        return []
    # 1) por vano: tramos de plantas seguidas
    runs = {}   # vano -> [(f0, f1), …]
    for bay in sorted({b for b, _ in hit}):
        floors = sorted(f for b, f in hit if b == bay)
        cur = [floors[0], floors[0]]
        for f in floors[1:]:
            if f == cur[1] + 1:
                cur[1] = f
            else:
                runs.setdefault(bay, []).append(tuple(cur))
                cur = [f, f]
        runs.setdefault(bay, []).append(tuple(cur))
    # 2) unir vanos seguidos del mismo tramo recto con las mismas plantas
    groups = []   # (bay_a, bay_b, f0, f1)
    for bay in sorted(runs):
        for fr in runs[bay]:
            seg = by_key[(bay, fr[0])]["segment"]
            for g in groups:
                if g[1] == bay - 1 and (g[2], g[3]) == fr and \
                        by_key[(g[1], fr[0])]["segment"] == seg:
                    g[1] = bay
                    break
            else:
                groups.append([bay, bay, fr[0], fr[1]])
    out = []
    for a, b, f0, f1 in groups:
        ca, cb = by_key[(a, f0)], by_key[(b, f0)]
        box = _box_from(ca["quad"][0], cb["quad"][1], ca["quad"][3],
                        ca["z0"], by_key[(a, f1)]["z1"], extra_depth=extra_depth)
        box.update({"bays": (a, b), "floors": (f0, f1)})
        out.append(box)
    return out
