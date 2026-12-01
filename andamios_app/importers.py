"""Importación de geometría del entorno y de trayectorias.

- STEP / IGES  → OpenCASCADE (paquete `cadquery-ocp`), teselado a triángulos.
- OBJ / STL / PLY / glTF / GLB / OFF → trimesh.
- DXF  → polilíneas (LWPOLYLINE / POLYLINE / LINE) como trayectoria.
- CSV / TXT → trayectoria "x;y;z" o "x,y,z" por línea.

Toda la geometría se devuelve en METROS. `units` indica las unidades del
archivo ("mm", "cm", "m" o "auto": STEP/IGES se leen en mm — OpenCASCADE
convierte a mm al leer — y para mallas se deduce por el tamaño).
"""

from __future__ import annotations

import csv
import os
from dataclasses import dataclass, field
from typing import Callable, List, Optional, Tuple

import numpy as np

MESH_EXTS = (".obj", ".stl", ".ply", ".glb", ".gltf", ".off")
CAD_EXTS = (".step", ".stp", ".iges", ".igs")
PATH_EXTS = (".dxf", ".csv", ".txt")

UNIT_SCALE = {"m": 1.0, "cm": 0.01, "mm": 0.001}


@dataclass
class ImportedBody:
    name: str
    verts: np.ndarray            # (n, 3) en metros
    tris: np.ndarray             # (m, 3)
    color: Optional[Tuple[float, float, float]] = None


@dataclass
class ImportedModel:
    path: str
    bodies: List[ImportedBody] = field(default_factory=list)
    units: str = "m"

    @property
    def n_triangles(self) -> int:
        return sum(len(b.tris) for b in self.bodies)

    def bounds(self):
        if not self.bodies:
            return None
        v = np.concatenate([b.verts for b in self.bodies])
        return v.min(axis=0), v.max(axis=0)


def geometry_file_filter() -> str:
    return ("Geometría 3D (*.step *.stp *.iges *.igs *.obj *.stl *.ply *.glb *.gltf *.off);;"
            "STEP / IGES (*.step *.stp *.iges *.igs);;"
            "Mallas (*.obj *.stl *.ply *.glb *.gltf *.off);;Todos (*.*)")


def path_file_filter() -> str:
    return "Trayectoria (*.dxf *.csv *.txt);;DXF (*.dxf);;CSV (*.csv *.txt)"


def _guess_mesh_units(verts: np.ndarray) -> str:
    if len(verts) == 0:
        return "m"
    size = float(np.max(verts.max(axis=0) - verts.min(axis=0)))
    return "mm" if size > 500.0 else "m"


# ---------------------------------------------------------------------------
# Geometría
# ---------------------------------------------------------------------------

def load_geometry(path: str, units: str = "auto",
                  progress: Optional[Callable[[str], None]] = None) -> ImportedModel:
    ext = os.path.splitext(path)[1].lower()
    if ext in CAD_EXTS:
        return _load_cad(path, units, progress)
    if ext in MESH_EXTS:
        return _load_mesh(path, units)
    raise ValueError(f"Formato no soportado: {ext}")


def _load_mesh(path: str, units: str) -> ImportedModel:
    import trimesh
    loaded = trimesh.load(path, process=False)
    bodies: List[ImportedBody] = []
    if isinstance(loaded, trimesh.Scene):
        for node in loaded.graph.nodes_geometry:
            T, gname = loaded.graph[node]
            geom = loaded.geometry[gname]
            if not hasattr(geom, "faces") or len(geom.faces) == 0:
                continue
            v = trimesh.transformations.transform_points(np.asarray(geom.vertices, float), T)
            bodies.append(ImportedBody(str(node), v, np.asarray(geom.faces, np.int64),
                                       _mesh_color(geom)))
    elif hasattr(loaded, "faces"):
        bodies.append(ImportedBody(os.path.basename(path), np.asarray(loaded.vertices, float),
                                   np.asarray(loaded.faces, np.int64), _mesh_color(loaded)))
    if not bodies:
        raise ValueError("El archivo no contiene triángulos.")
    if units == "auto":
        units = _guess_mesh_units(np.concatenate([b.verts for b in bodies]))
    s = UNIT_SCALE[units]
    for b in bodies:
        b.verts = b.verts * s
    # glTF es Y-arriba por norma: lo pasamos a Z-arriba (como el andamio)
    if os.path.splitext(path)[1].lower() in (".glb", ".gltf"):
        for b in bodies:
            x, y, z = b.verts[:, 0].copy(), b.verts[:, 1].copy(), b.verts[:, 2].copy()
            b.verts = np.stack([x, -z, y], axis=1)
    return ImportedModel(path, bodies, units)


