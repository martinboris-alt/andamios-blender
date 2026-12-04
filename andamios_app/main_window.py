"""Ventana principal de Andamios (PySide6).

Organización:
- Pantalla de inicio (ejemplo, importar edificio, abrir proyecto, empezar vacío).
- Espacio de trabajo: barra de herramientas arriba, panel de pasos a la
  izquierda (1 Entorno → 2 Recorrido → 3 Andamio → 4 Cálculo → 5 Entregables)
  y visor 3D a la derecha.
"""

from __future__ import annotations

import os
import sys
import traceback
from typing import Dict, List, Optional

from PySide6 import QtCore, QtGui, QtWidgets

from andamios_core import COLLECTIONS, ScaffoldParams, __version__, generate_parts

from . import importers, style
from .cutouts_panel import CutoutsPanel, cutout_from_clicks
from .param_spec import CALC_GROUPS, PATH_GROUPS, SCAFFOLD_GROUPS
from .project import ImportRef, Project
from .widgets import (CollapsibleSection, FormGroup, FormPanel, PickBanner, StatusCard,
                      WelcomePage, big_button, dot_icon)

APP_NAME = "Andamios"
MAX_RECENT = 6

STEP_ENV, STEP_PATH, STEP_SCAFFOLD, STEP_CALC, STEP_OUT = range(5)
STEP_TITLES = ["Entorno (edificio)", "Recorrido", "Andamio", "Cálculo", "Entregables"]


def samples_dir() -> str:
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    return os.path.join(base, "samples")


def _scroll(widget: QtWidgets.QWidget) -> QtWidgets.QScrollArea:
    sa = QtWidgets.QScrollArea()
    sa.setWidgetResizable(True)
    sa.setFrameShape(QtWidgets.QFrame.NoFrame)
    sa.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff)
    sa.setWidget(widget)
    return sa


# ---------------------------------------------------------------------------
# Paso 2: recorrido
# ---------------------------------------------------------------------------

class PointsPanel(QtWidgets.QWidget):
    changed = QtCore.Signal()
    pick_toggled = QtCore.Signal(bool)
    import_requested = QtCore.Signal()
    selection_changed = QtCore.Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(style.hint(
            "Marca los puntos de la fachada por donde va el andamio. "
            "El andamio se coloca a la <b>izquierda</b> del sentido de avance "
            "(la flecha rosa): recorre la fachada en sentido <b>horario</b> visto desde "
            "arriba para que quede por fuera. Si sale por dentro, pulsa <b>Invertir lado</b>."))

        row1 = QtWidgets.QHBoxLayout()
        self.btn_pick = style.primary(QtWidgets.QPushButton("✚  Marcar en el modelo"))
        self.btn_pick.setCheckable(True)
        self.btn_pick.setToolTip("Activa y haz clic en el visor: cada clic añade un punto.")
        self.btn_pick.toggled.connect(self._on_pick)
        row1.addWidget(self.btn_pick, 1)
        b = QtWidgets.QPushButton("Importar DXF / CSV…")
        b.setToolTip("Recorrido desde una polilínea de planta (DXF) o un CSV con x;y;z por línea.")
        b.clicked.connect(self.import_requested.emit)
        row1.addWidget(b)
        lay.addLayout(row1)

        self.table = QtWidgets.QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["X (m)", "Y (m)", "Z (m)"])
        self.table.horizontalHeader().setSectionResizeMode(QtWidgets.QHeaderView.Stretch)
        self.table.verticalHeader().setDefaultSectionSize(24)
        self.table.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QtWidgets.QAbstractItemView.SingleSelection)
        self.table.setMinimumHeight(150)
        self.table.itemChanged.connect(lambda _it: self.changed.emit())
        self.table.itemSelectionChanged.connect(
            lambda: self.selection_changed.emit(self.current_row()))
        lay.addWidget(self.table, 1)

        row2 = QtWidgets.QHBoxLayout()
        for text, tip, fn in (("＋ Añadir", "Añadir un punto al final", self._add),
                              ("－ Quitar", "Quitar el punto seleccionado (o el último)", self._remove),
                              ("↑", "Subir el punto seleccionado", lambda: self._move(-1)),
                              ("↓", "Bajar el punto seleccionado", lambda: self._move(1)),
                              ("⇄ Invertir lado", "Invierte el sentido: el andamio pasa al otro lado",
                               self._reverse)):
            bt = QtWidgets.QToolButton()
            bt.setText(text)
            bt.setToolTip(tip)
            bt.setToolButtonStyle(QtCore.Qt.ToolButtonTextOnly)
            bt.clicked.connect(fn)
            row2.addWidget(bt)
        row2.addStretch(1)
        lay.addLayout(row2)

    def _on_pick(self, on):
        self.btn_pick.setText("■  Terminar de marcar" if on else "✚  Marcar en el modelo")
        self.pick_toggled.emit(on)

    # --- datos -----------------------------------------------------------
    def points(self) -> List[tuple]:
        out = []
        for r in range(self.table.rowCount()):
            try:
                out.append(tuple(float(self.table.item(r, c).text().replace(",", "."))
                                 for c in range(3)))
            except (AttributeError, ValueError):
                continue
        return out

    def set_points(self, pts):
        self.table.blockSignals(True)
        self.table.setRowCount(0)
        for p in pts:
            self._append_row(p)
        self.table.blockSignals(False)
        self.changed.emit()

    def add_point(self, p):
        self.table.blockSignals(True)
        self._append_row(p)
        self.table.blockSignals(False)
        self.table.selectRow(self.table.rowCount() - 1)
        self.changed.emit()

    def remove_last(self):
        n = self.table.rowCount()
        if n:
            self.table.removeRow(n - 1)
            self.changed.emit()

    def current_row(self) -> int:
        rows = self.table.selectionModel().selectedRows()
        return rows[0].row() if rows else -1

    # --- interno ----------------------------------------------------------
    def _append_row(self, p):
        r = self.table.rowCount()
        self.table.insertRow(r)
        for c in range(3):
            it = QtWidgets.QTableWidgetItem(f"{float(p[c]):.3f}")
            it.setTextAlignment(QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter)
            self.table.setItem(r, c, it)
        self.table.setVerticalHeaderItem(r, QtWidgets.QTableWidgetItem(f"P{r}"))

    def _renumber(self):
        for r in range(self.table.rowCount()):
            self.table.setVerticalHeaderItem(r, QtWidgets.QTableWidgetItem(f"P{r}"))

    def _add(self):
        pts = self.points()
        if len(pts) >= 2:
            (x0, y0, z0), (x1, y1, z1) = pts[-2], pts[-1]
            new = (2 * x1 - x0, 2 * y1 - y0, z1)
        elif pts:
            new = (pts[-1][0] + 3.0, pts[-1][1], pts[-1][2])
        else:
            new = (0.0, 0.0, 0.0)
        self.add_point(new)

    def _remove(self):
        r = self.current_row()
        if r < 0:
            r = self.table.rowCount() - 1
        if r >= 0:
            self.table.removeRow(r)
            self._renumber()
            self.changed.emit()

    def _move(self, d):
        r = self.current_row()
        pts = self.points()
        j = r + d
        if r < 0 or not (0 <= j < len(pts)):
            return
        pts[r], pts[j] = pts[j], pts[r]
        self.set_points(pts)
        self.table.selectRow(j)

    def _reverse(self):
        self.set_points(list(reversed(self.points())))


