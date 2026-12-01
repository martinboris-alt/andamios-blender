"""Genera los modelos de ejemplo de `samples/` (edificio sencillo en STEP y OBJ).

    python tools/make_samples.py
"""
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "samples")


def make_step(path):
    """Edificio en L de 12 × 8 m y 9 m de alto con un hueco de puerta (mm)."""
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut, BRepAlgoAPI_Fuse
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
    from OCP.gp import gp_Pnt
    from OCP.IFSelect import IFSelect_RetDone
    from OCP.STEPControl import STEPControl_AsIs, STEPControl_Writer

    a = BRepPrimAPI_MakeBox(gp_Pnt(0, 0, 0), gp_Pnt(12000, 8000, 9000)).Shape()
    b = BRepPrimAPI_MakeBox(gp_Pnt(8000, 8000, 0), gp_Pnt(12000, 12000, 6000)).Shape()
    door = BRepPrimAPI_MakeBox(gp_Pnt(5000, -10, 0), gp_Pnt(6200, 300, 2300)).Shape()
    body = BRepAlgoAPI_Cut(BRepAlgoAPI_Fuse(a, b).Shape(), door).Shape()
    w = STEPControl_Writer()
    w.Transfer(body, STEPControl_AsIs)
    assert w.Write(path) == IFSelect_RetDone
    return path


def make_obj(path):
    """Nave rectangular de 10 × 6 m y 7 m de alto (en metros)."""
    import trimesh
    m = trimesh.creation.box(extents=(10.0, 6.0, 7.0))
    m.apply_translation((5.0, 3.0, 3.5))
    m.export(path)
    return path


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    print(make_step(os.path.join(OUT, "edificio_L.step")))
    print(make_obj(os.path.join(OUT, "nave.obj")))
    with open(os.path.join(OUT, "trayectoria_L.csv"), "w", encoding="utf-8") as f:
        # Sentido horario visto desde arriba: el andamio se monta a la
        # IZQUIERDA del sentido de avance, es decir, por fuera del edificio.
        f.write("x;y;z\n12.3;8.0;0\n12.3;-0.3;0\n0;-0.3;0\n")
    print(os.path.join(OUT, "trayectoria_L.csv"))