def _mesh_color(geom):
    try:
        c = geom.visual.main_color
        return (c[0] / 255.0, c[1] / 255.0, c[2] / 255.0)
    except Exception:
        return None


def _tessellate(shape, deflection: float):
    """Triangula una forma OCC. Devuelve (verts, tris) o None."""
    from OCP.BRep import BRep_Tool
    from OCP.BRepMesh import BRepMesh_IncrementalMesh
    from OCP.TopAbs import TopAbs_FACE, TopAbs_REVERSED
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopLoc import TopLoc_Location
    from OCP.TopoDS import TopoDS

    BRepMesh_IncrementalMesh(shape, deflection, False, 0.5, True)
    verts, faces, off = [], [], 0
    exp = TopExp_Explorer(shape, TopAbs_FACE)
    to_face = getattr(TopoDS, "Face_s", None) or TopoDS.Face
    while exp.More():
        face = to_face(exp.Current())
        loc = TopLoc_Location()
        tri = BRep_Tool.Triangulation_s(face, loc)
        if tri is not None:
            trsf = loc.Transformation()
            n = tri.NbNodes()
            pts = np.empty((n, 3))
            for i in range(1, n + 1):
                p = tri.Node(i).Transformed(trsf)
                pts[i - 1] = (p.X(), p.Y(), p.Z())
            m = tri.NbTriangles()
            tris = np.empty((m, 3), np.int64)
            rev = face.Orientation() == TopAbs_REVERSED
            for i in range(1, m + 1):
                a, b, c = tri.Triangle(i).Get()
                tris[i - 1] = (a - 1, c - 1, b - 1) if rev else (a - 1, b - 1, c - 1)
            verts.append(pts)
            faces.append(tris + off)
            off += n
        exp.Next()
    if not verts:
        return None
    return np.vstack(verts), np.vstack(faces)


def _load_cad(path: str, units: str, progress=None) -> ImportedModel:
    from OCP.IFSelect import IFSelect_RetDone
    from OCP.TopAbs import TopAbs_SOLID, TopAbs_SHELL
    from OCP.TopExp import TopExp_Explorer

    ext = os.path.splitext(path)[1].lower()
    if ext in (".step", ".stp"):
        from OCP.STEPControl import STEPControl_Reader
        reader = STEPControl_Reader()
    else:
        from OCP.IGESControl import IGESControl_Reader
        reader = IGESControl_Reader()
    if progress:
        progress("Leyendo archivo CAD…")
    if reader.ReadFile(path) != IFSelect_RetDone:
        raise ValueError("OpenCASCADE no pudo leer el archivo.")
    reader.TransferRoots()
    shape = reader.OneShape()
    if shape is None or shape.IsNull():
        raise ValueError("El archivo no contiene geometría.")

    # OpenCASCADE devuelve la geometría en mm por defecto.
    file_units = "mm" if units == "auto" else units
    s = UNIT_SCALE[file_units]

    # Tolerancia de teselado según tamaño (en mm): 1/1000 de la diagonal, 0,5–50 mm
    from OCP.Bnd import Bnd_Box
    from OCP.BRepBndLib import BRepBndLib
    box = Bnd_Box()
    BRepBndLib.Add_s(shape, box)
    pmin, pmax = box.CornerMin(), box.CornerMax()
    diag = float(np.linalg.norm([pmax.X() - pmin.X(), pmax.Y() - pmin.Y(), pmax.Z() - pmin.Z()]))
    deflection = min(50.0, max(0.5, diag / 1000.0))   # en unidades de OCC (mm)

    bodies: List[ImportedBody] = []
    subs = []
    for kind in (TopAbs_SOLID, TopAbs_SHELL):
        exp = TopExp_Explorer(shape, kind)
        while exp.More():
            subs.append(exp.Current())
            exp.Next()
        if subs:
            break
    if not subs:
        subs = [shape]
    base = os.path.splitext(os.path.basename(path))[0]
    for i, sub in enumerate(subs):
        if progress and i % 20 == 0:
            progress(f"Teselando sólido {i + 1}/{len(subs)}…")
        res = _tessellate(sub, deflection)
        if res is None:
            continue
        v, t = res
        bodies.append(ImportedBody(f"{base}_{i:04d}", v * s, t))
    if not bodies:
        raise ValueError("No se pudo triangular ninguna cara.")
    return ImportedModel(path, bodies, file_units)


