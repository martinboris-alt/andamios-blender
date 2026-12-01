# -*- mode: python ; coding: utf-8 -*-
# PyInstaller: aplicación de escritorio Andamios (modo carpeta).
#   pyinstaller packaging/andamios.spec --noconfirm
import os
from PyInstaller.utils.hooks import collect_data_files, collect_submodules

ROOT = os.path.abspath(os.path.join(SPECPATH, ".."))

hidden = (
    collect_submodules("calc", filter=lambda m: ".tests" not in m)
    + collect_submodules("andamios_core", filter=lambda m: ".tests" not in m)
    + collect_submodules("andamios_app", filter=lambda m: ".tests" not in m)
    + collect_submodules("Pynite")
    + collect_submodules("vtkmodules")
    + ["pyvistaqt", "scipy.sparse.linalg"]
)
datas = collect_data_files("pyvista") + collect_data_files("trimesh")
datas += [(os.path.join(ROOT, "samples"), "samples"),
          (os.path.join(ROOT, "andamios_app", "resources"), os.path.join("andamios_app", "resources"))]

a = Analysis(
    [os.path.join(ROOT, "packaging", "launcher.py")],
    pathex=[ROOT],
    datas=datas,
    hiddenimports=hidden,
    excludes=["bpy", "mathutils", "bmesh", "tkinter", "IPython", "pytest"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, [],
    exclude_binaries=True,
    name="Andamios",
    console=False,
    icon=os.path.join(ROOT, "andamios_app", "resources", "andamios.ico"),
)
coll = COLLECT(exe, a.binaries, a.datas, name="Andamios")
