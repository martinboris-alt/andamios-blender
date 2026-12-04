"""Componentes de interfaz reutilizables: formularios con ayudas, secciones
plegables, iconos de paso, tarjeta de resultado, aviso de modo picar y
pantalla de inicio."""

from __future__ import annotations

from typing import Dict, List

from PySide6 import QtCore, QtGui, QtWidgets

from . import style
from .param_spec import Field


# ---------------------------------------------------------------------------
# Iconos dibujados (sin ficheros externos)
# ---------------------------------------------------------------------------

def step_icon(number: int, state: str) -> QtGui.QIcon:
    """Círculo con el número del paso. state: 'todo' | 'current' | 'done' | 'warn' | 'fail'."""
    colors = {"todo": "#9aa5b4", "current": "#ffffff", "done": style.OK,
              "warn": style.WARN, "fail": style.FAIL}
    size = 64
    pm = QtGui.QPixmap(size, size)
    pm.fill(QtCore.Qt.transparent)
    p = QtGui.QPainter(pm)
    p.setRenderHint(QtGui.QPainter.Antialiasing)
    col = QtGui.QColor(colors.get(state, "#9aa5b4"))
    p.setBrush(col)
    p.setPen(QtCore.Qt.NoPen)
    p.drawEllipse(4, 4, size - 8, size - 8)
    p.setPen(QtGui.QColor(style.ACCENT if state == "current" else "#ffffff"))
    f = p.font()
    f.setBold(True)
    f.setPixelSize(34)
    p.setFont(f)
    text = "✓" if state == "done" else ("!" if state in ("warn", "fail") else str(number))
    p.drawText(pm.rect(), QtCore.Qt.AlignCenter, text)
    p.end()
    return QtGui.QIcon(pm)


def dot_icon(color: str) -> QtGui.QIcon:
    pm = QtGui.QPixmap(32, 32)
    pm.fill(QtCore.Qt.transparent)
    p = QtGui.QPainter(pm)
    p.setRenderHint(QtGui.QPainter.Antialiasing)
    p.setBrush(QtGui.QColor(color))
    p.setPen(QtCore.Qt.NoPen)
    p.drawEllipse(6, 6, 20, 20)
    p.end()
    return QtGui.QIcon(pm)


# ---------------------------------------------------------------------------
# Sección plegable
# ---------------------------------------------------------------------------

class CollapsibleSection(QtWidgets.QWidget):
    def __init__(self, title: str, content: QtWidgets.QWidget, expanded=False, parent=None):
        super().__init__(parent)
        self.btn = QtWidgets.QToolButton()
        self.btn.setObjectName("sectionHeader")
        self.btn.setText(title)
        self.btn.setCheckable(True)
        self.btn.setChecked(expanded)
        self.btn.setToolButtonStyle(QtCore.Qt.ToolButtonTextBesideIcon)
        self.btn.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Fixed)
        self.btn.setCursor(QtCore.Qt.PointingHandCursor)
        self.content = content
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        lay.addWidget(self.btn)
        lay.addWidget(content)
        self.btn.toggled.connect(self._sync)
        self._sync(expanded)

    def _sync(self, on):
        self.btn.setArrowType(QtCore.Qt.DownArrow if on else QtCore.Qt.RightArrow)
        self.content.setVisible(on)


# ---------------------------------------------------------------------------
# Formularios
# ---------------------------------------------------------------------------

