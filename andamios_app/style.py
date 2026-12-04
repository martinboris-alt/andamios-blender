"""Aspecto de la app: tema claro fijo (igual en Windows y Linux, con o sin
modo oscuro del sistema) y estilos de los botones principales."""

from PySide6 import QtCore, QtGui, QtWidgets

ACCENT = "#2563eb"
ACCENT_DARK = "#1d4ed8"
OK = "#2f855a"
WARN = "#b7791f"
FAIL = "#c53030"
MUTED = "#5b6573"

QSS = f"""
QMainWindow, QWidget#sidebar {{ background: #f5f7fa; }}
QToolBar {{ background: #ffffff; border: none; border-bottom: 1px solid #d9dee5; spacing: 2px; padding: 3px; }}
QToolBar QToolButton {{ padding: 4px 8px; border-radius: 4px; }}
QToolBar QToolButton:hover {{ background: #e8eef8; }}
QToolBar QToolButton#calcAction {{ background: {ACCENT}; color: white; font-weight: bold; }}
QToolBar QToolButton#calcAction:hover {{ background: {ACCENT_DARK}; }}

QToolBox::tab {{
    background: #e6ebf2; border: 1px solid #d3dae4; border-radius: 5px;
    padding: 4px 8px; min-height: 30px; font-weight: bold; color: #24303f;
}}
QToolBox::tab:selected {{ background: {ACCENT}; color: white; border-color: {ACCENT}; }}
QToolBox::tab:hover:!selected {{ background: #dbe4f1; }}

QPushButton {{ padding: 5px 10px; }}
QPushButton[primary="true"] {{
    background: {ACCENT}; color: white; font-weight: bold; border: none;
    border-radius: 5px; padding: 8px 14px;
}}
QPushButton[primary="true"]:hover {{ background: {ACCENT_DARK}; }}
QPushButton[primary="true"]:disabled {{ background: #9db6ee; }}
QPushButton[big="true"] {{
    text-align: left; padding: 0px; border: 1px solid #d3dae4; border-radius: 8px;
    background: #ffffff; font-size: 10.5pt;
}}
QPushButton[big="true"]:hover {{ border-color: {ACCENT}; background: #f0f5ff; }}

QLabel[hint="true"] {{ color: {MUTED}; }}
QFrame#card {{ background: #ffffff; border: 1px solid #d9dee5; border-radius: 8px; }}
QFrame#pickBanner {{ background: #fff4c2; border-bottom: 1px solid #e2c44a; }}
QFrame#staleBanner {{ background: #fff4c2; border: 1px solid #e2c44a; border-radius: 5px; }}
QToolButton#sectionHeader {{ border: none; font-weight: bold; color: #24303f; padding: 4px 0; }}
QLabel#bigTitle {{ font-weight: bold; font-size: 11pt; color: #1f2933; background: transparent; }}
QLabel#bigSub {{ color: #5b6573; background: transparent; }}
QWidget#welcome {{ background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #f4f6f8, stop:1 #dde4ec); }}
"""


def apply(app: QtWidgets.QApplication) -> None:
    app.setStyle("Fusion")
    try:  # Qt ≥ 6.8: ignorar el modo oscuro del sistema
        app.styleHints().setColorScheme(QtCore.Qt.ColorScheme.Light)
    except Exception:  # noqa: BLE001
        pass
    pal = QtGui.QPalette()
    c = QtGui.QColor
    pal.setColor(QtGui.QPalette.Window, c("#f5f7fa"))
    pal.setColor(QtGui.QPalette.WindowText, c("#1f2933"))
    pal.setColor(QtGui.QPalette.Base, c("#ffffff"))
    pal.setColor(QtGui.QPalette.AlternateBase, c("#f0f3f7"))
    pal.setColor(QtGui.QPalette.Text, c("#1f2933"))
    pal.setColor(QtGui.QPalette.Button, c("#ffffff"))
    pal.setColor(QtGui.QPalette.ButtonText, c("#1f2933"))
    pal.setColor(QtGui.QPalette.Highlight, c(ACCENT))
    pal.setColor(QtGui.QPalette.HighlightedText, c("#ffffff"))
    pal.setColor(QtGui.QPalette.ToolTipBase, c("#ffffff"))
    pal.setColor(QtGui.QPalette.ToolTipText, c("#1f2933"))
    pal.setColor(QtGui.QPalette.PlaceholderText, c("#8a94a3"))
    for role in (QtGui.QPalette.Text, QtGui.QPalette.ButtonText, QtGui.QPalette.WindowText):
        pal.setColor(QtGui.QPalette.Disabled, role, c("#a0a8b3"))
    app.setPalette(pal)
    app.setStyleSheet(QSS)


def primary(btn: QtWidgets.QPushButton) -> QtWidgets.QPushButton:
    btn.setProperty("primary", True)
    btn.setCursor(QtCore.Qt.PointingHandCursor)
    return btn


def hint(text: str) -> QtWidgets.QLabel:
    lab = QtWidgets.QLabel(text)
    lab.setWordWrap(True)
    lab.setProperty("hint", True)
    lab.setTextFormat(QtCore.Qt.RichText)
    return lab
