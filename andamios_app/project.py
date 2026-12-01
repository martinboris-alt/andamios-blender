"""Proyecto de Andamios (`.andamio`, JSON).

Guarda la trayectoria, los parámetros del andamio, las opciones de cálculo y
las geometrías importadas (por ruta, relativa al proyecto si es posible).
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from typing import List, Tuple

from andamios_core import ScaffoldParams

FORMAT = "andamios-project"
VERSION = 1


@dataclass
class ImportRef:
    path: str
    units: str = "auto"
    visible: bool = True


@dataclass
class Project:
    points: List[Tuple[float, float, float]] = field(default_factory=list)
    params: ScaffoldParams = field(default_factory=ScaffoldParams)
    calc_options: dict = field(default_factory=dict)
    imports: List[ImportRef] = field(default_factory=list)
    name: str = "Andamio multidireccional"
    path: str = ""

    def to_dict(self) -> dict:
        base = os.path.dirname(self.path) if self.path else ""

        def rel(p):
            if base:
                try:
                    return os.path.relpath(p, base)
                except ValueError:  # otra unidad en Windows
                    return p
            return p
        return {
            "format": FORMAT,
            "version": VERSION,
            "name": self.name,
            "points": [list(map(float, p)) for p in self.points],
            "params": self.params.to_dict(),
            "calc_options": dict(self.calc_options),
            "imports": [{"path": rel(i.path), "units": i.units, "visible": i.visible}
                        for i in self.imports],
        }

    @classmethod
    def from_dict(cls, d: dict, path: str = "") -> "Project":
        if d.get("format") != FORMAT:
            raise ValueError("No es un proyecto de Andamios.")
        base = os.path.dirname(path) if path else ""

        def absp(p):
            return p if os.path.isabs(p) or not base else os.path.normpath(os.path.join(base, p))
        return cls(
            points=[tuple(map(float, p)) for p in d.get("points", [])],
            params=ScaffoldParams.from_dict(d.get("params", {})),
            calc_options=dict(d.get("calc_options", {})),
            imports=[ImportRef(absp(i["path"]), i.get("units", "auto"), i.get("visible", True))
                     for i in d.get("imports", [])],
            name=d.get("name", "Andamio multidireccional"),
            path=path,
        )

    def save(self, path: str) -> None:
        self.path = path
        with open(path, "w", encoding="utf-8") as f:
            json.dump(self.to_dict(), f, indent=2, ensure_ascii=False)

    @classmethod
    def load(cls, path: str) -> "Project":
        with open(path, encoding="utf-8") as f:
            return cls.from_dict(json.load(f), path)