# ---------------------------------------------------------------------------
# Paso 4: cálculo (en segundo plano)
# ---------------------------------------------------------------------------

class AnalysisWorker(QtCore.QObject):
    finished = QtCore.Signal(object)
    failed = QtCore.Signal(str)

    def __init__(self, parts, options):
        super().__init__()
        self.parts, self.options = parts, options

    @QtCore.Slot()
    def run(self):
        try:
            from calc.standalone import run_analysis
            self.finished.emit(run_analysis(self.parts, self.options))
        except Exception as e:  # noqa: BLE001
            self.failed.emit(f"{type(e).__name__}: {e}\n\n{traceback.format_exc()}")


_TYPE_LABELS = {"pole": "Poste", "ledger": "Travesaño", "brace": "Cruz", "tie": "Anclaje"}


class CalcPanel(QtWidgets.QWidget):
    run_requested = QtCore.Signal()
    failure_selected = QtCore.Signal(dict)

    def __init__(self, parent=None):
        super().__init__(parent)
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(style.hint(
            "Comprueba la resistencia de cada barra (EN 1993-1-1) y las condiciones de "
            "EN 12811-1 con el peso propio, la carga de uso y, si lo activas, el viento."))
        self.form = FormPanel(CALC_GROUPS, advanced_title="Opciones de cálculo")
        lay.addWidget(self.form)
        self.btn = style.primary(QtWidgets.QPushButton("▶  Calcular"))
        self.btn.setToolTip("Calcular (F5)")
        self.btn.clicked.connect(self.run_requested.emit)
        lay.addWidget(self.btn)

        self.stale = QtWidgets.QFrame()
        self.stale.setObjectName("staleBanner")
        sl = QtWidgets.QHBoxLayout(self.stale)
        sl.setContentsMargins(8, 4, 8, 4)
        sl.addWidget(QtWidgets.QLabel("El andamio ha cambiado: el resultado ya no está al día."))
        self.stale.hide()
        lay.addWidget(self.stale)

        self.card = StatusCard()
        lay.addWidget(self.card)
        self.list_title = QtWidgets.QLabel("<b>Barras más cargadas</b> (clic para verla en el visor)")
        lay.addWidget(self.list_title)
        self.failures = QtWidgets.QListWidget()
        self.failures.setMinimumHeight(160)
        self.failures.currentItemChanged.connect(self._on_current)
        lay.addWidget(self.failures)
        self.detail = style.hint("")
        lay.addWidget(self.detail)
        lay.addStretch(1)
        self.list_title.hide()
        self.failures.hide()
        # Compatibilidad con código antiguo
        self.status = self.card.body

    def set_running(self, on: bool):
        self.btn.setEnabled(not on)
        self.btn.setText("Calculando…" if on else "▶  Calcular")
        if on:
            self.card.set_state("none", "Calculando…", "Resolviendo el modelo de barras.")

    def mark_stale(self, stale: bool):
        self.stale.setVisible(stale)

    def show_result(self, res: dict):
        st = res["status"]
        d = res.get("deflections", {}) or {}
        n_bad = int(st["n_failed"])
        worst = float(st["worst"])
        body = (f"{st['subtitle']}<br>"
                f"Utilización máxima <b>{worst:.2f}</b> "
                f"(1,00 = al límite) · {'<b>' + str(n_bad) + '</b> barras no cumplen' if n_bad else 'todas las barras cumplen'}"
                f" de {int(st['n_total'])}.")
        if d.get("worst_member"):
            n_exc = int(d.get("n_excessive", 0))
            mm = float(d.get("worst_disp_m", 0.0)) * 1000
            if n_exc:
                body += (f"<br><span style='color:{style.WARN}'>Deformación: {n_exc} barra"
                         f"{'s' if n_exc != 1 else ''} por encima del límite (máx. {mm:.1f} mm).</span>")
            else:
                body += f"<br>Deformación máxima {mm:.1f} mm ({d.get('worst_label', '')})."
        self.card.set_state(st["level"], st["title"], body)
        self.mark_stale(False)
        self.failures.clear()
        for f in res["failures"]:
            u = float(f["utilization"])
            kind = _TYPE_LABELS.get(f.get("member_type", ""), "")
            name = f["member_id"][2:] if f["member_id"].startswith("M_") else f["member_id"]
            it = QtWidgets.QListWidgetItem(
                f"{u:.2f}   {kind + ' · ' if kind else ''}{name}   {f.get('severity_label', '')}")
            col = style.FAIL if u >= 1.0 else (style.WARN if u >= 0.85 else style.OK)
            it.setIcon(dot_icon(col))
            it.setData(QtCore.Qt.UserRole, f)
            self.failures.addItem(it)
        has = self.failures.count() > 0
        self.list_title.setVisible(has)
        self.failures.setVisible(has)
        self.detail.setText("" if has else "Ninguna barra supera el 85 % de su capacidad.")

    def _on_current(self, it, _prev=None):
        if it is None:
            return
        f = it.data(QtCore.Qt.UserRole) or {}
        txt = ""
        if f.get("why"):
            txt += f"<b>Por qué:</b> {f['why']}"
        if f.get("fix"):
            txt += f"<br><b>Qué hacer:</b> {f['fix']}"
        self.detail.setText(txt)
        self.failure_selected.emit(f)


# ---------------------------------------------------------------------------
# Ventana principal
# ---------------------------------------------------------------------------

