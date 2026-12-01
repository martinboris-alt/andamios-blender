"""Prueba de humo de la app: abre la ventana, importa geometría y trayectoria,
genera, calcula, exporta y guarda capturas. Se cierra sola.

    .venv/Scripts/python tools/app_smoke.py <carpeta_salida> [modelo] [trayectoria.csv]
"""
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "_smoke")
    model = sys.argv[2] if len(sys.argv) > 2 else os.path.join(ROOT, "samples", "edificio_L.step")
    path_csv = sys.argv[3] if len(sys.argv) > 3 else os.path.join(ROOT, "samples", "trayectoria_L.csv")
    os.makedirs(out, exist_ok=True)

    from PySide6 import QtCore, QtWidgets
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication(sys.argv)
    from andamios_app import importers
    from andamios_app.main_window import MainWindow
    from calc.standalone import cad_sheets_html, run_analysis, write_bom_html
    from andamios_app.mesh_build import export_mesh

    w = MainWindow()
    w.resize(1600, 950)
    w.show()
    app.processEvents()
    log = []

    t = time.time()
    w._import_file(model, "auto")
    log.append(f"import {os.path.basename(model)}: {time.time()-t:.2f}s, "
               f"{sum(m.n_triangles for m in w.imported.values())} triángulos")
    pts, closed = importers.simplify_closed(importers.load_path(path_csv)[0])
    vals = w.params_panel.values()
    vals.update({"floor_count": 4})
    w.params_panel.set_values(vals)
    w.points_panel.set_points(pts)
    t = time.time()
    w.generate()
    log.append(f"generate: {time.time()-t:.3f}s, {len(w.parts)} piezas, {w.stats['bays']} vanos")
    app.processEvents()
    w.viewer.view("iso")
    app.processEvents()
    w.viewer.screenshot(os.path.join(out, "01_generado.png"))
    w.grab().save(os.path.join(out, "01_ventana.png"))

    t = time.time()
    res = run_analysis(w.parts, w.calc_panel.form.values())
    log.append(f"cálculo: {time.time()-t:.2f}s, {res['status']['title']}, "
               f"util máx {float(res['status']['worst']):.2f}, {len(res['failures'])} críticos")
    w._on_analysis_done(res)
    app.processEvents()
    w.viewer.screenshot(os.path.join(out, "02_utilizacion.png"))
    w.grab().save(os.path.join(out, "02_ventana.png"))

    write_bom_html(os.path.join(out, "bom.html"), w.parts)
    html, n = cad_sheets_html(w.parts, w.project.points, w.project.params, analysis=res)
    with open(os.path.join(out, "plano.html"), "w", encoding="utf-8") as f:
        f.write(html)
    export_mesh(w.parts, os.path.join(out, "andamio.glb"))
    log.append(f"exportados: bom.html, plano.html ({n} hojas), andamio.glb")

    w.project.save(os.path.join(out, "prueba.andamio"))
    w._dirty = False
    log.append(f"OpenGL: {w._gl_renderer()}")
    print("\n".join(log))
    QtCore.QTimer.singleShot(300, w.close)
    app.exec()


if __name__ == "__main__":
    main()
