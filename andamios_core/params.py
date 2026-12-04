"""Parámetros del generador de andamios (independientes de Blender).

`ScaffoldParams` reúne todo lo que necesita `generate_scaffold`. Los nombres
coinciden con las propiedades del add-on (`scene.andamios_props`) para que el
adaptador de Blender sea una copia directa, y los valores por defecto son los
mismos que los del panel.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field, fields
from typing import List


@dataclass
class ScaffoldParams:
    # Dimensiones
    floor_count: int = 2
    floor_height: float = 2.0
    scaffold_depth: float = 0.732
    section_length: float = 2.5
    bay_length_catalog: str = "GENERIC"      # GENERIC | LAYHER | UNIFORM
    base_z: float = 0.0
    closed_loop: bool = False
    use_terrain_z: bool = False
    jack_height: float = 0.0
    # Postes y rosetas
    add_rosettes: bool = True
    rosette_pitch: float = 0.5
    pole_segment_length: float = 0.0
    pole_length_catalog: str = "UNIFORM"     # UNIFORM | GENERIC | LAYHER
    # Anclajes
    add_ties: bool = False
    tie_every_bays: int = 4
    tie_every_floors: int = 2
    tie_length: float = 0.5
    # Plataformas
    add_decks: bool = True
    add_corner_planks: bool = True
    deck_planks_count: int = 3
    deck_plank_width: float = 0.32
    deck_material_pref: str = "STEEL"        # ANY | STEEL | ALUMINUM | ALU_LVL
    # Barandillas y arriostramiento
    guardrails: bool = True
    add_braces: bool = True
    brace_pattern: str = "FRONT"             # FRONT | BACK | BOTH | ALT
    brace_subdivision: str = "NONE"          # NONE | HALF | QUARTER
    add_horizontal_braces: bool = False
    h_brace_every_floors: int = 2
    h_brace_every_bays: int = 4
    # Escaleras y trampillas
    add_ladders: bool = True
    ladder_every: int = 3
    use_manual_ladders: bool = False
    ladder_positions: List[float] = field(default_factory=list)  # 0..1 a lo largo del recorrido
    ladder_length: float = 2.5
    ladder_width: float = 0.42
    lid_open_deg: float = 85.0
    # Recortes (huecos) — lista de dicts {"s0", "s1", "f0", "f1"}:
    #   s0, s1: tramo a lo largo del recorrido (m desde el primer punto);
    #   f0, f1: plantas que se quitan (1 = la más baja), ambas incluidas.
    # El generador lo ajusta a vanos y plantas completos (ver generator._cutout_cells).
    cutouts: List[dict] = field(default_factory=list)

    @classmethod
    def field_names(cls):
        return [f.name for f in fields(cls)]

    @classmethod
    def from_dict(cls, data: dict) -> "ScaffoldParams":
        names = set(cls.field_names())
        return cls(**{k: v for k, v in data.items() if k in names})

    @classmethod
    def from_object(cls, obj) -> "ScaffoldParams":
        """Copia los atributos de mismo nombre de `obj` (p. ej. las props de
        Blender). Los que falten conservan el valor por defecto."""
        kw = {}
        for name in cls.field_names():
            if name in ("ladder_positions", "cutouts"):
                continue
            if hasattr(obj, name):
                kw[name] = getattr(obj, name)
        return cls(**kw)

    def to_dict(self) -> dict:
        return asdict(self)