class MainWindow(QtWidgets.QMainWindow):
    def __init__(self):
        super().__init__()
        self.project = Project()
        self.parts: list = []
        self.stats: dict = {}
        self.analysis: Optional[dict] = None
        self.imported: Dict[str, object] = {}
        self._thread: Optional[QtCore.QThread] = None
        self._dirty = False
        self.settings = QtCore.QSettings("MechanicalPro", "Andamios")

        from .viewer import ScaffoldViewer
        self.viewer = ScaffoldViewer(self)

        self._regen_timer = QtCore.QTimer(self, singleShot=True, interval=150)
        self._regen_timer.timeout.connect(self.generate)

        self._build_central()
        self._build_toolbar()
        self._build_menus()
        self._build_pick_shortcuts()
        self.status_chip = QtWidgets.QLabel()
        self.statusBar().addPermanentWidget(self.status_chip)
        self.resize(1500, 920)
        self._load_project_into_ui()
        self._regen_timer.stop()
        self._set_dirty(False)
        self._refresh_steps()
        self.show_welcome()

    # ================================================================== UI
    def _build_central(self):
        self.stack = QtWidgets.QStackedWidget()
        self.welcome = WelcomePage(__version__)
        self.welcome.example.connect(self.open_example)
        self.welcome.import_building.connect(self._welcome_import)
        self.welcome.open_project.connect(self._welcome_open)
        self.welcome.start_empty.connect(self._welcome_empty)
        self.welcome.open_recent.connect(self._open_recent)
        self.stack.addWidget(self.welcome)

        # --- panel de pasos
        self.toolbox = QtWidgets.QToolBox()
        self.toolbox.addItem(_scroll(self._page_env()), STEP_TITLES[0])
        self.toolbox.addItem(self._page_path(), STEP_TITLES[1])
        self.toolbox.addItem(_scroll(self._page_scaffold()), STEP_TITLES[2])
        self.toolbox.addItem(_scroll(self._page_calc()), STEP_TITLES[3])
        self.toolbox.addItem(_scroll(self._page_out()), STEP_TITLES[4])
        self.toolbox.currentChanged.connect(lambda _i: self._refresh_steps())

        nav = QtWidgets.QHBoxLayout()
        self.btn_prev = QtWidgets.QPushButton("◀  Anterior")
        self.btn_prev.clicked.connect(lambda: self.goto_step(self.toolbox.currentIndex() - 1))
        self.btn_next = style.primary(QtWidgets.QPushButton("Siguiente  ▶"))
        self.btn_next.clicked.connect(self._next_step)
        nav.addWidget(self.btn_prev)
        nav.addStretch(1)
        nav.addWidget(self.btn_next)

        sidebar = QtWidgets.QWidget()
        sidebar.setObjectName("sidebar")
        sl = QtWidgets.QVBoxLayout(sidebar)
        sl.setContentsMargins(8, 8, 8, 8)
        sl.addWidget(self.toolbox, 1)
        sl.addLayout(nav)
        sidebar.setMinimumWidth(380)

        # --- visor con aviso de modo picar
        self.pick_banner = PickBanner()
        self.pick_banner.finish.connect(self._stop_picking)
        self.pick_banner.undo.connect(self._pick_undo)
        vw = QtWidgets.QWidget()
        vl = QtWidgets.QVBoxLayout(vw)
        vl.setContentsMargins(0, 0, 0, 0)
        vl.setSpacing(0)
        vl.addWidget(self.pick_banner)
        vl.addWidget(self.viewer.widget, 1)

        split = QtWidgets.QSplitter(QtCore.Qt.Horizontal)
        split.addWidget(sidebar)
        split.addWidget(vw)
        split.setStretchFactor(1, 1)
        split.setSizes([430, 1070])
        self.stack.addWidget(split)
        self.setCentralWidget(self.stack)

        self.params_panel = FormGroup(self.path_form, self.scaffold_form)
        self.params_panel.changed.connect(self._on_params_changed)

    def _page_env(self):
        w = QtWidgets.QWidget()
        lay = QtWidgets.QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(style.hint(
            "Importa el edificio o el entorno para colocar el andamio sobre él. "
            "Es <b>opcional</b>: también puedes escribir el recorrido a mano en el paso 2."))
        b = style.primary(QtWidgets.QPushButton("⬆  Importar edificio…"))
        b.setToolTip("STEP, IGES, OBJ, STL, PLY o glTF (Ctrl+I)")
        b.clicked.connect(self.import_geometry)
        lay.addWidget(b)
        lay.addWidget(QtWidgets.QLabel("<b>Modelos cargados</b>"))
        self.import_list = QtWidgets.QListWidget()
        self.import_list.setMinimumHeight(90)
        self.import_list.itemChanged.connect(self._on_import_item_changed)
        lay.addWidget(self.import_list)
        row = QtWidgets.QHBoxLayout()
        bt_rm = QtWidgets.QPushButton("Quitar seleccionado")
        bt_rm.clicked.connect(self._remove_selected_import)
        row.addWidget(bt_rm)
        row.addStretch(1)
        lay.addLayout(row)
        op_row = QtWidgets.QHBoxLayout()
        op_row.addWidget(QtWidgets.QLabel("Transparencia del edificio"))
        self.opacity = QtWidgets.QSlider(QtCore.Qt.Horizontal)
        self.opacity.setRange(0, 90)
        self.opacity.setValue(0)
        self.opacity.valueChanged.connect(lambda v: self.viewer.set_import_opacity(1.0 - v / 100.0))
        op_row.addWidget(self.opacity, 1)
        lay.addLayout(op_row)
        lay.addStretch(1)
        return w

    def _page_path(self):
        w = QtWidgets.QWidget()
        lay = QtWidgets.QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        self.points_panel = PointsPanel()
        self.points_panel.changed.connect(self._on_points_changed)
        self.points_panel.pick_toggled.connect(self._on_pick_toggled)
        self.points_panel.import_requested.connect(self.import_path)
        self.points_panel.selection_changed.connect(lambda _r: self._draw_path())
        lay.addWidget(self.points_panel, 1)
        self.path_form = FormPanel(PATH_GROUPS)
        lay.addWidget(self.path_form)
        return w

    def _page_scaffold(self):
        w = QtWidgets.QWidget()
        lay = QtWidgets.QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        row = QtWidgets.QHBoxLayout()
        self.btn_gen = QtWidgets.QPushButton("⟳  Generar")
        self.btn_gen.clicked.connect(self.generate)
        self.chk_auto = QtWidgets.QCheckBox("Actualizar al cambiar")
        self.chk_auto.setChecked(True)
        self.chk_auto.setToolTip("Regenera el andamio en cuanto cambias un dato.")
        self.chk_auto.toggled.connect(lambda on: self.btn_gen.setVisible(not on))
        self.btn_gen.setVisible(False)
        row.addWidget(self.chk_auto)
        row.addStretch(1)
        row.addWidget(self.btn_gen)
        lay.addLayout(row)
        self.scaffold_form = FormPanel(SCAFFOLD_GROUPS, advanced_title="Más opciones")
        lay.addWidget(self.scaffold_form)
        self.cutouts_panel = CutoutsPanel()
        self.cutouts_panel.changed.connect(self._on_params_changed)
        self.cutouts_panel.pick_toggled.connect(self._on_cut_pick_toggled)
        self._cut_first = None
        self.cutouts_section = CollapsibleSection("Recortes (huecos)", self.cutouts_panel)
        lay.addWidget(self.cutouts_section)
        self.summary_card = QtWidgets.QFrame()
        self.summary_card.setObjectName("card")
        cl = QtWidgets.QVBoxLayout(self.summary_card)
        self.summary = QtWidgets.QLabel()
        self.summary.setWordWrap(True)
        self.summary.setTextFormat(QtCore.Qt.RichText)
        cl.addWidget(self.summary)
        lay.addWidget(self.summary_card)
        lay.addStretch(1)
        return w

    def _page_calc(self):
        self.calc_panel = CalcPanel()
        self.calc_panel.run_requested.connect(self.run_analysis)
        self.calc_panel.failure_selected.connect(self._on_failure_selected)
        self.calc_panel.form.changed.connect(self._on_calc_options_changed)
        return self.calc_panel

    def _page_out(self):
        w = QtWidgets.QWidget()
        lay = QtWidgets.QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(style.hint("Documentación del andamio. Los planos incluyen el resultado "
                                 "del cálculo si lo has hecho."))

        def big(text, sub, slot):
            b = big_button(text, sub)
            b.clicked.connect(slot)
            lay.addWidget(b)

        big("Lista de materiales (BOM)", "Piezas y pesos por tipo · HTML", self.export_bom)
        big("Plano de montaje A3", "Planta, alzados y cotas por tramo · HTML/SVG imprimible", self.export_cad)
        big("Modelo 3D del andamio", "glTF, OBJ o STL para otros programas", self.export_model)
        big("Captura del visor", "Imagen PNG de la vista actual", self.export_screenshot)
        big("Guardar proyecto", "Archivo .andamio para seguir más tarde", self.save_project)
        lay.addStretch(1)
        return w

    def _build_toolbar(self):
        tb = self.addToolBar("Principal")
        tb.setObjectName("toolbar_main")
        tb.setMovable(False)
        tb.setIconSize(QtCore.QSize(20, 20))
        tb.setToolButtonStyle(QtCore.Qt.ToolButtonTextBesideIcon)
        st = self.style()

        def add(text, icon, slot, tip=None):
            a = QtGui.QAction(st.standardIcon(icon) if icon is not None else QtGui.QIcon(), text, self)
            a.triggered.connect(slot)
            if tip:
                a.setToolTip(tip)
            tb.addAction(a)
            return a

        add("Inicio", QtWidgets.QStyle.SP_DirHomeIcon, self.show_welcome, "Pantalla de inicio")
        add("Abrir", QtWidgets.QStyle.SP_DialogOpenButton, self.open_project, "Abrir proyecto (Ctrl+O)")
        add("Guardar", QtWidgets.QStyle.SP_DialogSaveButton, self.save_project, "Guardar proyecto (Ctrl+S)")
        tb.addSeparator()
        add("Importar edificio", QtWidgets.QStyle.SP_ArrowUp, self.import_geometry,
            "STEP, IGES, OBJ, STL, glTF (Ctrl+I)")
        tb.addSeparator()

        def menu_button(text, icon, entries):
            btn = QtWidgets.QToolButton()
            btn.setText(text)
            if icon is not None:
                btn.setIcon(st.standardIcon(icon))
            btn.setToolButtonStyle(QtCore.Qt.ToolButtonTextBesideIcon)
            btn.setPopupMode(QtWidgets.QToolButton.InstantPopup)
            m = QtWidgets.QMenu(btn)
            for e in entries:
                if e is None:
                    m.addSeparator()
                else:
                    m.addAction(*e) if not isinstance(e, QtGui.QAction) else m.addAction(e)
            btn.setMenu(m)
            tb.addWidget(btn)
            return m

        menu_button("Vista", QtWidgets.QStyle.SP_DesktopIcon, [
            ("Isométrica  (Ctrl+1)", lambda: self.viewer.view("iso")),
            ("Planta  (Ctrl+2)", lambda: self.viewer.view("top")),
            ("Alzado  (Ctrl+3)", lambda: self.viewer.view("front")),
            ("Perfil  (Ctrl+4)", lambda: self.viewer.view("side")),
            None,
            ("Encuadrar todo  (F)", self.viewer.reset_camera),
        ])
        self.layers_menu = menu_button("Capas", QtWidgets.QStyle.SP_FileDialogListView, [])
        self.act_building = QtGui.QAction("Edificio", self, checkable=True, checked=True)
        self.act_building.toggled.connect(self._set_buildings_visible)
        self.layers_menu.addAction(self.act_building)
        self.layers_menu.addSeparator()
        self.cat_actions = {}
        for c in COLLECTIONS:
            a = QtGui.QAction(c, self, checkable=True, checked=True)
            a.toggled.connect(lambda on, c=c: self.viewer.set_category_visible(c, on))
            self.layers_menu.addAction(a)
            self.cat_actions[c] = a
        self.layers_menu.addSeparator()
        self.act_util = QtGui.QAction("Colores por utilización (tras calcular)", self,
                                      checkable=True, checked=True)
        self.act_util.toggled.connect(self._toggle_util_colors)
        self.layers_menu.addAction(self.act_util)
        tb.addSeparator()

        calc = QtGui.QAction("▶  Calcular", self)
        calc.setToolTip("Calcular el andamio (F5)")
        calc.triggered.connect(self._calc_from_toolbar)
        tb.addAction(calc)
        cw = tb.widgetForAction(calc)
        cw.setObjectName("calcAction")
        cw.style().unpolish(cw)
        cw.style().polish(cw)
        menu_button("Exportar", QtWidgets.QStyle.SP_DialogSaveButton, [
            ("Lista de materiales (BOM)…", self.export_bom),
            ("Plano de montaje A3…", self.export_cad),
            ("Modelo 3D (glTF, OBJ, STL)…", self.export_model),
            ("Captura del visor (PNG)…", self.export_screenshot),
        ])
        spacer = QtWidgets.QWidget()
        spacer.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Preferred)
        tb.addWidget(spacer)
        add("Ayuda", None, self._help, "Cómo se usa (F1)")
        self.toolbar = tb

    def _build_menus(self):
        mb = self.menuBar()

        def act(menu, text, slot, shortcut=None, tip=None):
            a = QtGui.QAction(text, self)
            if shortcut:
                a.setShortcut(QtGui.QKeySequence(shortcut))
            if tip:
                a.setStatusTip(tip)
            a.triggered.connect(slot)
            menu.addAction(a)
            return a

        m = mb.addMenu("&Archivo")
        act(m, "Nuevo proyecto", self.new_project, "Ctrl+N")
        act(m, "Abrir proyecto…", self.open_project, "Ctrl+O")
        self.recent_menu = m.addMenu("Recientes")
        act(m, "Guardar proyecto", self.save_project, "Ctrl+S")
        act(m, "Guardar proyecto como…", lambda: self.save_project(as_new=True), "Ctrl+Shift+S")
        m.addSeparator()
        act(m, "Abrir el ejemplo", self.open_example)
        act(m, "Importar edificio (STEP, IGES, OBJ, STL, glTF)…", self.import_geometry, "Ctrl+I")
        act(m, "Importar recorrido (DXF, CSV)…", self.import_path)
        m.addSeparator()
        exp = m.addMenu("Exportar")
        act(exp, "Lista de materiales (BOM)…", self.export_bom)
        act(exp, "Plano de montaje A3…", self.export_cad)
        act(exp, "Modelo 3D del andamio (glTF, OBJ, STL)…", self.export_model)
        act(exp, "Captura del visor (PNG)…", self.export_screenshot)
        m.addSeparator()
        act(m, "Salir", self.close, "Ctrl+Q")

        v = mb.addMenu("&Ver")
        act(v, "Isométrica", lambda: self.viewer.view("iso"), "Ctrl+1")
        act(v, "Planta", lambda: self.viewer.view("top"), "Ctrl+2")
        act(v, "Alzado", lambda: self.viewer.view("front"), "Ctrl+3")
        act(v, "Perfil", lambda: self.viewer.view("side"), "Ctrl+4")
        act(v, "Encuadrar todo", self.viewer.reset_camera, "F")
        v.addSeparator()
        for i, t in enumerate(STEP_TITLES):
            act(v, f"Paso {i + 1}: {t}", lambda _=False, i=i: self.goto_step(i), f"Alt+{i + 1}")

        c = mb.addMenu("&Cálculo")
        act(c, "Calcular", self._calc_from_toolbar, "F5")

        o = mb.addMenu("&Opciones")
        if os.name == "nt":
            act(o, "Usar la GPU de alto rendimiento (NVIDIA)…", self._prefer_gpu)

        h = mb.addMenu("Ay&uda")
        act(h, "Cómo se usa", self._help, "F1")
        act(h, "Acerca de Andamios", self._about)
        self._update_recent_menu()

    def _build_pick_shortcuts(self):
        self._pick_shortcuts = []
        for key, fn in (("Escape", self._stop_picking), ("Return", self._stop_picking),
                        ("Enter", self._stop_picking), ("Backspace", self._pick_undo)):
            sc = QtGui.QShortcut(QtGui.QKeySequence(key), self)
            sc.setContext(QtCore.Qt.WindowShortcut)
            sc.activated.connect(fn)
            sc.setEnabled(False)
            self._pick_shortcuts.append(sc)

    # ============================================================ navegación
    def show_welcome(self):
        if self.points_panel.btn_pick.isChecked():
            self.points_panel.btn_pick.setChecked(False)
        self.welcome.set_recent(self._recent())
        self.stack.setCurrentIndex(0)
        self.toolbar.setVisible(False)

    def show_workspace(self):
        self.stack.setCurrentIndex(1)
        self.toolbar.setVisible(True)

    def goto_step(self, i: int):
        if 0 <= i < self.toolbox.count():
            self.show_workspace()
            self.toolbox.setCurrentIndex(i)

    def _next_step(self):
        i = self.toolbox.currentIndex()
        if i == STEP_PATH and len(self.points_panel.points()) < 2:
            self.statusBar().showMessage("Marca al menos 2 puntos del recorrido para continuar.", 6000)
            return
        if i == STEP_CALC and self.analysis is None and self.parts:
            self.run_analysis()
        self.goto_step(i + 1)

    def _refresh_steps(self):
        cur = self.toolbox.currentIndex()
        n_imp = len(self.imported)
        n_pts = len(self.points_panel.points())
        states, extra = [], []
        # 1 entorno (opcional)
        states.append("done" if n_imp else "todo")
        extra.append(f"{n_imp} modelo{'s' if n_imp != 1 else ''}" if n_imp else "opcional")
        # 2 recorrido
        states.append("done" if n_pts >= 2 else "todo")
        extra.append(f"{n_pts} puntos" if n_pts else "")
        # 3 andamio
        states.append("done" if self.parts else "todo")
        extra.append(f"{self.stats.get('bays', 0)} vanos · {len(self.parts)} piezas" if self.parts else "")
        # 4 cálculo
        if self.analysis:
            lvl = self.analysis["status"]["level"]
            states.append({"ok": "done", "warning": "warn", "fail": "fail"}.get(lvl, "done"))
            extra.append(self.analysis["status"]["title"])
        else:
            states.append("todo")
            extra.append("")
        # 5 entregables
        states.append("todo")
        extra.append("")
        marks = {"done": "✔", "warn": "⚠", "fail": "✖"}
        for i, (state, ex) in enumerate(zip(states, extra)):
            mark = marks.get(state, "①②③④⑤"[i])
            self.toolbox.setItemText(
                i, f"{mark}   {i + 1}. {STEP_TITLES[i]}" + (f"   ·   {ex}" if ex else ""))
        self.btn_prev.setEnabled(cur > 0)
        self.btn_next.setVisible(cur < self.toolbox.count() - 1)
        self.btn_next.setText({STEP_CALC: "Entregables  ▶"}.get(cur, "Siguiente  ▶"))

    # ============================================================ inicio
    def _welcome_import(self):
        if not self.new_project(ask=True, show_welcome=False):
            return
        self.show_workspace()
        self.goto_step(STEP_ENV)
        self.import_geometry()
        if self.imported:
            self.goto_step(STEP_PATH)
            self.statusBar().showMessage(
                "Ahora pulsa «Marcar en el modelo» y haz clic en las esquinas de la fachada.", 12000)

    def _welcome_open(self):
        self.open_project()

    def _welcome_empty(self):
        if not self.new_project(ask=True, show_welcome=False):
            return
        self.show_workspace()
        self.goto_step(STEP_PATH)
        if not self.points_panel.points():
            self.points_panel.set_points([(0.0, 0.0, 0.0), (8.0, 0.0, 0.0)])

    def _open_recent(self, path):
        if path and os.path.exists(path):
            self.open_project(path)
        else:
            QtWidgets.QMessageBox.warning(self, APP_NAME, f"No se encuentra:\n{path}")
            self._remove_recent(path)
            self.welcome.set_recent(self._recent())

    def open_example(self):
        if not self.new_project(ask=True, show_welcome=False):
            return
        sd = samples_dir()
        self.show_workspace()
        self._import_file(os.path.join(sd, "edificio_L.step"), "auto", record=True)
        polys = importers.load_path(os.path.join(sd, "trayectoria_L.csv"))
        pts, _closed = importers.simplify_closed(polys[0])
        vals = self.params_panel.values()
        vals["floor_count"] = 3
        self.params_panel.set_values(vals)
        self.points_panel.set_points(pts)
        self._regen_timer.stop()
        self.generate()
        self.viewer.view("iso")
        self.goto_step(STEP_SCAFFOLD)
        self.statusBar().showMessage(
            "Ejemplo cargado. Cambia los datos del andamio o pulsa «Calcular».", 12000)

    # ============================================================ proyecto
    def _update_title(self):
        name = os.path.basename(self.project.path) if self.project.path else "Sin título"
        self.setWindowTitle(f"{name}{' *' if self._dirty else ''} — {APP_NAME} {__version__}")

    def _set_dirty(self, dirty=True):
        self._dirty = dirty
        self._update_title()

    def _load_project_into_ui(self):
        self.params_panel.set_values(self.project.params.to_dict())
        from calc.standalone import default_options
        self.calc_panel.form.set_values(default_options(**self.project.calc_options))
        self.points_panel.set_points(self.project.points)
        self.cutouts_panel.set_cutouts(self.project.params.cutouts)
        if self.project.params.cutouts:
            self.cutouts_section.btn.setChecked(True)

    def _collect_project(self):
        self.project.points = self.points_panel.points()
        vals = self.project.params.to_dict()
        vals.update(self.params_panel.values())
        vals["cutouts"] = self.cutouts_panel.cutouts()
        self.project.params = ScaffoldParams.from_dict(vals)
        self.project.calc_options = self.calc_panel.form.values()

    def _confirm_discard(self) -> bool:
        if not self._dirty:
            return True
        r = QtWidgets.QMessageBox.question(
            self, APP_NAME, "Hay cambios sin guardar. ¿Descartarlos?",
            QtWidgets.QMessageBox.Discard | QtWidgets.QMessageBox.Cancel)
        return r == QtWidgets.QMessageBox.Discard

    def _clear_imports(self):
        for key in list(self.imported):
            self.viewer.remove_import(key)
        self.imported.clear()
        self.import_list.clear()

    def new_project(self, ask=True, show_welcome=True) -> bool:
        if ask and not self._confirm_discard():
            return False
        self._clear_imports()
        self.project = Project()
        self.analysis = None
        self.parts, self.stats = [], {}
        self._load_project_into_ui()
        self._regen_timer.stop()
        self.viewer.set_scaffold([])
        self.viewer.set_cutouts([])
        self.cutouts_panel.set_warnings([])
        self.viewer.set_path([])
        self.calc_panel.card.set_state("none", "Sin calcular",
                                       "Pulsa <b>Calcular</b> para comprobar el andamio.")
        self.calc_panel.failures.clear()
        self.calc_panel.failures.hide()
        self.calc_panel.list_title.hide()
        self.calc_panel.detail.setText("")
        self.summary.setText("")
        self.status_chip.setText("")
        self.viewer._first_view = True
        self._set_dirty(False)
        self._refresh_steps()
        self.toolbox.setCurrentIndex(STEP_ENV)
        if show_welcome:
            self.show_welcome()
        return True

    def open_project(self, path: Optional[str] = None):
        if not path:
            if not self._confirm_discard():
                return
            path, _ = QtWidgets.QFileDialog.getOpenFileName(
                self, "Abrir proyecto", self._last_dir(), "Proyecto Andamios (*.andamio)")
            if not path:
                return
        try:
            proj = Project.load(path)
        except Exception as e:  # noqa: BLE001
            self._error("No se pudo abrir el proyecto", e)
            return
        self.new_project(ask=False, show_welcome=False)
        self.project = proj
        self._load_project_into_ui()
        self.show_workspace()
        for ref in proj.imports:
            if os.path.exists(ref.path):
                self._import_file(ref.path, ref.units, visible=ref.visible, record=False)
            else:
                self.statusBar().showMessage(f"No se encuentra {ref.path}", 8000)
        self._regen_timer.stop()
        self.generate()
        self._set_dirty(False)
        self._add_recent(path)
        self.goto_step(STEP_SCAFFOLD if self.parts else STEP_PATH)

    def save_project(self, as_new=False):
        self._collect_project()
        path = self.project.path
        if as_new or not path:
            path, _ = QtWidgets.QFileDialog.getSaveFileName(
                self, "Guardar proyecto", path or os.path.join(self._last_dir(), "andamio.andamio"),
                "Proyecto Andamios (*.andamio)")
            if not path:
                return
            if not path.lower().endswith(".andamio"):
                path += ".andamio"
        self.project.save(path)
        self._set_dirty(False)
        self._add_recent(path)
        self.statusBar().showMessage(f"Proyecto guardado en {path}", 5000)

    def closeEvent(self, ev):
        if self._confirm_discard():
            ev.accept()
        else:
            ev.ignore()

    # --- recientes ---------------------------------------------------------
    def _recent(self) -> List[str]:
        v = self.settings.value("recent", [])
        if isinstance(v, str):
            v = [v]
        return [p for p in (v or []) if p]

    def _add_recent(self, path):
        path = os.path.abspath(path)
        lst = [p for p in self._recent() if os.path.abspath(p) != path]
        self.settings.setValue("recent", [path] + lst[:MAX_RECENT - 1])
        self.settings.setValue("last_dir", os.path.dirname(path))
        self._update_recent_menu()

    def _remove_recent(self, path):
        self.settings.setValue("recent", [p for p in self._recent() if p != path])
        self._update_recent_menu()

    def _last_dir(self) -> str:
        return str(self.settings.value("last_dir", "") or "")

    def _update_recent_menu(self):
        if not hasattr(self, "recent_menu"):
            return
        self.recent_menu.clear()
        rec = self._recent()
        for p in rec:
            self.recent_menu.addAction(os.path.basename(p), lambda p=p: self._open_recent(p))
        self.recent_menu.setEnabled(bool(rec))

    # ============================================================ importar
    def _ask_units(self, path: str, default="auto") -> Optional[str]:
        ext = os.path.splitext(path)[1].lower()
        if ext in importers.CAD_EXTS:
            return "auto"      # STEP/IGES: OpenCASCADE entrega mm → se pasa a m solo
        items = ["Automático (mm si mide más de 500)", "Milímetros", "Centímetros", "Metros"]
        codes = ["auto", "mm", "cm", "m"]
        u, ok = QtWidgets.QInputDialog.getItem(
            self, "Unidades del modelo",
            f"¿En qué unidades está dibujado {os.path.basename(path)}?", items,
            codes.index(default), False)
        return codes[items.index(u)] if ok else None

    def import_geometry(self):
        paths, _ = QtWidgets.QFileDialog.getOpenFileNames(
            self, "Importar edificio o entorno", self._last_dir(), importers.geometry_file_filter())
        for p in paths:
            units = self._ask_units(p)
            if units is None:
                continue
            self.settings.setValue("last_dir", os.path.dirname(p))
            self._import_file(p, units)

    def _import_file(self, path, units="auto", visible=True, record=True):
        self.show_workspace()
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
        try:
            model = importers.load_geometry(
                path, units, progress=lambda msg: self.statusBar().showMessage(msg))
        except Exception as e:  # noqa: BLE001
            QtWidgets.QApplication.restoreOverrideCursor()
            self._error(f"No se pudo importar {os.path.basename(path)}", e)
            return
        QtWidgets.QApplication.restoreOverrideCursor()
        key = os.path.abspath(path)
        self.imported[key] = model
        self.viewer.add_import(key, model)
        lo, hi = model.bounds()
        it = QtWidgets.QListWidgetItem(
            f"{os.path.basename(path)}   ({hi[0]-lo[0]:.1f} × {hi[1]-lo[1]:.1f} × {hi[2]-lo[2]:.1f} m)")
        it.setToolTip(f"{path}\n{len(model.bodies)} cuerpos · {model.n_triangles:,} triángulos · "
                      f"unidades del archivo: {model.units}")
        it.setData(QtCore.Qt.UserRole, key)
        it.setFlags(it.flags() | QtCore.Qt.ItemIsUserCheckable)
        it.setCheckState(QtCore.Qt.Checked if visible else QtCore.Qt.Unchecked)
        self.import_list.blockSignals(True)
        self.import_list.addItem(it)
        self.import_list.blockSignals(False)
        if not visible:
            self.viewer.set_import_visible(key, False)
        if record:
            self.project.imports.append(ImportRef(key, units, True))
            self._set_dirty()
        self.statusBar().showMessage(
            f"Importado {os.path.basename(path)}: caja {hi[0]-lo[0]:.2f} × {hi[1]-lo[1]:.2f} × "
            f"{hi[2]-lo[2]:.2f} m", 10000)
        self._refresh_steps()

    def _on_import_item_changed(self, it):
        key = it.data(QtCore.Qt.UserRole)
        vis = it.checkState() == QtCore.Qt.Checked
        self.viewer.set_import_visible(key, vis)
        for ref in self.project.imports:
            if os.path.abspath(ref.path) == key:
                ref.visible = vis

    def _set_buildings_visible(self, on):
        for i in range(self.import_list.count()):
            self.import_list.item(i).setCheckState(QtCore.Qt.Checked if on else QtCore.Qt.Unchecked)

    def _remove_selected_import(self):
        it = self.import_list.currentItem()
        if it is None:
            return
        key = it.data(QtCore.Qt.UserRole)
        self.viewer.remove_import(key)
        self.viewer.render()
        self.imported.pop(key, None)
        self.project.imports = [r for r in self.project.imports if os.path.abspath(r.path) != key]
        self.import_list.takeItem(self.import_list.row(it))
        self._set_dirty()
        self._refresh_steps()

    def import_path(self):
        path, _ = QtWidgets.QFileDialog.getOpenFileName(
            self, "Importar recorrido", self._last_dir(), importers.path_file_filter())
        if not path:
            return
        units = "m"
        if path.lower().endswith(".dxf"):
            items = ["Milímetros", "Centímetros", "Metros"]
            u, ok = QtWidgets.QInputDialog.getItem(
                self, "Unidades del DXF", "¿En qué unidades está el dibujo?", items, 0, False)
            if not ok:
                return
            units = ["mm", "cm", "m"][items.index(u)]
        try:
            polys = importers.load_path(path, units)
        except Exception as e:  # noqa: BLE001
            self._error("No se pudo leer el recorrido", e)
            return
        if not polys:
            QtWidgets.QMessageBox.warning(self, APP_NAME, "No se encontró ninguna polilínea.")
            return
        poly = polys[0]
        if len(polys) > 1:
            names = [f"Polilínea {i + 1}: {len(p)} puntos" for i, p in enumerate(polys)]
            choice, ok = QtWidgets.QInputDialog.getItem(
                self, "Elegir polilínea", "El archivo tiene varias:", names, 0, False)
            if not ok:
                return
            poly = polys[names.index(choice)]
        pts, closed = importers.simplify_closed(poly)
        if closed:
            vals = self.params_panel.values()
            vals["closed_loop"] = True
            self.params_panel.set_values(vals)
        self.points_panel.set_points(pts)
        self.goto_step(STEP_PATH)

    # ============================================================ recorrido
    def _on_pick_toggled(self, on: bool):
        if on:
            self.show_workspace()
            if self.toolbox.currentIndex() != STEP_PATH:
                self.toolbox.setCurrentIndex(STEP_PATH)
        self.viewer.set_picking(on, self._on_picked if on else None)
        self.pick_banner.set_mode("points")
        self.pick_banner.setVisible(on)
        for sc in self._pick_shortcuts:
            sc.setEnabled(on)
        if on:
            self.viewer.widget.setFocus()

    def _stop_picking(self):
        if self.points_panel.btn_pick.isChecked():
            self.points_panel.btn_pick.setChecked(False)
        if self.cutouts_panel.btn_pick.isChecked():
            self.cutouts_panel.btn_pick.setChecked(False)

    def _pick_undo(self):
        if self.cutouts_panel.btn_pick.isChecked():
            self._cut_first = None
            self.viewer.set_marker(None)
        else:
            self.points_panel.remove_last()

    # ------------------------------------------------------------ recortes
    def _on_cut_pick_toggled(self, on: bool):
        if on and not self.parts:
            self.cutouts_panel.btn_pick.setChecked(False)
            self.statusBar().showMessage("Genera primero el andamio (pasos 2 y 3).", 6000)
            return
        if on and self.points_panel.btn_pick.isChecked():
            self.points_panel.btn_pick.setChecked(False)
        self._cut_first = None
        self.viewer.set_marker(None)
        self.viewer.set_scaffold_pickable(on)   # para que el clic dé en las barras
        self.viewer.set_picking(on, self._on_cut_picked if on else None)
        self.pick_banner.set_mode("cut" if on else "points")
        self.pick_banner.setVisible(on)
        for sc in self._pick_shortcuts:
            sc.setEnabled(on)
        if on:
            self.viewer.widget.setFocus()

    def _on_cut_picked(self, xyz):
        if self._cut_first is None:
            self._cut_first = xyz
            self.viewer.set_marker(xyz)
            return
        vals = self.params_panel.values()
        pts = self.points_panel.points()
        c = cutout_from_clicks(pts, self._cut_first, xyz,
                               float(vals.get("floor_height", 2.0)),
                               int(vals.get("floor_count", 1)),
                               base_z=float(pts[0][2]) if pts else 0.0)
        self._cut_first = None
        self.cutouts_panel.btn_pick.setChecked(False)
        self.cutouts_panel.add_cutout(c)

    def _on_picked(self, xyz):
        self.points_panel.add_point(xyz)

    def _draw_path(self):
        vals = self.params_panel.values()
        self.viewer.set_path(self.points_panel.points(), closed=vals.get("closed_loop", False),
                             active=self.points_panel.current_row())

    def _on_points_changed(self):
        self._draw_path()
        self._set_dirty()
        self._refresh_steps()
        if self.chk_auto.isChecked():
            self._regen_timer.start()

    def _on_params_changed(self):
        self._set_dirty()
        if self.chk_auto.isChecked():
            self._regen_timer.start()

    def _on_calc_options_changed(self):
        self._set_dirty()
        if self.analysis is not None:
            self.calc_panel.mark_stale(True)

    # ============================================================ generar
    def generate(self):
        self._collect_project()
        pts = self.project.points
        had_parts = bool(self.parts)
        if self.analysis is not None:
            self.analysis = None
            self.calc_panel.mark_stale(True)
            self.status_chip.setText("")
        if len(pts) < 2:
            self.viewer.set_scaffold([])
            self.viewer.set_cutouts([])
            self.parts, self.stats = [], {}
            self.summary.setText("Marca al menos <b>2 puntos</b> en el paso 2 (Recorrido).")
            self._refresh_steps()
            return
        try:
            self.parts, self.stats = generate_parts(pts, self.project.params)
        except Exception as e:  # noqa: BLE001
            self.summary.setText(f"<span style='color:{style.FAIL}'>No se pudo generar: {e}</span>")
            self._refresh_steps()
            return
        self.viewer.set_scaffold(self.parts)
        self.viewer.set_cutouts(self.stats.get("cutout_cells"))
        self.cutouts_panel.set_floor_count(self.project.params.floor_count)
        self.cutouts_panel.set_warnings(self.stats.get("warnings", []))
        self._draw_path()
        if not had_parts and not self.imported:
            self.viewer.reset_camera()
        s = self.stats
        extra = ""
        if s.get("cutout_cells"):
            n_cut = len(self.project.params.cutouts)
            extra = (f"<br><span style='color:{style.FAIL}'>{n_cut} recorte{'s' if n_cut != 1 else ''}"
                     f" ({len(s['cutout_cells'])} celdas vano×planta quitadas)</span>")
            if s.get("girders"):
                extra += f" · <b>{s['girders']} viga{'s' if s['girders'] != 1 else ''} puente</b>"
        self.summary.setText(
            f"<b>{s['bays']} vanos</b> · largo {s['total_length']:.2f} m · "
            f"alto {s['total_height']:.2f} m · {len(self.parts)} piezas<br>"
            f"<span style='color:{style.MUTED}'>Postes {s['poles']} · Travesaños {s['ledgers']} · "
            f"Plataformas {s['decks']} · Cruces {s['braces']} · Escaleras {s['ladders']} · "
            f"Bandejas {s['deck_total_weight_kg']:.0f} kg</span>{extra}")
        self._refresh_steps()

    # ============================================================ cálculo
    def _calc_from_toolbar(self):
        self.goto_step(STEP_CALC)
        self.run_analysis()

    def run_analysis(self):
        if not self.parts:
            self.generate()
        if not self.parts:
            self.statusBar().showMessage("Primero define el recorrido (paso 2).", 6000)
            return
        if self._thread is not None:
            return
        self._collect_project()
        self.calc_panel.set_running(True)
        self.statusBar().showMessage("Calculando…")
        self._thread = QtCore.QThread(self)
        self._worker = AnalysisWorker(list(self.parts), dict(self.project.calc_options))
        self._worker.moveToThread(self._thread)
        self._thread.started.connect(self._worker.run)
        self._worker.finished.connect(self._on_analysis_done)
        self._worker.failed.connect(self._on_analysis_failed)
        self._thread.start()

    def _end_thread(self):
        if self._thread is not None:
            self._thread.quit()
            self._thread.wait()
            self._thread = None
        self.calc_panel.set_running(False)

    def _on_analysis_done(self, res):
        self._end_thread()
        self.analysis = res
        self.calc_panel.show_result(res)
        if self.act_util.isChecked():
            self.viewer.color_by_utilization(res["utilization"])
        st = res["status"]
        color = {"ok": style.OK, "warning": style.WARN, "fail": style.FAIL}.get(st["level"], "#333")
        self.status_chip.setText(
            f"<span style='color:{color}'>●</span> {st['title']} · utilización máx. "
            f"{float(st['worst']):.2f}")
        self.statusBar().showMessage("Cálculo terminado.", 5000)
        self._refresh_steps()

    def _on_analysis_failed(self, msg):
        self._end_thread()
        self.calc_panel.card.set_state("fail", "Error en el cálculo",
                                       "No se pudo resolver el modelo. Detalle en la ventana de error.")
        QtWidgets.QMessageBox.critical(self, APP_NAME, msg[:3000])

    def _toggle_util_colors(self, on):
        if on and self.analysis:
            self.viewer.color_by_utilization(self.analysis["utilization"])
        elif not on:
            self.viewer.clear_utilization()

    def _on_failure_selected(self, f: dict):
        if f and f.get("coords"):
            self.viewer.focus_point(f["coords"])

    # ============================================================ exportar
    def _need_parts(self) -> bool:
        if not self.parts:
            QtWidgets.QMessageBox.information(
                self, APP_NAME, "Todavía no hay andamio: define el recorrido en el paso 2.")
            return False
        return True

    def _save_name(self, title, default, filt):
        path, _ = QtWidgets.QFileDialog.getSaveFileName(
            self, title, os.path.join(self._last_dir(), default), filt)
        if path:
            self.settings.setValue("last_dir", os.path.dirname(path))
        return path

    def export_bom(self):
        if not self._need_parts():
            return
        path = self._save_name("Exportar lista de materiales", "BOM_andamio.html", "HTML (*.html)")
        if not path:
            return
        try:
            from calc.standalone import write_bom_html
            write_bom_html(path, self.parts)
        except Exception as e:  # noqa: BLE001
            self._error("No se pudo exportar el BOM", e)
            return
        self._offer_open(path)

    def export_cad(self):
        if not self._need_parts():
            return
        path = self._save_name("Exportar plano de montaje", "plano_andamio_A3.html", "HTML (*.html)")
        if not path:
            return
        try:
            from calc.standalone import cad_sheets_html
            html, n = cad_sheets_html(self.parts, self.project.points, self.project.params,
                                      analysis=self.analysis, project_name=self.project.name)
            with open(path, "w", encoding="utf-8") as f:
                f.write(html)
        except Exception as e:  # noqa: BLE001
            self._error("No se pudo exportar el plano", e)
            return
        self.statusBar().showMessage(f"Plano de {n} hoja(s) escrito en {path}", 8000)
        self._offer_open(path)

    def export_model(self):
        if not self._need_parts():
            return
        path = self._save_name("Exportar modelo 3D", "andamio.glb",
                               "glTF binario (*.glb);;glTF (*.gltf);;OBJ (*.obj);;STL (*.stl);;PLY (*.ply)")
        if not path:
            return
        try:
            from .mesh_build import export_mesh
            export_mesh(self.parts, path)
        except Exception as e:  # noqa: BLE001
            self._error("No se pudo exportar el modelo", e)
            return
        self.statusBar().showMessage(f"Modelo exportado en {path}", 8000)

    def export_screenshot(self):
        path = self._save_name("Captura del visor", "andamio.png", "PNG (*.png)")
        if path:
            self.viewer.screenshot(path)
            self.statusBar().showMessage(f"Captura guardada en {path}", 6000)

    def _offer_open(self, path):
        r = QtWidgets.QMessageBox.question(
            self, APP_NAME, f"Archivo creado:\n{path}\n\n¿Abrirlo ahora?")
        if r == QtWidgets.QMessageBox.Yes:
            QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(path))

    # ============================================================ varios
    def _help(self):
        QtWidgets.QMessageBox.information(
            self, "Cómo se usa Andamios",
            "<b>1 · Entorno</b> — Importa el edificio (STEP, OBJ…). Opcional.<br>"
            "<b>2 · Recorrido</b> — Marca con el ratón las esquinas de la fachada (o escribe las "
            "coordenadas). El andamio va a la izquierda del sentido de avance: recorre en sentido "
            "horario visto desde arriba; si sale por dentro, «Invertir lado».<br>"
            "<b>3 · Andamio</b> — Plantas, altura, ancho y qué elementos incluir. Se actualiza solo.<br>"
            "<b>4 · Cálculo</b> — Uso y viento; pulsa Calcular. Verde = cumple, ámbar = ajustado, "
            "rojo = no cumple. Clic en una barra de la lista para verla.<br>"
            "<b>5 · Entregables</b> — Lista de materiales, plano A3, modelo 3D, captura.<br><br>"
            "<b>Visor:</b> botón izquierdo gira, rueda acerca, botón central (o Mayús+izquierdo) "
            "desplaza. <b>F</b> encuadra todo; Ctrl+1…4 cambia de vista.")

    def _prefer_gpu(self):
        from .gpu import prefer_high_performance_gpu_windows
        r = QtWidgets.QMessageBox.question(
            self, APP_NAME,
            "Esto añade una preferencia en la Configuración de gráficos de Windows "
            "(registro del usuario: HKCU\\Software\\Microsoft\\DirectX\\UserGpuPreferences) "
            "para que este programa use la GPU de alto rendimiento.\n\n"
            "Se puede deshacer desde Configuración > Sistema > Pantalla > Gráficos.\n"
            "Hay que reiniciar Andamios para que tenga efecto. ¿Continuar?")
        if r != QtWidgets.QMessageBox.Yes:
            return
        try:
            exe = prefer_high_performance_gpu_windows()
            QtWidgets.QMessageBox.information(self, APP_NAME, f"Preferencia guardada para:\n{exe}")
        except Exception as e:  # noqa: BLE001
            self._error("No se pudo guardar la preferencia", e)

    def _about(self):
        import vtk
        QtWidgets.QMessageBox.about(
            self, f"Acerca de {APP_NAME}",
            f"<b>{APP_NAME} {__version__}</b><br>"
            "Diseño paramétrico y cálculo de andamios multidireccionales "
            "(EN 1993-1-1 + EN 12811-1).<br><br>"
            f"Qt {QtCore.qVersion()} · VTK {vtk.vtkVersion.GetVTKVersion()}<br>"
            f"OpenGL: {self._gl_renderer()}<br><br>Licencia MIT.")

    def _gl_renderer(self) -> str:
        try:
            info = self.viewer.plotter.ren_win.ReportCapabilities()
            for line in info.splitlines():
                if "OpenGL renderer string" in line:
                    return line.split(":", 1)[1].strip()
        except Exception:  # noqa: BLE001
            pass
        return "?"

    def _error(self, title, exc):
        QtWidgets.QMessageBox.critical(self, APP_NAME, f"{title}:\n\n{type(exc).__name__}: {exc}")