def _make_field(f: Field):
    if f.kind == "int":
        w = QtWidgets.QSpinBox()
        w.setRange(*f.opts)
    elif f.kind == "float":
        lo, hi, step, dec = f.opts
        w = QtWidgets.QDoubleSpinBox()
        w.setRange(lo, hi)
        w.setSingleStep(step)
        w.setDecimals(dec)
    elif f.kind == "bool":
        w = QtWidgets.QCheckBox(f.label)
    elif f.kind == "enum":
        w = QtWidgets.QComboBox()
        for val, text in f.opts:
            w.addItem(text, val)
    else:
        raise ValueError(f.kind)
    if f.suffix and f.kind in ("int", "float"):
        w.setSuffix(f.suffix)
    if f.kind in ("int", "float"):
        w.setKeyboardTracking(False)       # regenerar al terminar de escribir
        w.setMinimumWidth(110)
    if f.help:
        w.setToolTip(f.help)
        w.setStatusTip(f.help)
    return w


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
    """Formulario generado a partir de secciones (título, campos, avanzada).

    Las secciones avanzadas aparecen plegadas; los campos con `when` se
    desactivan cuando no aplican (p. ej. el largo de vano fijo sólo con
    "Todos iguales")."""

    changed = QtCore.Signal()

    def __init__(self, groups, parent=None, advanced_title="Avanzado"):
        super().__init__(parent)
        self._fields: Dict[str, tuple] = {}
        self._rows: List[tuple] = []          # (field, widget, label)
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)
        adv_box = QtWidgets.QWidget()
        adv_lay = QtWidgets.QVBoxLayout(adv_box)
        adv_lay.setContentsMargins(10, 0, 0, 0)
        n_adv = 0
        for title, fields, advanced in groups:
            box = QtWidgets.QGroupBox(title)
            form = QtWidgets.QFormLayout(box)
            form.setFieldGrowthPolicy(QtWidgets.QFormLayout.AllNonFixedFieldsGrow)
            form.setLabelAlignment(QtCore.Qt.AlignLeft)
            for f in fields:
                w = _make_field(f)
                _connect(w, f.kind, self._on_change)
                if f.kind == "bool":
                    form.addRow(w)
                    label = None
                else:
                    label = QtWidgets.QLabel(f.label)
                    if f.help:
                        label.setToolTip(f.help)
                    form.addRow(label, w)
                self._fields[f.name] = (w, f.kind)
                self._rows.append((f, w, label))
            if advanced:
                adv_lay.addWidget(box)
                n_adv += 1
            else:
                lay.addWidget(box)
        if n_adv:
            title = advanced_title if n_adv == 1 else f"{advanced_title} ({n_adv} secciones)"
            self.advanced = CollapsibleSection(title, adv_box)
            lay.addWidget(self.advanced)
        else:
            self.advanced = None
        self._update_enabled()

    def _on_change(self, *_):
        self._update_enabled()
        self.changed.emit()

    def _update_enabled(self):
        vals = self.values()
        for f, w, label in self._rows:
            if f.when is None:
                continue
            key, want = f.when
            on = vals.get(key) == want if key in vals else True
            w.setEnabled(on)
            if label is not None:
                label.setEnabled(on)

    def has(self, name) -> bool:
        return name in self._fields

    def set_values(self, values: dict):
        for name, (w, kind) in self._fields.items():
            if name in values:
                _set_value(w, kind, values[name])
        self._update_enabled()

    def values(self) -> dict:
        return {name: _get_value(w, kind) for name, (w, kind) in self._fields.items()}


class FormGroup(QtCore.QObject):
    """Varios FormPanel (en pasos distintos) que se leen y escriben como uno."""

    changed = QtCore.Signal()

    def __init__(self, *panels: FormPanel):
        super().__init__()
        self.panels = panels
        for p in panels:
            p.changed.connect(self.changed.emit)

    def values(self) -> dict:
        out = {}
        for p in self.panels:
            out.update(p.values())
        return out

    def set_values(self, values: dict):
        for p in self.panels:
            p.set_values(values)


# ---------------------------------------------------------------------------
# Tarjeta de resultado del cálculo
# ---------------------------------------------------------------------------

class StatusCard(QtWidgets.QFrame):
    LEVELS = {
        "none": ("#9aa5b4", "Sin calcular"),
        "ok": (style.OK, ""),
        "warning": (style.WARN, ""),
        "fail": (style.FAIL, ""),
    }

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("card")
        lay = QtWidgets.QHBoxLayout(self)
        lay.setContentsMargins(12, 10, 12, 10)
        self.light = QtWidgets.QLabel()
        self.light.setFixedSize(34, 34)
        lay.addWidget(self.light, 0, QtCore.Qt.AlignTop)
        col = QtWidgets.QVBoxLayout()
        self.title = QtWidgets.QLabel()
        f = self.title.font()
        f.setPointSizeF(f.pointSizeF() * 1.35)
        f.setBold(True)
        self.title.setFont(f)
        self.body = QtWidgets.QLabel()
        self.body.setWordWrap(True)
        self.body.setTextFormat(QtCore.Qt.RichText)
        col.addWidget(self.title)
        col.addWidget(self.body)
        lay.addLayout(col, 1)
        self.set_state("none", "Sin calcular", "Pulsa <b>Calcular</b> para comprobar el andamio.")

    def set_state(self, level: str, title: str, body: str):
        color = self.LEVELS.get(level, self.LEVELS["none"])[0]
        self.light.setStyleSheet(f"background:{color}; border-radius:17px;")
        self.title.setText(title)
        self.title.setStyleSheet(f"color:{color};")
        self.body.setText(body)


# ---------------------------------------------------------------------------
# Aviso sobre el visor (modo picar)
# ---------------------------------------------------------------------------

class PickBanner(QtWidgets.QFrame):
    finish = QtCore.Signal()
    undo = QtCore.Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("pickBanner")
        lay = QtWidgets.QHBoxLayout(self)
        lay.setContentsMargins(12, 6, 8, 6)
        self.label = QtWidgets.QLabel(
            "<b>Añadiendo puntos:</b> haz clic sobre el edificio o el suelo. "
            "<b>Retroceso</b> borra el último · <b>Esc</b> o <b>Intro</b> termina.")
        lay.addWidget(self.label, 1)
        b_undo = QtWidgets.QPushButton("Deshacer último")
        b_undo.clicked.connect(self.undo.emit)
        lay.addWidget(b_undo)
        self.b_undo = b_undo
        b = style.primary(QtWidgets.QPushButton("Terminar"))
        b.clicked.connect(self.finish.emit)
        lay.addWidget(b)
        self.b_finish = b
        self.hide()

    _TEXTS = {
        "points": ("<b>Añadiendo puntos:</b> haz clic sobre el edificio o el suelo. "
                   "<b>Retroceso</b> borra el último · <b>Esc</b> o <b>Intro</b> termina.",
                   "Deshacer último", "Terminar"),
        "cut": ("<b>Marcando un recorte:</b> clic en dos esquinas opuestas del hueco, sobre el "
                "andamio (abajo-izquierda y arriba-derecha). Dos clics a la misma altura = "
                "todo lo alto. <b>Esc</b> cancela.",
                "Repetir primer clic", "Cancelar"),
    }

    def set_mode(self, mode: str):
        text, undo, finish = self._TEXTS[mode]
        self.label.setText(text)
        self.label.setWordWrap(True)
        self.b_undo.setText(undo)
        self.b_finish.setText(finish)


