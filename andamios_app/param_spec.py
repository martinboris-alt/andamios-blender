"""Descripción de los parámetros para construir los formularios de la app.

Cada entrada: (nombre, etiqueta, tipo, opciones). Los nombres son los campos de
`andamios_core.ScaffoldParams` (y de las props del add-on); las etiquetas, las
mismas que en el panel de Blender.
"""

from __future__ import annotations

# tipo: "int" (min, max) | "float" (min, max, paso, decimales) | "bool" | "enum" [(valor, texto)]
SCAFFOLD_GROUPS = [
    ("Dimensiones", [
        ("floor_count", "Nº de plantas", "int", (1, 30)),
        ("floor_height", "Altura por planta (m)", "float", (1.0, 4.0, 0.05, 2)),
        ("scaffold_depth", "Profundidad (m)", "float", (0.3, 2.0, 0.01, 3)),
        ("bay_length_catalog", "Catálogo de longitudes", "enum", [
            ("GENERIC", "Genérico (1,0 / 1,5 / … / 3,0 m)"),
            ("LAYHER", "Layher Allround (0,73 … 3,07 m)"),
            ("UNIFORM", "Uniforme (divide cada tramo)"),
        ]),
        ("section_length", "Longitud de tramo (m) [uniforme]", "float", (0.5, 4.0, 0.05, 2)),
        ("base_z", "Z base (m)", "float", (-1000.0, 1000.0, 0.05, 3)),
        ("closed_loop", "Trayectoria cerrada", "bool", None),
        ("use_terrain_z", "Terreno irregular (usa la Z de cada punto)", "bool", None),
        ("jack_height", "Husillo de base (m)", "float", (0.0, 1.0, 0.01, 2)),
    ]),
    ("Postes y rosetas", [
        ("pole_length_catalog", "Catálogo postes", "enum", [
            ("UNIFORM", "Uniforme (longitud fija)"),
            ("GENERIC", "Genérico (0,5 … 3,0 m)"),
            ("LAYHER", "Layher Allround (0,5 … 4,0 m)"),
        ]),
        ("pole_segment_length", "Longitud poste (m) [uniforme, 0 = entero]", "float", (0.0, 6.0, 0.5, 2)),
        ("add_rosettes", "Rosetas (acoples)", "bool", None),
        ("rosette_pitch", "Rosetas cada (m)", "float", (0.1, 2.0, 0.05, 2)),
    ]),
    ("Plataformas", [
        ("add_decks", "Plataformas", "bool", None),
        ("add_corner_planks", "Plataforma de esquina", "bool", None),
        ("deck_planks_count", "Bandejas por vano", "int", (1, 6)),
        ("deck_plank_width", "Ancho bandeja (m)", "float", (0.15, 0.7, 0.01, 2)),
        ("deck_material_pref", "Material bandeja", "enum", [
            ("STEEL", "Acero"), ("ALUMINUM", "Aluminio"), ("ALU_LVL", "Alu + LVL"), ("ANY", "Cualquiera"),
        ]),
    ]),
    ("Protección y arriostramiento", [
        ("guardrails", "Barandillas + rodapié", "bool", None),
        ("add_braces", "Cruces (diagonales)", "bool", None),
        ("brace_pattern", "Patrón cruces", "enum", [
            ("FRONT", "Solo frontal"), ("BACK", "Solo posterior"),
            ("BOTH", "Ambas caras"), ("ALT", "Alternadas"),
        ]),
        ("brace_subdivision", "Subdivisión cruces", "enum", [
            ("NONE", "Cruz completa"), ("HALF", "½ altura (zigzag)"), ("QUARTER", "¼ altura (zigzag fino)"),
        ]),
        ("add_horizontal_braces", "Diagonales horizontales (plano)", "bool", None),
        ("h_brace_every_floors", "Diag. horiz. cada N plantas", "int", (1, 20)),
        ("h_brace_every_bays", "Diag. horiz. cada M vanos", "int", (1, 20)),
    ]),
    ("Anclajes a fachada", [
        ("add_ties", "Anclajes a fachada", "bool", None),
        ("tie_every_bays", "Anclaje cada N vanos", "int", (1, 20)),
        ("tie_every_floors", "Anclaje cada M plantas", "int", (1, 20)),
        ("tie_length", "Longitud anclaje (m)", "float", (0.05, 3.0, 0.05, 2)),
    ]),
    ("Escaleras y trampillas", [
        ("add_ladders", "Escaleras", "bool", None),
        ("ladder_every", "Escalera cada N vanos", "int", (1, 50)),
        ("ladder_length", "Longitud de escalera (m)", "float", (1.5, 5.0, 0.05, 2)),
        ("ladder_width", "Anchura escalera (m)", "float", (0.3, 0.8, 0.01, 2)),
        ("lid_open_deg", "Apertura tapa (°)", "float", (0.0, 120.0, 5.0, 0)),
    ]),
]

CALC_FIELDS = [
    ("apply_service", "Carga de servicio", "bool", None),
    ("service_class", "Tipo de uso (clase EN 12811)", "enum", [
        ("Q1", "Clase 1 · 0,75 kN/m² (inspección)"),
        ("Q2", "Clase 2 · 1,50 kN/m²"),
        ("Q3", "Clase 3 · 2,00 kN/m² (fachada)"),
        ("Q4", "Clase 4 · 3,00 kN/m²"),
        ("Q5", "Clase 5 · 4,50 kN/m²"),
        ("Q6", "Clase 6 · 6,00 kN/m²"),
    ]),
    ("deck_width", "Ancho de tablón (m)", "float", (0.2, 2.0, 0.01, 2)),
    ("apply_wind", "Viento (EN 1991-1-4)", "bool", None),
    ("wind_zone", "Zona del viento", "enum", [("A", "Zona A · 26 m/s"), ("B", "Zona B · 27 m/s"), ("C", "Zona C · 29 m/s")]),
    ("wind_terrain", "Tipo de entorno", "enum", [
        ("0", "0 · Mar / costa"), ("I", "I · Lagos, llano sin obstáculos"),
        ("II", "II · Campo con pocos obstáculos"), ("III", "III · Zona suburbana / industrial"),
        ("IV", "IV · Zona urbana densa"),
    ]),
    ("apply_imperfections", "Tolerancias de montaje (imperfecciones)", "bool", None),
    ("apply_guardrail", "Carga en barandilla (EN 12811 §7.2)", "bool", None),
    ("combo", "Combinación", "enum", [
        ("ULS_LeadL", "ELU · uso dominante"), ("ULS_LeadW", "ELU · viento dominante"),
        ("ULS_Uplift", "ELU · succión / vuelco"), ("SLS_char_L", "ELS · característica"),
        ("SLS_freq_L", "ELS · frecuente"), ("SLS_quasi", "ELS · casi permanente"),
    ]),
]
