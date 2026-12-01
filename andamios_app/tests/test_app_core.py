"""Tests de la app que no abren ventanas: importadores, mallas y proyecto."""
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
np = pytest.importorskip("numpy")
pytest.importorskip("trimesh")

from andamios_core import ScaffoldParams, generate_parts  # noqa: E402

from andamios_app import importers  # noqa: E402
from andamios_app.mesh_build import export_mesh, parts_to_arrays  # noqa: E402
from andamios_app.project import ImportRef, Project  # noqa: E402

SAMPLES = os.path.join(ROOT, "samples")


def test_load_obj_in_metres():
    m = importers.load_geometry(os.path.join(SAMPLES, "nave.obj"))
    lo, hi = m.bounds()
    assert m.units == "m"
    assert np.allclose(hi - lo, (10, 6, 7))


def test_load_step_mm_to_m():
    pytest.importorskip("OCP")
    m = importers.load_geometry(os.path.join(SAMPLES, "edificio_L.step"))
    lo, hi = m.bounds()
    assert m.units == "mm"
    assert np.allclose(hi - lo, (12, 12, 9), atol=1e-6)
    assert m.n_triangles > 0


def test_load_csv_path():
    (poly,) = importers.load_path(os.path.join(SAMPLES, "trayectoria_L.csv"))
    assert poly == [(12.3, 8.0, 0.0), (12.3, -0.3, 0.0), (0.0, -0.3, 0.0)]


def test_dxf_path(tmp_path):
    ezdxf = pytest.importorskip("ezdxf")
    doc = ezdxf.new()
    doc.modelspace().add_lwpolyline([(0, 0), (5000, 0), (5000, 3000)])
    doc.modelspace().add_line((0, 10000), (2000, 10000))
    doc.modelspace().add_line((2000, 10000), (2000, 12000))
    p = tmp_path / "planta.dxf"
    doc.saveas(p)
    polys = importers.load_path(str(p), units="mm")
    assert polys[0] == [(0.0, 0.0, 0.0), (5.0, 0.0, 0.0), (5.0, 3.0, 0.0)]
    assert len(polys[1]) == 3                       # dos LINE encadenadas


def test_simplify_closed():
    pts, closed = importers.simplify_closed([(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 0, 0)])
    assert closed and len(pts) == 3


def test_mesh_arrays_and_export(tmp_path):
    parts, _ = generate_parts([(0, 0, 0), (5, 0, 0), (5, 3, 0)], ScaffoldParams())
    v, t, names, pidx = parts_to_arrays(parts)
    assert len(names) == len(parts)
    assert t.max() < len(v) and len(pidx) == len(t)
    assert set(np.unique(pidx)) == set(range(len(parts)))
    out = export_mesh(parts, str(tmp_path / "a.glb"))
    assert os.path.getsize(out) > 10000


def test_project_roundtrip(tmp_path):
    pr = Project(points=[(0, 0, 0), (4, 0, 0)], params=ScaffoldParams(floor_count=5),
                 calc_options={"wind_zone": "C"},
                 imports=[ImportRef(os.path.join(SAMPLES, "nave.obj"), "m")])
    path = str(tmp_path / "p.andamio")
    pr.save(path)
    q = Project.load(path)
    assert q.points == [(0.0, 0.0, 0.0), (4.0, 0.0, 0.0)]
    assert q.params.floor_count == 5 and q.calc_options["wind_zone"] == "C"
    assert os.path.normcase(q.imports[0].path) == os.path.normcase(os.path.join(SAMPLES, "nave.obj"))