def big_button(title: str, subtitle: str) -> QtWidgets.QPushButton:
    """Botón grande de dos líneas: título en negrita y explicación debajo."""
    b = QtWidgets.QPushButton()
    b.setProperty("big", True)
    b.setCursor(QtCore.Qt.PointingHandCursor)
    lay = QtWidgets.QVBoxLayout(b)
    lay.setContentsMargins(16, 10, 16, 10)
    lay.setSpacing(2)
    t = QtWidgets.QLabel(title)
    t.setObjectName("bigTitle")
    s = QtWidgets.QLabel(subtitle)
    s.setObjectName("bigSub")
    s.setWordWrap(True)
    for lab in (t, s):
        lab.setAttribute(QtCore.Qt.WA_TransparentForMouseEvents)
        lay.addWidget(lab)
    b.setMinimumHeight(64)
    return b


# ---------------------------------------------------------------------------
# Pantalla de inicio
# ---------------------------------------------------------------------------

class WelcomePage(QtWidgets.QWidget):
    example = QtCore.Signal()
    import_building = QtCore.Signal()
    open_project = QtCore.Signal()
    start_empty = QtCore.Signal()
    open_recent = QtCore.Signal(str)

    def __init__(self, version: str, parent=None):
        super().__init__(parent)
        self.setObjectName("welcome")
        self.setAttribute(QtCore.Qt.WA_StyledBackground, True)
        outer = QtWidgets.QVBoxLayout(self)
        outer.addStretch(1)
        row = QtWidgets.QHBoxLayout()
        row.addStretch(1)
        col = QtWidgets.QVBoxLayout()
        col.setSpacing(10)

        head = QtWidgets.QHBoxLayout()
        import os
        icon_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "resources", "andamios.png")
        logo = QtWidgets.QLabel()
        if os.path.exists(icon_path):
            logo.setPixmap(QtGui.QPixmap(icon_path).scaled(
                72, 72, QtCore.Qt.KeepAspectRatio, QtCore.Qt.SmoothTransformation))
        head.addWidget(logo)
        titles = QtWidgets.QVBoxLayout()
        t = QtWidgets.QLabel("Andamios")
        f = t.font()
        f.setPointSizeF(f.pointSizeF() * 2.4)
        f.setBold(True)
        t.setFont(f)
        titles.addWidget(t)
        titles.addWidget(style.hint(
            f"Diseño y cálculo de andamios multidireccionales · EN 12811-1 + EN 1993-1-1 · v{version}"))
        head.addLayout(titles, 1)
        col.addLayout(head)
        col.addSpacing(14)

        def big(text, sub, sig):
            b = big_button(text, sub)
            b.setMinimumWidth(520)
            b.clicked.connect(sig.emit)
            col.addWidget(b)
            return b

        big("▶   Ver un ejemplo", "Edificio en L con su recorrido: genera y calcula en un clic.", self.example)
        big("⬆   Importar el edificio", "STEP, IGES, OBJ, STL o glTF. Después marcas el recorrido sobre él.",
            self.import_building)
        big("📂   Abrir un proyecto", "Un archivo .andamio guardado antes.", self.open_project)
        big("✎   Empezar sin modelo", "Escribe las coordenadas del recorrido a mano.", self.start_empty)

        self.recent_title = QtWidgets.QLabel("<b>Recientes</b>")
        col.addSpacing(8)
        col.addWidget(self.recent_title)
        self.recent = QtWidgets.QListWidget()
        self.recent.setMaximumHeight(120)
        self.recent.itemActivated.connect(lambda it: self.open_recent.emit(it.data(QtCore.Qt.UserRole)))
        self.recent.itemClicked.connect(lambda it: self.open_recent.emit(it.data(QtCore.Qt.UserRole)))
        col.addWidget(self.recent)

        row.addLayout(col)
        row.addStretch(1)
        outer.addLayout(row)
        outer.addStretch(2)

    def set_recent(self, paths):
        import os
        self.recent.clear()
        for p in paths:
            it = QtWidgets.QListWidgetItem(f"{os.path.basename(p)}   —   {os.path.dirname(p)}")
            it.setData(QtCore.Qt.UserRole, p)
            self.recent.addItem(it)
        vis = bool(paths)
        self.recent.setVisible(vis)
        self.recent_title.setVisible(vis)
