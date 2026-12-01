"""Ventana principal de Andamios (PySide6)."""

from __future__ import annotations

import os
import traceback
from typing import Dict, List, Optional

from PySide6 import QtCore, QtGui, QtWidgets

from andamios_core import COLLECTIONS, ScaffoldParams, __version__, generate_parts

from . import importers
from .param_spec import CALC_FIELDS, SCAFFOLD_GROUPS
from .project import ImportRef, Project

APP_NAME = "Andamios"


# ---------------------------------------------------------------------------
# Formularios
# ---------------------------------------------------------------------------

def _make_field(kind, opts):
    if kind == "int":
        w = QtWidgets.QSpinBox()
        w.setRange(*opts)
        return w
    if kind == "float":
        lo, hi, step, dec = opts
        w = QtWidgets.QDoubleSpinBox()
        w.setRange(lo, hi)
        w.setSingleStep(step)
        w.setDecimals(dec)
        return w
    if kind == "bool":
        return QtWidgets.QCheckBox()
    if kind == "enum":
        w = QtWidgets.QComboBox()
        for val, text in opts:
            w.addItem(text, val)
        return w
    raise ValueError(kind)


def _set_value(w, kind, value):
    w.blockSignals(True)
    if kind in ("int", "float"):
        w.setValue(value)
    elif kind == "bool":
        w.setChecked(bool(value))
    else:
        i = w.findData(value)
        w.setCurrentIndex(max(0, i))
    w.blockSignals(False)


def _get_value(w, kind):
    if kind in ("int", "float"):
        return w.value()
    if kind == "bool":
        return w.isChecked()
    return w.currentData()


def _connect(w, kind, slot):
    if kind in ("int", "float"):
        w.valueChanged.connect(slot)
    elif kind == "bool":
        w.toggled.connect(slot)
    else:
        w.currentIndexChanged.connect(slot)


class FormPanel(QtWidgets.QWidget):
    """Formulario generado a partir de una lista de campos."""

    changed = QtCore.Signal()

    def __init__(self, groups, parent=None):
        super().__init__(parent)
        self._fields: Dict[str, tuple] = {}
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(4, 4, 4, 4)
        for title, fields in groups:
            box = QtWidgets.QGroupBox(title)
            form = QtWidgets.QFormLayout(box)
            form.setFieldGrowthPolicy(QtWidgets.QFormLayout.AllNonFixedFieldsGrow)
            for name, label, kind, opts in fields:
                w = _make_field(kind, opts)
                _connect(w, kind, lambda *_: self.changed.emit())
                form.addRow(label, w)
                self._fields[name] = (w, kind)
            lay.addWidget(box)
        lay.addStretch(1)

    def set_values(self, values: dict):
        for name, (w, kind) in self._fields.items():
            if name in values:
                _set_value(w, kind, values[name])

    def values(self) -> dict:
        return {name: _get_value(w, kind) for name, (w, kind) in self._fields.items()}


# ---------------------------------------------------------------------------
# Trayectoria
# ---------------------------------------------------------------------------

