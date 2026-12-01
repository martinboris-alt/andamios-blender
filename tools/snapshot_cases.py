"""Casos de prueba compartidos para las instantáneas del generador.

Cada caso define los puntos de la trayectoria, los parámetros (nombres de las
propiedades del add-on) y, opcionalmente, posiciones de escaleras manuales.
Lo usan `tools/blender_snapshot.py` (dentro de Blender) y los tests del
núcleo (`andamios_core/tests`).
"""

CASES = {
    "recto_default": {
        "points": [(0.0, 0.0, 0.0), (8.0, 0.0, 0.0)],
        "params": {},
    },
    "l_layher_3p": {
        "points": [(0.0, 0.0, 0.0), (6.0, 0.0, 0.0), (6.0, 4.0, 0.0)],
        "params": {
            "floor_count": 3,
            "bay_length_catalog": "LAYHER",
            "brace_pattern": "BOTH",
            "brace_subdivision": "HALF",
            "add_ties": True,
            "add_horizontal_braces": True,
            "add_rosettes": True,
            "scaffold_depth": 1.09,
        },
    },
    "u_cerrado_uniforme": {
        "points": [(0.0, 0.0, 0.0), (5.0, 0.0, 0.0), (5.0, 4.0, 0.0), (0.0, 4.0, 0.0)],
        "params": {
            "closed_loop": True,
            "bay_length_catalog": "UNIFORM",
            "section_length": 2.0,
            "brace_pattern": "ALT",
            "brace_subdivision": "QUARTER",
            "ladder_every": 2,
            "base_z": 0.5,
        },
    },
    "terreno_manual": {
        "points": [(0.0, 0.0, 0.0), (5.0, 0.0, 0.3), (9.0, 1.0, 0.6)],
        "params": {
            "use_terrain_z": True,
            "jack_height": 0.4,
            "pole_length_catalog": "LAYHER",
            "deck_material_pref": "ALUMINUM",
            "use_manual_ladders": True,
            "floor_count": 4,
            "floor_height": 2.0,
            "add_ties": True,
            "tie_every_bays": 2,
            "tie_every_floors": 2,
        },
        "ladder_positions": [0.2, 0.8],
    },
    "minimo": {
        "points": [(0.0, 0.0, 0.0), (3.0, 0.0, 0.0)],
        "params": {
            "add_decks": False,
            "guardrails": False,
            "add_braces": False,
            "add_ladders": False,
            "floor_count": 1,
        },
    },
}