# ---------------------------------------------------------------------------
# Trayectorias
# ---------------------------------------------------------------------------

def load_path(path: str, units: str = "m") -> List[List[Tuple[float, float, float]]]:
    """Devuelve una lista de polilíneas (cada una, lista de puntos XYZ en m)."""
    ext = os.path.splitext(path)[1].lower()
    s = UNIT_SCALE.get(units, 1.0)
    if ext == ".dxf":
        polys = _load_dxf_polylines(path)
    else:
        polys = [_load_csv_points(path)]
    return [[(x * s, y * s, z * s) for (x, y, z) in poly] for poly in polys if len(poly) >= 2]


def _load_csv_points(path: str):
    pts = []
    with open(path, newline="", encoding="utf-8-sig") as f:
        sample = f.read(2048)
        f.seek(0)
        delim = ";" if sample.count(";") > sample.count(",") else ","
        if "\t" in sample and delim not in sample:
            delim = "\t"
        for row in csv.reader(f, delimiter=delim):
            vals = []
            for cell in row:
                cell = cell.strip()
                if not cell:
                    continue
                try:
                    vals.append(float(cell.replace(",", ".") if delim == ";" else cell))
                except ValueError:
                    vals = []
                    break
            if len(vals) >= 2:
                pts.append((vals[0], vals[1], vals[2] if len(vals) > 2 else 0.0))
    return pts


def _load_dxf_polylines(path: str):
    import ezdxf
    doc = ezdxf.readfile(path)
    msp = doc.modelspace()
    polys = []
    for e in msp.query("LWPOLYLINE"):
        z = float(e.dxf.elevation) if e.dxf.hasattr("elevation") else 0.0
        pts = [(float(p[0]), float(p[1]), z) for p in e.get_points("xy")]
        if e.closed and pts:
            pts.append(pts[0])
        polys.append(pts)
    for e in msp.query("POLYLINE"):
        pts = [(float(v.dxf.location.x), float(v.dxf.location.y), float(v.dxf.location.z))
               for v in e.vertices]
        if e.is_closed and pts:
            pts.append(pts[0])
        polys.append(pts)
    lines = [((float(e.dxf.start.x), float(e.dxf.start.y), float(e.dxf.start.z)),
              (float(e.dxf.end.x), float(e.dxf.end.y), float(e.dxf.end.z)))
             for e in msp.query("LINE")]
    polys.extend(_chain_lines(lines))
    return polys


def _chain_lines(lines, tol=1e-6):
    """Une segmentos LINE consecutivos (extremo con extremo) en polilíneas."""
    lines = list(lines)
    out = []
    while lines:
        a, b = lines.pop(0)
        chain = [a, b]
        grown = True
        while grown:
            grown = False
            for i, (p, q) in enumerate(lines):
                if np.allclose(p, chain[-1], atol=tol):
                    chain.append(q)
                elif np.allclose(q, chain[-1], atol=tol):
                    chain.append(p)
                elif np.allclose(q, chain[0], atol=tol):
                    chain.insert(0, p)
                elif np.allclose(p, chain[0], atol=tol):
                    chain.insert(0, q)
                else:
                    continue
                lines.pop(i)
                grown = True
                break
        out.append(chain)
    return out


def simplify_closed(points):
    """Si la polilínea termina donde empieza, quita el punto repetido y
    devuelve (puntos, cerrada=True)."""
    if len(points) >= 4 and np.allclose(points[0], points[-1], atol=1e-6):
        return list(points[:-1]), True
    return list(points), False
