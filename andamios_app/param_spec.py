"""Descripción de los parámetros para construir los formularios de la app.

Los nombres son los campos de `andamios_core.ScaffoldParams` (y de las props del
add-on) o las opciones de cálculo de `calc.standalone`. Cada campo lleva una
ayuda corta (se muestra como texto emergente) y, si procede, la condición que
lo activa (`when`): p. ej. la longitud de tramo sólo cuenta con el catálogo
"Uniforme".

Cada sección: (título, campos, avanzada). Las secciones avanzadas aparecen
plegadas.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional, Tuple


@dataclass(frozen=True)
class Field:
    name: str
    label: str
    kind: str                 # "int" | "float" | "bool" | "enum"
    opts: Any = None          # int: (min, max); float: (min, max, paso, decimales); enum: [(valor, texto)]
    help: str = ""
    suffix: str = ""          # unidad mostrada en la casilla (" m", " °")
    when: Optional[Tuple[str, Any]] = None   # (campo, valor) que lo activa


def F(name, label, kind, opts=None, help="", suffix="", when=None):  # noqa: A002
    return Field(name, label, kind, opts, help, suffix, when)


# --------------------------------------------------------------------- paso 2
PATH_GROUPS = [
    ("Opciones del recorrido", [
        F("closed_loop", "Recorrido cerrado (rodea el edificio)", "bool",
          help="Une el último punto con el primero: andamio perimetral alrededor de todo el edificio."),
        F("use_terrain_z", "Terreno irregular (usa la Z de cada punto)", "bool",
          help="Cada poste apoya a la cota Z de su punto; si no, todos apoyan a la cota base."),
    ], False),
]

# --------------------------------------------------------------------- paso 3
SCAFFOLD_GROUPS = [
    ("Tamaño", [
        F("floor_count", "Plantas de trabajo", "int", (1, 30),
          help="Número de niveles con plataforma."),
        F("floor_height", "Altura entre plantas", "float", (1.0, 4.0, 0.05, 2), suffix=" m",
          help="Distancia vertical entre plataformas (habitual: 2,00 m)."),
        F("scaffold_depth", "Ancho del andamio", "float", (0.3, 2.0, 0.01, 3), suffix=" m",
          help="Distancia entre la fila de postes de fachada y la exterior (habitual: 0,73 m)."),
        F("bay_length_catalog", "Largo de los vanos", "enum", [
            ("GENERIC", "Medidas estándar (1,0 … 3,0 m)"),
            ("LAYHER", "Layher Allround (0,73 … 3,07 m)"),
            ("UNIFORM", "Todos iguales (indica el largo)"),
        ], help="Cómo se reparte cada tramo recto en vanos: con las medidas comerciales o "
                "en vanos iguales."),
        F("section_length", "Largo de vano", "float", (0.5, 4.0, 0.05, 2), suffix=" m",
          when=("bay_length_catalog", "UNIFORM"),
          help="Largo objetivo de cada vano cuando todos son iguales."),
    ], False),
    ("Qué incluir", [
        F("add_decks", "Plataformas", "bool", help="Bandejas metálicas en cada planta."),
        F("guardrails", "Barandillas y rodapiés", "bool",
          help="Protección perimetral en el lado exterior (EN 12811)."),
        F("add_braces", "Cruces de arriostramiento", "bool",
          help="Diagonales verticales que rigidizan el andamio frente a cargas horizontales."),
        F("add_ties", "Anclajes a fachada", "bool",
          help="Amarres del andamio al edificio; necesarios en andamios altos o con viento."),
        F("add_ladders", "Escaleras con trampilla", "bool",
          help="Acceso entre plantas por escalera interior con trampilla."),
    ], False),
    ("Postes y base", [
        F("jack_height", "Husillo de base", "float", (0.0, 1.0, 0.01, 2), suffix=" m",
          help="Altura del husillo regulable bajo cada poste (0 = sin husillo)."),
        F("base_z", "Cota del suelo", "float", (-1000.0, 1000.0, 0.05, 3), suffix=" m",
          help="Z donde apoyan los postes (si no se usa terreno irregular)."),
        F("pole_length_catalog", "Tramos de poste", "enum", [
            ("UNIFORM", "Longitud fija"),
            ("GENERIC", "Medidas estándar (0,5 … 3,0 m)"),
            ("LAYHER", "Layher Allround (0,5 … 4,0 m)"),
        ], help="Cómo se trocea cada poste en piezas comerciales."),
        F("pole_segment_length", "Longitud de cada tramo", "float", (0.0, 6.0, 0.5, 2), suffix=" m",
          when=("pole_length_catalog", "UNIFORM"),
          help="0 = poste de una sola pieza."),
        F("add_rosettes", "Rosetas", "bool", help="Discos de unión (multidireccional) en los postes."),
        F("rosette_pitch", "Rosetas cada", "float", (0.1, 2.0, 0.05, 2), suffix=" m",
          when=("add_rosettes", True)),
    ], True),
    ("Plataformas", [
        F("add_corner_planks", "Plataforma en las esquinas", "bool", when=("add_decks", True)),
        F("deck_planks_count", "Bandejas por vano", "int", (1, 6), when=("add_decks", True)),
        F("deck_plank_width", "Ancho de bandeja", "float", (0.15, 0.7, 0.01, 2), suffix=" m",
          when=("add_decks", True)),
        F("deck_material_pref", "Material de bandeja", "enum", [
            ("STEEL", "Acero"), ("ALUMINUM", "Aluminio"), ("ALU_LVL", "Aluminio + LVL"), ("ANY", "Cualquiera"),
        ], when=("add_decks", True)),
    ], True),
    ("Cruces", [
        F("brace_pattern", "Dónde", "enum", [
            ("FRONT", "Sólo cara exterior"), ("BACK", "Sólo cara de fachada"),
            ("BOTH", "Ambas caras"), ("ALT", "Alternadas"),
        ], when=("add_braces", True)),
        F("brace_subdivision", "Forma", "enum", [
            ("NONE", "Cruz completa"), ("HALF", "Zigzag a ½ altura"), ("QUARTER", "Zigzag a ¼ altura"),
        ], when=("add_braces", True)),
        F("add_horizontal_braces", "Diagonales en planta", "bool",
          help="Diagonales horizontales bajo las plataformas."),
        F("h_brace_every_floors", "…cada N plantas", "int", (1, 20), when=("add_horizontal_braces", True)),
        F("h_brace_every_bays", "…cada N vanos", "int", (1, 20), when=("add_horizontal_braces", True)),
    ], True),
    ("Anclajes", [
        F("tie_every_bays", "Un anclaje cada N vanos", "int", (1, 20), when=("add_ties", True)),
        F("tie_every_floors", "…y cada N plantas", "int", (1, 20), when=("add_ties", True)),
        F("tie_length", "Distancia a la fachada", "float", (0.05, 3.0, 0.05, 2), suffix=" m",
          when=("add_ties", True), help="Largo del anclaje desde el poste hasta la pared."),
    ], True),
    ("Escaleras", [
        F("ladder_every", "Una escalera cada N vanos", "int", (1, 50), when=("add_ladders", True)),
        F("ladder_length", "Largo de escalera", "float", (1.5, 5.0, 0.05, 2), suffix=" m",
          when=("add_ladders", True)),
        F("ladder_width", "Ancho de escalera", "float", (0.3, 0.8, 0.01, 2), suffix=" m",
          when=("add_ladders", True)),
        F("lid_open_deg", "Apertura de la trampilla", "float", (0.0, 120.0, 5.0, 0), suffix=" °",
          when=("add_ladders", True)),
    ], True),
]

# --------------------------------------------------------------------- paso 4
CALC_GROUPS = [
    ("Uso y entorno", [
        F("service_class", "Uso del andamio", "enum", [
            ("Q1", "Clase 1 · 0,75 kN/m² · inspección"),
            ("Q2", "Clase 2 · 1,50 kN/m² · trabajos ligeros"),
            ("Q3", "Clase 3 · 2,00 kN/m² · fachada (habitual)"),
            ("Q4", "Clase 4 · 3,00 kN/m² · albañilería"),
            ("Q5", "Clase 5 · 4,50 kN/m² · acopio de material"),
            ("Q6", "Clase 6 · 6,00 kN/m² · acopio pesado"),
        ], help="Carga de uso sobre las plataformas según EN 12811-1."),
        F("apply_wind", "Considerar viento", "bool", help="Viento según EN 1991-1-4 (España)."),
        F("wind_zone", "Zona eólica", "enum", [
            ("A", "Zona A · 26 m/s"), ("B", "Zona B · 27 m/s"), ("C", "Zona C · 29 m/s")],
          when=("apply_wind", True), help="Mapa de zonas del CTE DB SE-AE."),
        F("wind_terrain", "Entorno", "enum", [
            ("0", "Mar o costa"), ("I", "Lagos o llano sin obstáculos"),
            ("II", "Campo con pocos obstáculos"), ("III", "Zona suburbana o industrial"),
            ("IV", "Zona urbana densa"),
        ], when=("apply_wind", True)),
    ], False),
    ("Opciones de cálculo", [
        F("apply_service", "Aplicar carga de uso", "bool"),
        F("deck_width", "Ancho cargado por plataforma", "float", (0.2, 2.0, 0.01, 2), suffix=" m",
          when=("apply_service", True)),
        F("apply_imperfections", "Tolerancias de montaje (imperfecciones)", "bool"),
        F("apply_guardrail", "Empuje en barandilla (EN 12811 §7.2)", "bool"),
        F("combo", "Combinación", "enum", [
            ("ULS_LeadL", "Resistencia · uso dominante"), ("ULS_LeadW", "Resistencia · viento dominante"),
            ("ULS_Uplift", "Resistencia · succión / vuelco"), ("SLS_char_L", "Deformación · característica"),
            ("SLS_freq_L", "Deformación · frecuente"), ("SLS_quasi", "Deformación · casi permanente"),
        ], help="ELU (resistencia) o ELS (deformación)."),
    ], True),
]

# Compatibilidad: lista plana de los campos de cálculo
CALC_FIELDS = [f for _t, fields, _a in CALC_GROUPS for f in fields]
