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

    from .gpu import apply_linux_prime_offload
    apply_linux_prime_offload()

    from PySide6 import QtCore, QtGui, QtWidgets
    QtWidgets.QApplication.setHighDpiScaleFactorRoundingPolicy(
        QtCore.Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QtWidgets.QApplication(argv)
    app.setApplicationName("Andamios")
    app.setOrganizationName("MechanicalPro")
    app.setStyle("Fusion")
    icon = os.path.join(os.path.dirname(os.path.abspath(__file__)), "resources", "andamios.png")
    if os.path.exists(icon):
        app.setWindowIcon(QtGui.QIcon(icon))

    from .main_window import MainWindow
    w = MainWindow()
    w.show()
    for path in argv[1:]:
        if path.startswith("-"):
            continue
        if path.lower().endswith(".andamio"):
            w.open_project(path)
        elif path.lower().endswith((".csv", ".dxf")):
            pass
        else:
            w._import_file(path, "auto")
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
