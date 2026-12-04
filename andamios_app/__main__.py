"""Arranque: python -m andamios_app [proyecto.andamio | modelo.step | modelo.obj …]"""

import os
import sys


def main(argv=None):
    argv = list(sys.argv if argv is None else argv)
    os.environ.setdefault("QT_API", "pyside6")
    # Raíz del repositorio / del paquete congelado en sys.path para `calc`
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if here not in sys.path:
        sys.path.insert(0, here)

    if sys.platform == "win32":
        # Icono propio en la barra de tareas (si no, Windows agrupa con python.exe)
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("MechanicalPro.Andamios")
        except Exception:  # noqa: BLE001
            pass

    if "--selftest-headless" in argv:
        return _selftest_headless(argv[argv.index("--selftest-headless") + 1])

    from .gpu import apply_linux_prime_offload
    apply_linux_prime_offload()

    from PySide6 import QtCore, QtGui, QtWidgets
    QtWidgets.QApplication.setHighDpiScaleFactorRoundingPolicy(
        QtCore.Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QtWidgets.QApplication(argv)
    app.setApplicationName("Andamios")
    app.setOrganizationName("MechanicalPro")
    from . import style
    style.apply(app)
    icon = os.path.join(os.path.dirname(os.path.abspath(__file__)), "resources", "andamios.png")
    if os.path.exists(icon):
        app.setWindowIcon(QtGui.QIcon(icon))

    from .main_window import MainWindow
    w = MainWindow()
    w.show()
    if "--selftest" in argv:
        return _selftest(app, w, argv[argv.index("--selftest") + 1])
    for path in argv[1:]:
        if path.startswith("-"):
            continue
        if path.lower().endswith(".andamio"):
            w.open_project(path)
        elif path.lower().endswith((".csv", ".dxf")):
            pass
        else:
            w._import_file(path, "auto")
            w.goto_step(1)
    return app.exec()


def _selftest(app, w, out_dir):
    """Comprobación del ejecutable empaquetado: importa el edificio de
    ejemplo, genera, calcula, guarda captura + log en `out_dir` y sale."""
    import traceback
    os.makedirs(out_dir, exist_ok=True)
    log = os.path.join(out_dir, "selftest.log")
    try:
        base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        samples = os.path.join(base, "samples")
        from . import importers
        from calc.standalone import run_analysis
        w._import_file(os.path.join(samples, "edificio_L.step"), "auto", record=False)
        pts, _ = importers.simplify_closed(
            importers.load_path(os.path.join(samples, "trayectoria_L.csv"))[0])
        w.points_panel.set_points(pts)
        w._regen_timer.stop()
        w.generate()
        res = run_analysis(w.parts, w.calc_panel.form.values())
        w._on_analysis_done(res)
        app.processEvents()
        w.grab().save(os.path.join(out_dir, "selftest.png"))
        msg = (f"OK piezas={len(w.parts)} estado={res['status']['title']} "
               f"util={float(res['status']['worst']):.2f} gl={w._gl_renderer()}")
        code = 0
    except Exception:  # noqa: BLE001
        msg, code = "ERROR\n" + traceback.format_exc(), 1
    with open(log, "w", encoding="utf-8") as f:
        f.write(msg + "\n")
    w._dirty = False
    w.close()
    return code


def _selftest_headless(out_dir):
    """Como `--selftest` pero sin abrir ventana ni OpenGL (servidores de
    compilación sin tarjeta gráfica): comprueba que el ejecutable congelado
    lleva todo lo necesario para importar, generar, calcular y exportar."""
    import traceback
    os.makedirs(out_dir, exist_ok=True)
    try:
        base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        samples = os.path.join(base, "samples")
        import PySide6.QtWidgets  # noqa: F401  (empaquetado de Qt)
        import pyvistaqt  # noqa: F401
        import vtkmodules.vtkRenderingOpenGL2  # noqa: F401
        from andamios_core import ScaffoldParams, generate_parts
        from calc.standalone import cad_sheets_html, run_analysis, write_bom_html
        from . import importers
        from .mesh_build import export_mesh
        model = importers.load_geometry(os.path.join(samples, "edificio_L.step"), "auto")
        pts, closed = importers.simplify_closed(
            importers.load_path(os.path.join(samples, "trayectoria_L.csv"))[0])
        params = ScaffoldParams(closed_loop=bool(closed))
        parts, _ = generate_parts(pts, params)
        res = run_analysis(parts)
        write_bom_html(os.path.join(out_dir, "bom.html"), parts)
        html, n = cad_sheets_html(parts, pts, params, analysis=res)
        with open(os.path.join(out_dir, "plano.html"), "w", encoding="utf-8") as f:
            f.write(html)
        export_mesh(parts, os.path.join(out_dir, "andamio.glb"))
        msg = (f"OK (sin ventana) cuerpos={len(model.bodies)} piezas={len(parts)} "
               f"estado={res['status']['title']} util={float(res['status']['worst']):.2f} hojas={n}")
        code = 0
    except Exception:  # noqa: BLE001
        msg, code = "ERROR\n" + traceback.format_exc(), 1
    with open(os.path.join(out_dir, "selftest.log"), "w", encoding="utf-8") as f:
        f.write(msg + "\n")
    return code


if __name__ == "__main__":
    sys.exit(main())