class PointsPanel(QtWidgets.QWidget):
    changed = QtCore.Signal()
    pick_toggled = QtCore.Signal(bool)
    import_requested = QtCore.Signal()
    selection_changed = QtCore.Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(4, 4, 4, 4)
        help_ = QtWidgets.QLabel(
            "Vértices de la trayectoria (m). El andamio se monta a la "
            "<b>izquierda</b> del sentido de avance: recorre la fachada en "
            "sentido horario (visto desde arriba) para dejarlo por fuera.")
        help_.setWordWrap(True)
        help_.setStyleSheet("color:#444")
        lay.addWidget(help_)
        self.table = QtWidgets.QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["X", "Y", "Z"])
        self.table.horizontalHeader().setSectionResizeMode(QtWidgets.QHeaderView.Stretch)
        self.table.verticalHeader().setDefaultSectionSize(22)
        self.table.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QtWidgets.QAbstractItemView.SingleSelection)
        self.table.itemChanged.connect(self._on_item_changed)
        self.table.itemSelectionChanged.connect(
            lambda: self.selection_changed.emit(self.current_row()))
        lay.addWidget(self.table, 1)

        row1 = QtWidgets.QHBoxLayout()
        self.btn_pick = QtWidgets.QPushButton("✚ Picar en el modelo")
        self.btn_pick.setCheckable(True)
        self.btn_pick.setToolTip("Activa y haz clic en el visor: cada clic añade un punto "
                                 "sobre la geometría importada.")
        self.btn_pick.toggled.connect(self.pick_toggled.emit)
        row1.addWidget(self.btn_pick)
        b = QtWidgets.QPushButton("Importar…")
        b.setToolTip("Trayectoria desde DXF (polilínea) o CSV (x;y;z por línea)")
        b.clicked.connect(self.import_requested.emit)
        row1.addWidget(b)
        lay.addLayout(row1)

        row2 = QtWidgets.QHBoxLayout()
        for text, tip, fn in (("+", "Añadir punto", self._add),
                              ("−", "Quitar punto", self._remove),
                              ("↑", "Subir", lambda: self._move(-1)),
                              ("↓", "Bajar", lambda: self._move(1)),
                              ("⇄", "Invertir sentido (cambia el lado del andamio)", self._reverse)):
            bt = QtWidgets.QToolButton()
            bt.setText(text)
            bt.setToolTip(tip)
            bt.clicked.connect(fn)
            row2.addWidget(bt)
        row2.addStretch(1)
        lay.addLayout(row2)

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

    def _on_item_changed(self, _item):
        self.changed.emit()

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
# Cálculo en segundo plano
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


