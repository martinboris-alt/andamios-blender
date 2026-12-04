"""Recortes (huecos) del andamio: tabla + marcado con dos clics en el visor.

Cada recorte es {"s0", "s1", "f0", "f1"}: tramo a lo largo del recorrido (m
desde P0) y plantas que se quitan (1 = la más baja). El núcleo lo ajusta a
vanos y plantas completos y deja el resto montable (ver andamios_core.generator).
"""

from typing import List, Optional, Sequence

import numpy as np
from PySide6 import QtCore, QtWidgets

from . import style


def project_on_path(points: Sequence, xyz) -> float:
    """Distancia a lo largo del recorrido (planta XY) del punto más cercano a `xyz`."""
    pts = np.asarray(points, float)[:, :2]
    p = np.asarray(xyz, float)[:2]
    best_d, best_s, acc = None, 0.0, 0.0
    for a, b in zip(pts[:-1], pts[1:]):
        ab = b - a
        L = float(np.linalg.norm(ab))
        if L < 1e-9:
            continue
        t = float(np.clip(np.dot(p - a, ab) / (L * L), 0.0, 1.0))
        d = float(np.linalg.norm(a + ab * t - p))
        if best_d is None or d < best_d:
            best_d, best_s = d, acc + t * L
        acc += L
    return best_s


def cutout_from_clicks(points, p1, p2, floor_height: float, floor_count: int,
                       base_z: float = 0.0) -> dict:
    """Dos esquinas opuestas del hueco → recorte. Si los dos clics están casi a
    la misma altura se entiende «a todo lo alto»."""
    s0, s1 = sorted((project_on_path(points, p1), project_on_path(points, p2)))
    z_lo, z_hi = sorted((p1[2] - base_z, p2[2] - base_z))
    if z_hi - z_lo < 0.5 * floor_height:
        f0, f1 = 1, floor_count
    else:
        f0 = int(round(z_lo / floor_height)) + 1
        f1 = int(round(z_hi / floor_height))
        f0 = max(1, min(floor_count, f0))
        f1 = max(f0, min(floor_count, f1))
    return {"s0": round(s0, 2), "s1": round(s1, 2), "f0": f0, "f1": f1}


class CutoutsPanel(QtWidgets.QWidget):
    changed = QtCore.Signal()
    pick_toggled = QtCore.Signal(bool)
    row_selected = QtCore.Signal(int)

    COLS = ("Desde (m)", "Hasta (m)", "Planta desde", "Planta hasta")

    def __init__(self, parent=None):
        super().__init__(parent)
        self._floor_count = 4
        self._loading = False
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(style.hint(
            "Quita un trozo del andamio (una ventana, un portal, un tejado más bajo…). "
            "Se ajusta a vanos y plantas enteros y el programa lo deja montable: postes "
            "cortados donde acaba el andamio, barandillas en los bordes abiertos y, si "
            "quitas la parte de abajo, una <b>viga puente</b> que sostiene lo de encima."))
        row = QtWidgets.QHBoxLayout()
        self.btn_pick = style.primary(QtWidgets.QPushButton("✚  Marcar en el visor"))
        self.btn_pick.setCheckable(True)
        self.btn_pick.setToolTip("Haz clic en dos esquinas opuestas del hueco, sobre el andamio.")
        self.btn_pick.toggled.connect(self._on_pick)
        row.addWidget(self.btn_pick, 1)
        b_add = QtWidgets.QPushButton("Añadir a mano")
        b_add.clicked.connect(self._add_manual)
        row.addWidget(b_add)
        self.btn_del = QtWidgets.QPushButton("Quitar")
        self.btn_del.clicked.connect(self._remove)
        row.addWidget(self.btn_del)
        lay.addLayout(row)

        self.table = QtWidgets.QTableWidget(0, len(self.COLS))
        self.table.setHorizontalHeaderLabels(self.COLS)
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setSectionResizeMode(QtWidgets.QHeaderView.Stretch)
        self.table.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QtWidgets.QAbstractItemView.SingleSelection)
        self.table.setMaximumHeight(130)
        self.table.itemChanged.connect(self._on_item_changed)
        self.table.currentCellChanged.connect(lambda r, *_: self.row_selected.emit(r))
        lay.addWidget(self.table)
        self.table.hide()

        self.warn = QtWidgets.QLabel()
        self.warn.setWordWrap(True)
        self.warn.setTextFormat(QtCore.Qt.RichText)
        self.warn.setObjectName("staleBanner")
        self.warn.setContentsMargins(8, 6, 8, 6)
        self.warn.hide()
        lay.addWidget(self.warn)

    # -------------------------------------------------------------- datos
    def set_floor_count(self, n: int):
        self._floor_count = max(1, int(n))

    def cutouts(self) -> List[dict]:
        out = []
        for r in range(self.table.rowCount()):
            try:
                vals = [self.table.item(r, c).text().replace(",", ".") for c in range(4)]
                out.append({"s0": float(vals[0]), "s1": float(vals[1]),
                            "f0": int(float(vals[2])), "f1": int(float(vals[3]))})
            except (AttributeError, ValueError):
                continue
        return out

    def set_cutouts(self, cuts: Optional[List[dict]]):
        self._loading = True
        self.table.setRowCount(0)
        for c in cuts or []:
            self._append(c)
        self._loading = False
        self.table.setVisible(self.table.rowCount() > 0)

    def add_cutout(self, c: dict):
        self._append(c)
        self.table.show()
        self.table.selectRow(self.table.rowCount() - 1)
        self.changed.emit()

    def set_warnings(self, warnings: List[str]):
        if warnings:
            self.warn.setText("<br>".join(f"⚠ {w}" for w in warnings))
            self.warn.show()
        else:
            self.warn.hide()

    # ------------------------------------------------------------ interno
    def _append(self, c):
        self._loading, was = True, self._loading
        r = self.table.rowCount()
        self.table.insertRow(r)
        for col, key in enumerate(("s0", "s1", "f0", "f1")):
            v = c.get(key, 0)
            txt = f"{float(v):.2f}" if key in ("s0", "s1") else str(int(v))
            it = QtWidgets.QTableWidgetItem(txt)
            it.setTextAlignment(QtCore.Qt.AlignCenter)
            self.table.setItem(r, col, it)
        self._loading = was

    def _on_item_changed(self, _it):
        if not self._loading:
            self.changed.emit()

    def _add_manual(self):
        self.add_cutout({"s0": 0.0, "s1": 3.0, "f0": 1, "f1": self._floor_count})

    def _remove(self):
        r = self.table.currentRow()
        if r < 0:
            r = self.table.rowCount() - 1
        if r >= 0:
            self.table.removeRow(r)
            self.table.setVisible(self.table.rowCount() > 0)
            self.changed.emit()

    def _on_pick(self, on):
        self.btn_pick.setText("■  Cancelar marcado" if on else "✚  Marcar en el visor")
        self.pick_toggled.emit(on)