class CalcPanel(QtWidgets.QWidget):
    run_requested = QtCore.Signal()
    failure_selected = QtCore.Signal(dict)

    def __init__(self, parent=None):
        super().__init__(parent)
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(4, 4, 4, 4)
        self.form = FormPanel([("Cargas y combinación", CALC_FIELDS)])
        lay.addWidget(self.form)
        self.btn = QtWidgets.QPushButton("▶  Calcular (EN 1993-1-1 + EN 12811)")
        self.btn.setStyleSheet("font-weight:bold; padding:6px")
        self.btn.clicked.connect(self.run_requested.emit)
        lay.addWidget(self.btn)
        self.status = QtWidgets.QLabel("Sin calcular.")
        self.status.setWordWrap(True)
        self.status.setTextFormat(QtCore.Qt.RichText)
        lay.addWidget(self.status)
        lay.addWidget(QtWidgets.QLabel("Elementos críticos (utilización ≥ 0,85):"))
        self.failures = QtWidgets.QListWidget()
        self.failures.itemClicked.connect(
            lambda it: self.failure_selected.emit(it.data(QtCore.Qt.UserRole)))
        lay.addWidget(self.failures, 1)

    def show_result(self, res: dict):
        st = res["status"]
        color = {"ok": "#2f855a", "warning": "#b7791f", "fail": "#c53030"}.get(st["level"], "#333")
        d = res.get("deflections", {})
        self.status.setText(
            f"<div style='font-size:14px;color:{color}'><b>{st['title']}</b></div>"
            f"<div>{st['subtitle']}</div>"
            f"<div>Utilización máx. <b>{float(st['worst']):.2f}</b> · "
            f"{int(st['n_failed'])} de {int(st['n_total'])} barras no cumplen</div>"
            f"<div>{d.get('worst_label', '')}</div>")
        self.failures.clear()
        for f in res["failures"]:
            it = QtWidgets.QListWidgetItem(
                f"{f['utilization']:.2f} · {f['member_id'][2:]} · {f.get('severity_label', '')} "
                f"· {f.get('type', '')}")
            it.setToolTip(f"{f.get('why', '')}\n\nSolución: {f.get('fix', '')}")
            it.setData(QtCore.Qt.UserRole, f)
            self.failures.addItem(it)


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

        from .viewer import ScaffoldViewer
        self.viewer = ScaffoldViewer(self)
        self.setCentralWidget(self.viewer.widget)

        self._regen_timer = QtCore.QTimer(self, singleShot=True, interval=150)
        self._regen_timer.timeout.connect(self.generate)

        self._build_docks()
        self._build_menus()
        self.statusBar().showMessage("Listo. Importa la geometría del entorno o define la trayectoria.")
        self.resize(1500, 900)
        self._load_project_into_ui()
        self._update_title()

    # ------------------------------------------------------------------ UI
    def _build_docks(self):
        # Izquierda: trayectoria + parámetros
        self.points_panel = PointsPanel()
        self.points_panel.changed.connect(self._on_points_changed)
        self.points_panel.pick_toggled.connect(self._on_pick_toggled)
        self.points_panel.import_requested.connect(self.import_path)
        self.points_panel.selection_changed.connect(lambda _r: self._draw_path())
        self.params_panel = FormPanel(SCAFFOLD_GROUPS)
        self.params_panel.changed.connect(self._on_params_changed)

        left = QtWidgets.QWidget()
        ll = QtWidgets.QVBoxLayout(left)
        ll.setContentsMargins(0, 0, 0, 0)
        gen_row = QtWidgets.QHBoxLayout()
        self.btn_gen = QtWidgets.QPushButton("⟳  Generar / Actualizar")
        self.btn_gen.setStyleSheet("font-weight:bold; padding:6px")
        self.btn_gen.clicked.connect(self.generate)
        self.chk_auto = QtWidgets.QCheckBox("Auto")
        self.chk_auto.setChecked(True)
        self.chk_auto.setToolTip("Regenerar al cambiar puntos o parámetros")
        gen_row.addWidget(self.btn_gen, 1)
        gen_row.addWidget(self.chk_auto)
        ll.addLayout(gen_row)
        split = QtWidgets.QSplitter(QtCore.Qt.Vertical)
        split.addWidget(self.points_panel)
        scroll = QtWidgets.QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(self.params_panel)
        split.addWidget(scroll)
        split.setSizes([260, 600])
        ll.addWidget(split, 1)
        self.summary = QtWidgets.QLabel()
        self.summary.setWordWrap(True)
        self.summary.setStyleSheet("color:#333; padding:4px; background:#eef2f6")
        ll.addWidget(self.summary)

        dl = QtWidgets.QDockWidget("Andamio", self)
        dl.setObjectName("dock_andamio")
        dl.setWidget(left)
        dl.setMinimumWidth(360)
        self.addDockWidget(QtCore.Qt.LeftDockWidgetArea, dl)

        # Derecha: capas + cálculo
        right = QtWidgets.QTabWidget()
        layers = QtWidgets.QWidget()
        lay = QtWidgets.QVBoxLayout(layers)
        lay.addWidget(QtWidgets.QLabel("<b>Geometría importada</b>"))
        self.import_list = QtWidgets.QListWidget()
        self.import_list.itemChanged.connect(self._on_import_item_changed)
        lay.addWidget(self.import_list)
        row = QtWidgets.QHBoxLayout()
        bt_imp = QtWidgets.QPushButton("Importar…")
        bt_imp.clicked.connect(self.import_geometry)
        bt_rm = QtWidgets.QPushButton("Quitar")
        bt_rm.clicked.connect(self._remove_selected_import)
        row.addWidget(bt_imp)
        row.addWidget(bt_rm)
        lay.addLayout(row)
        op_row = QtWidgets.QHBoxLayout()
        op_row.addWidget(QtWidgets.QLabel("Opacidad"))
        self.opacity = QtWidgets.QSlider(QtCore.Qt.Horizontal)
        self.opacity.setRange(10, 100)
        self.opacity.setValue(100)
        self.opacity.valueChanged.connect(lambda v: self.viewer.set_import_opacity(v / 100.0))
        op_row.addWidget(self.opacity)
        lay.addLayout(op_row)
        lay.addWidget(QtWidgets.QLabel("<b>Categorías del andamio</b>"))
        self.cat_list = QtWidgets.QListWidget()
        for c in COLLECTIONS:
            it = QtWidgets.QListWidgetItem(c)
            it.setFlags(it.flags() | QtCore.Qt.ItemIsUserCheckable)
            it.setCheckState(QtCore.Qt.Checked)
            self.cat_list.addItem(it)
        self.cat_list.itemChanged.connect(
            lambda it: self.viewer.set_category_visible(
                it.text(), it.checkState() == QtCore.Qt.Checked))
        lay.addWidget(self.cat_list, 1)
        right.addTab(layers, "Capas")

        self.calc_panel = CalcPanel()
        self.calc_panel.run_requested.connect(self.run_analysis)
        self.calc_panel.failure_selected.connect(self._on_failure_selected)
        right.addTab(self.calc_panel, "Cálculo")

        dr = QtWidgets.QDockWidget("Proyecto", self)
        dr.setObjectName("dock_proyecto")
        dr.setWidget(right)
        dr.setMinimumWidth(320)
        self.addDockWidget(QtCore.Qt.RightDockWidgetArea, dr)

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
        act(m, "Guardar proyecto", self.save_project, "Ctrl+S")
        act(m, "Guardar proyecto como…", lambda: self.save_project(as_new=True), "Ctrl+Shift+S")
        m.addSeparator()
        act(m, "Importar geometría (STEP, IGES, OBJ, STL, glTF)…", self.import_geometry, "Ctrl+I")
        act(m, "Importar trayectoria (DXF, CSV)…", self.import_path)
        m.addSeparator()
        exp = m.addMenu("Exportar")
        act(exp, "Lista de materiales (BOM, HTML)…", self.export_bom)
        act(exp, "Plano CAD A3 multihoja (HTML/SVG)…", self.export_cad)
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
        act(v, "Colores por categoría (quitar utilización)", self.viewer.clear_utilization)

        c = mb.addMenu("&Cálculo")
        act(c, "Calcular", self.run_analysis, "F5")

        o = mb.addMenu("&Opciones")
        if os.name == "nt":
            act(o, "Usar la GPU de alto rendimiento (NVIDIA)…", self._prefer_gpu)

        h = mb.addMenu("Ay&uda")
        act(h, "Acerca de Andamios", self._about)

    # ------------------------------------------------------------- proyecto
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

    def _collect_project(self):
        self.project.points = self.points_panel.points()
        vals = self.project.params.to_dict()
        vals.update(self.params_panel.values())
        self.project.params = ScaffoldParams.from_dict(vals)
        self.project.calc_options = self.calc_panel.form.values()

    def _confirm_discard(self) -> bool:
        if not self._dirty:
            return True
        r = QtWidgets.QMessageBox.question(
            self, APP_NAME, "Hay cambios sin guardar. ¿Descartarlos?",
            QtWidgets.QMessageBox.Discard | QtWidgets.QMessageBox.Cancel)
        return r == QtWidgets.QMessageBox.Discard

    def new_project(self):
        if not self._confirm_discard():
            return
        for key in list(self.imported):
            self.viewer.remove_import(key)
        self.imported.clear()
        self.import_list.clear()
        self.project = Project()
        self._load_project_into_ui()
        self.viewer.set_scaffold([])
        self._set_dirty(False)

    def open_project(self, path: Optional[str] = None):
        if not path:
            if not self._confirm_discard():
                return
            path, _ = QtWidgets.QFileDialog.getOpenFileName(
                self, "Abrir proyecto", "", "Proyecto Andamios (*.andamio)")
            if not path:
                return
        try:
            proj = Project.load(path)
        except Exception as e:  # noqa: BLE001
            self._error("No se pudo abrir el proyecto", e)
            return
        for key in list(self.imported):
            self.viewer.remove_import(key)
        self.imported.clear()
        self.import_list.clear()
        self.project = proj
        self._load_project_into_ui()
        for ref in proj.imports:
            if os.path.exists(ref.path):
                self._import_file(ref.path, ref.units, visible=ref.visible, record=False)
            else:
                self.statusBar().showMessage(f"No se encuentra {ref.path}", 8000)
        self.generate()
        self._set_dirty(False)

    def save_project(self, as_new=False):
        self._collect_project()
        path = self.project.path
        if as_new or not path:
            path, _ = QtWidgets.QFileDialog.getSaveFileName(
                self, "Guardar proyecto", path or "andamio.andamio", "Proyecto Andamios (*.andamio)")
            if not path:
                return
            if not path.lower().endswith(".andamio"):
                path += ".andamio"
        self.project.save(path)
        self._set_dirty(False)
        self.statusBar().showMessage(f"Proyecto guardado en {path}", 5000)

    def closeEvent(self, ev):
        if self._confirm_discard():
            ev.accept()
        else:
            ev.ignore()

    # ----------------------------------------------------------- importar
    def _ask_units(self, path: str, default="auto") -> Optional[str]:
        ext = os.path.splitext(path)[1].lower()
        items = ["auto", "mm", "cm", "m"]
        tip = ("STEP/IGES: OpenCASCADE entrega milímetros ('auto' = mm)."
               if ext in importers.CAD_EXTS else
               "Mallas: 'auto' supone mm si el modelo mide más de 500 unidades.")
        u, ok = QtWidgets.QInputDialog.getItem(
            self, "Unidades del archivo", f"{os.path.basename(path)}\n{tip}", items,
            items.index(default), False)
        return u if ok else None

    def import_geometry(self):
        paths, _ = QtWidgets.QFileDialog.getOpenFileNames(
            self, "Importar geometría", "", importers.geometry_file_filter())
        for p in paths:
            units = self._ask_units(p)
            if units is None:
                continue
            self._import_file(p, units)

    def _import_file(self, path, units="auto", visible=True, record=True):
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
        it = QtWidgets.QListWidgetItem(
            f"{os.path.basename(path)}  ({model.n_triangles:,} triáng., {model.units})")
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
        lo, hi = model.bounds()
        self.statusBar().showMessage(
            f"Importado {os.path.basename(path)}: {len(model.bodies)} cuerpos, "
            f"{model.n_triangles:,} triángulos, caja {hi[0]-lo[0]:.2f} × {hi[1]-lo[1]:.2f} × "
            f"{hi[2]-lo[2]:.2f} m", 10000)

    def _on_import_item_changed(self, it):
        key = it.data(QtCore.Qt.UserRole)
        vis = it.checkState() == QtCore.Qt.Checked
        self.viewer.set_import_visible(key, vis)
        for ref in self.project.imports:
            if os.path.abspath(ref.path) == key:
                ref.visible = vis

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

    def import_path(self):
        path, _ = QtWidgets.QFileDialog.getOpenFileName(
            self, "Importar trayectoria", "", importers.path_file_filter())
        if not path:
            return
        units = "m"
        if path.lower().endswith(".dxf"):
            units, ok = QtWidgets.QInputDialog.getItem(
                self, "Unidades del DXF", "Unidades del dibujo:", ["mm", "cm", "m"], 0, False)
            if not ok:
                return
        try:
            polys = importers.load_path(path, units)
        except Exception as e:  # noqa: BLE001
            self._error("No se pudo leer la trayectoria", e)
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

    # ----------------------------------------------------------- trayectoria
    def _on_pick_toggled(self, on: bool):
        self.viewer.set_picking(on, self._on_picked if on else None)
        self.statusBar().showMessage(
            "Modo picar: clic izquierdo sobre la geometría añade un punto. "
            "Vuelve a pulsar el botón para terminar." if on else "Modo picar desactivado.", 0 if on else 3000)

    def _on_picked(self, xyz):
        self.points_panel.add_point(xyz)

    def _draw_path(self):
        vals = self.params_panel.values()
        self.viewer.set_path(self.points_panel.points(), closed=vals.get("closed_loop", False),
                             active=self.points_panel.current_row())

    def _on_points_changed(self):
        self._draw_path()
        self._set_dirty()
        if self.chk_auto.isChecked():
            self._regen_timer.start()

    def _on_params_changed(self):
        self._set_dirty()
        if self.chk_auto.isChecked():
            self._regen_timer.start()

    # -------------------------------------------------------------- generar
    def generate(self):
        self._collect_project()
        pts = self.project.points
        if len(pts) < 2:
            self.viewer.set_scaffold([])
            self.parts, self.stats = [], {}
            self.summary.setText("Añade al menos 2 puntos a la trayectoria.")
            return
        try:
            self.parts, self.stats = generate_parts(pts, self.project.params)
        except Exception as e:  # noqa: BLE001
            self.summary.setText(f"<span style='color:#c53030'>{e}</span>")
            return
        self.analysis = None
        self.viewer.set_scaffold(self.parts)
        self._draw_path()
        s = self.stats
        self.summary.setText(
            f"<b>{s['bays']} vanos</b> · L = {s['total_length']:.2f} m · "
            f"H = {s['total_height']:.2f} m · {len(self.parts)} piezas<br>"
            f"Postes {s['poles']} · Travesaños {s['ledgers']} · Plataformas {s['decks']} · "
            f"Cruces {s['braces']} · Escaleras {s['ladders']} · "
            f"Bandejas {s['deck_total_weight_kg']:.0f} kg")

    # --------------------------------------------------------------- cálculo
    def run_analysis(self):
        if not self.parts:
            self.generate()
        if not self.parts:
            return
        if self._thread is not None:
            return
        self._collect_project()
        self.calc_panel.btn.setEnabled(False)
        self.calc_panel.status.setText("Calculando…")
        self.statusBar().showMessage("Calculando con PyNiteFEA…")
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
        self.calc_panel.btn.setEnabled(True)

    def _on_analysis_done(self, res):
        self._end_thread()
        self.analysis = res
        self.calc_panel.show_result(res)
        self.viewer.color_by_utilization(res["utilization"])
        st = res["status"]
        self.statusBar().showMessage(
            f"Cálculo terminado: {st['title']} · utilización máx. {float(st['worst']):.2f}", 10000)

    def _on_analysis_failed(self, msg):
        self._end_thread()
        self.calc_panel.status.setText(f"<span style='color:#c53030'>Error en el cálculo</span>")
        QtWidgets.QMessageBox.critical(self, APP_NAME, msg[:3000])

    def _on_failure_selected(self, f: dict):
        if f and f.get("coords"):
            self.viewer.focus_point(f["coords"])
            self.statusBar().showMessage(f"{f['member_id']}: {f.get('why', '')}", 15000)

    # -------------------------------------------------------------- exportar
    def _need_parts(self) -> bool:
        if not self.parts:
            QtWidgets.QMessageBox.information(self, APP_NAME, "Genera primero el andamio.")
            return False
        return True

    def export_bom(self):
        if not self._need_parts():
            return
        path, _ = QtWidgets.QFileDialog.getSaveFileName(
            self, "Exportar BOM", "BOM_andamio.html", "HTML (*.html)")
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
        path, _ = QtWidgets.QFileDialog.getSaveFileName(
            self, "Exportar plano CAD", "plano_andamio_A3.html", "HTML (*.html)")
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
        path, _ = QtWidgets.QFileDialog.getSaveFileName(
            self, "Exportar modelo 3D", "andamio.glb",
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
        path, _ = QtWidgets.QFileDialog.getSaveFileName(
            self, "Captura del visor", "andamio.png", "PNG (*.png)")
        if path:
            self.viewer.screenshot(path)

    def _offer_open(self, path):
        r = QtWidgets.QMessageBox.question(
            self, APP_NAME, f"Archivo creado:\n{path}\n\n¿Abrirlo ahora?")
        if r == QtWidgets.QMessageBox.Yes:
            QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(path))

    # ---------------------------------------------------------------- varios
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
