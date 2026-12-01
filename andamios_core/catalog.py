"""Catálogo del sistema Ringlock europeo (Layher Allround y compatibles).

Constantes del sistema, catálogo de bandejas y catálogos de longitudes de vano y
de poste. Python puro: lo usan el núcleo geométrico, el add-on de Blender y la
aplicación de escritorio.
"""

from __future__ import annotations

TUBE_DIAM = 0.0489  # 48.3 mm typical scaffold tube (EN 39 / EN 12810 nominal: 48.3 mm)
PLANK_THICKNESS = 0.04
PLANK_WIDTH = 0.32
TOEBOARD_HEIGHT = 0.15

# ===========================================================================
# Sistema Ringlock europeo — constantes (EN 12810 / EN 12811 / EN 39)
# ---------------------------------------------------------------------------
# Conjunto de constantes que definen el sistema multidireccional Ringlock europeo,
# compatible de facto con Layher Allround, PERI UP Flex/Rosett, ULMA BRIO y Doka
# Ringlock. Estos valores son los que tipifica EN 12810/EN 12811 para los andamios
# de fachada con componentes prefabricados.
# ===========================================================================

SYSTEM_FAMILY = "Ringlock_EU"
LONGITUDINAL_MODULES = (0.73, 1.09, 1.57, 2.07, 2.57, 3.07)   # luces estándar en m
ROSETTE_PITCH_M = 0.50                                         # separación rosetas
SYSTEM_WIDTHS = (0.73, 1.09)                                   # anchuras de andamio
TUBE_OUTER_DIAMETER = 0.0483                                   # m, Ø48,3 mm nominal
TUBE_WALL_THICKNESS = 0.0032                                   # m, 3,2 mm
DECK_WIDTHS = (0.32, 0.61)                                     # anchuras estándar bandeja
COMPATIBLE_BRANDS = (
    "Layher_Allround", "PERI_UP", "ULMA_BRIO", "Doka_Ringlock", "Generic_Ringlock_EU",
)
APPLICABLE_STANDARDS = (
    "EN 12810-1", "EN 12810-2", "EN 12811-1", "EN 12811-2", "EN 12811-3",
)
LOAD_CLASS_QK = {1: 0.75, 2: 1.50, 3: 2.00, 4: 3.00, 5: 4.50, 6: 6.00}  # kN/m²
DECK_GAP_MAX_MM = 25.0                                         # EN 12811-1


# ---------------------------------------------------------------------------
# Catálogo de bandejas Ringlock europeo (5 referencias precargadas)
# ---------------------------------------------------------------------------
# Valores estructurales (MRd, VRd, EI) son CONSERVADORES calculados desde la sección
# y la fy del material — no provienen de catálogo de fabricante específico. Marcado
# `is_estimated=True` para que el informe estructural lo señale. Cuando dispongamos
# de DoP / certificados Layher/PERI/ULMA, sustituir los valores aquí.
# ---------------------------------------------------------------------------

def _ringlock_deck(id_code, display_name, manufacturer, length, width, mass_kg,
                   construction, load_class, MRd, VRd, EI, functional="standard",
                   slip="R10", surface="perforated_antislip", is_estimated=True):
    return {
        "id_code": id_code,
        "display_name": display_name,
        "manufacturer": manufacturer,
        "system_family": SYSTEM_FAMILY,
        "system_compatibility": SYSTEM_FAMILY,
        "nominal_length": length,
        "deck_width": width,
        "total_width": width + 0.020,           # +20 mm por ganchos laterales
        "profile_height": 0.060 if "steel" in construction else 0.050,
        "hook_pitch": length,
        "hook_type": "claw_hinged",
        "construction_type": construction,
        "self_weight_kg": mass_kg,
        "weight_per_m2": mass_kg / max(0.01, length * width),
        "horizontal_projected_area": length * width,
        "vertical_projected_area": length * (0.060 if "steel" in construction else 0.050),
        "load_class": load_class,
        "qk_uniform_kN_m2": LOAD_CLASS_QK.get(load_class, 1.5),
        "F1_concentrated_kN": 1.5,
        "F2_concentrated_kN": 1.0,
        "MRd_kNm": MRd,
        "VRd_kN": VRd,
        "EI_kNm2": EI,
        "delta_admissible_ratio": 1.0 / 100.0,
        "slip_class": slip,
        "gap_to_adjacent_max_mm": DECK_GAP_MAX_MM,
        "integrated_toeboard": False,
        "anti_uplift": True,
        "fire_class": None,
        "functional_type": functional,
        "surface_finish": surface,
        "ce_marked": True,
        "certified_standards": APPLICABLE_STANDARDS,
        "is_estimated": is_estimated,
    }


# Helper: genera todas las longitudes para un perfil dado.
def _build_catalog():
    cat = {}
    # 6.1 Acero galvanizado, 0.32 m de ancho — disponible en TODAS las longitudes
    for L in LONGITUDINAL_MODULES:
        cls = 5 if L <= 1.57 else (4 if L <= 2.57 else 3)
        kg = 8.0 * L            # 8 kg/m
        # Conservadores aproximados (sección U 50×30×1.5 mm S350GD+Z, fy=350 MPa)
        MRd = 0.85 * (350e3 * 5e-6) / 1.10                   # kN·m
        VRd = 0.85 * (350e3 / 1.732 * 1.5e-4) / 1.10         # kN
        EI = 210e6 * 8e-7                                     # kN·m² aprox
        cat[f"Deck_Steel_032_{int(L*100):03d}"] = _ringlock_deck(
            id_code=f"Deck_Steel_032_{int(L*100):03d}",
            display_name=f"Deck Steel 0.32 × {L:.2f} m (clase {cls})",
            manufacturer="Generic_Ringlock_EU",
            length=L, width=0.32, mass_kg=kg,
            construction="steel", load_class=cls,
            MRd=round(MRd, 2), VRd=round(VRd, 1), EI=round(EI, 1),
        )
    # 6.2 Acero 0.61 m (perfil doble)
    for L in LONGITUDINAL_MODULES:
        cls = 5 if L <= 1.57 else (4 if L <= 2.57 else 3)
        kg = 14.0 * L           # ≈ 14 kg/m (doble perfil)
        cat[f"Deck_Steel_061_{int(L*100):03d}"] = _ringlock_deck(
            id_code=f"Deck_Steel_061_{int(L*100):03d}",
            display_name=f"Deck Steel 0.61 × {L:.2f} m (clase {cls})",
            manufacturer="Generic_Ringlock_EU",
            length=L, width=0.61, mass_kg=kg,
            construction="steel", load_class=cls,
            MRd=round(0.85 * 350e3 * 9e-6 / 1.10, 2),
            VRd=round(0.85 * 350e3 / 1.732 * 2.5e-4 / 1.10, 1),
            EI=round(210e6 * 1.5e-6, 1),
        )
    # 6.3 Marco aluminio + tablero LVL fenólico, 0.61 m
    for L in (1.57, 2.07, 2.57, 3.07):
        cat[f"Deck_AluLVL_061_{int(L*100):03d}"] = _ringlock_deck(
            id_code=f"Deck_AluLVL_061_{int(L*100):03d}",
            display_name=f"Deck Alu+LVL 0.61 × {L:.2f} m",
            manufacturer="Generic_Ringlock_EU",
            length=L, width=0.61, mass_kg=6.0 * L,           # más ligera
            construction="alu_lvl", load_class=3,
            MRd=round(0.75 * 260e3 * 8e-6 / 1.10, 2),
            VRd=round(0.75 * 260e3 / 1.732 * 2e-4 / 1.10, 1),
            EI=round(70e6 * 2e-6, 1),
            surface="phenolic_antislip",
        )
    # 6.4 Aluminio extruido completo, 0.32 m
    for L in (1.57, 2.07, 2.57, 3.07):
        cat[f"Deck_Aluminum_032_{int(L*100):03d}"] = _ringlock_deck(
            id_code=f"Deck_Aluminum_032_{int(L*100):03d}",
            display_name=f"Deck Aluminium 0.32 × {L:.2f} m",
            manufacturer="Generic_Ringlock_EU",
            length=L, width=0.32, mass_kg=4.5 * L,
            construction="aluminum", load_class=4,
            MRd=round(0.85 * 260e3 * 5e-6 / 1.10, 2),
            VRd=round(0.85 * 260e3 / 1.732 * 1.5e-4 / 1.10, 1),
            EI=round(70e6 * 8e-7, 1),
            surface="embossed",
        )
    # 6.5 Trampilla con escalera plegable (Alu+LVL 0.61 m)
    for L in (2.57, 3.07):
        cat[f"Deck_Trapdoor_AluLVL_061_{int(L*100):03d}"] = _ringlock_deck(
            id_code=f"Deck_Trapdoor_AluLVL_061_{int(L*100):03d}",
            display_name=f"Deck Trapdoor 0.61 × {L:.2f} m",
            manufacturer="Generic_Ringlock_EU",
            length=L, width=0.61, mass_kg=11.0 * L,            # +escalera
            construction="alu_lvl", load_class=3,
            MRd=round(0.75 * 260e3 * 8e-6 / 1.10, 2),
            VRd=round(0.75 * 260e3 / 1.732 * 2e-4 / 1.10, 1),
            EI=round(70e6 * 2e-6, 1),
            functional="trapdoor_with_ladder",
            surface="phenolic_antislip",
        )
    return cat


_RINGLOCK_DECK_CATALOG = _build_catalog()


def _deck_spec(deck_id):
    """Return the deck spec dict from the catalog, or None if not found."""
    return _RINGLOCK_DECK_CATALOG.get(deck_id)


def _find_matching_deck(target_length, target_width, material_pref="ANY", tol_mm=5.0):
    """Find the catalog deck whose nominal_length and deck_width best match the target.
    Returns (deck_id, length_error_mm, width_error_mm, exact_match_bool) or (None,...,False)
    if no entry passes the material filter.

    Scoring prioritises length match (more critical for span), then width."""
    best = None
    best_score = float('inf')
    for did, spec in _RINGLOCK_DECK_CATALOG.items():
        if material_pref != 'ANY':
            ct = spec["construction_type"]
            if material_pref == 'STEEL' and not ct.startswith("steel"):
                continue
            if material_pref == 'ALUMINUM' and ct != "aluminum":
                continue
            if material_pref == 'ALU_LVL' and ct != "alu_lvl":
                continue
        len_err = abs(spec["nominal_length"] - target_length)
        width_err = abs(spec["deck_width"] - target_width)
        score = len_err * 100 + width_err * 50
        if score < best_score:
            best_score = score
            best = did
    if best is None:
        return None, None, None, False
    spec = _RINGLOCK_DECK_CATALOG[best]
    len_err_mm = (spec["nominal_length"] - target_length) * 1000.0
    w_err_mm = (spec["deck_width"] - target_width) * 1000.0
    exact = abs(len_err_mm) <= tol_mm and abs(w_err_mm) <= tol_mm
    return best, len_err_mm, w_err_mm, exact


def deck_to_fem_loads(deck_id, bay_len=None, ledger_a_id=None, ledger_b_id=None):
    """Cargas que la bandeja transmite a sus dos travesaños receptores.

    No modela la bandeja como elemento viga del FEM (sobre-discretización innecesaria):
    devuelve cargas equivalentes que el solver puede aplicar a los ledgers.
    Stub para Fase estructural — los datos están listos, falta el solver que los consuma.
    """
    spec = _deck_spec(deck_id)
    if spec is None:
        return None
    g = 9.81
    sw_total_kN = spec["self_weight_kg"] * g / 1000.0
    qk = spec["qk_uniform_kN_m2"]
    return {
        "deck_id": deck_id,
        "self_weight_total_kN": round(sw_total_kN, 3),
        "self_weight_per_ledger_kN": round(sw_total_kN * 0.5, 3),
        "qk_uniform_kN_m2": qk,
        "qk_lineal_per_ledger_kN_m": round(qk * spec["deck_width"] * 0.5, 3),
        "F1_concentrated_kN": spec["F1_concentrated_kN"],
        "F2_concentrated_kN": spec["F2_concentrated_kN"],
        "ledger_a_id": ledger_a_id,
        "ledger_b_id": ledger_b_id,
        "bay_len": bay_len if bay_len is not None else spec["nominal_length"],
    }


def deck_verify_self_bending(deck_id, span, qd_design_kN_m2):
    """Verifica la bandeja como viga biapoyada con luz `span` y carga `qd_design` kN/m².
    EN 12811-1: comprobación local del propio deck. Devuelve util por concepto y pass/fail.
    """
    spec = _deck_spec(deck_id)
    if spec is None or span <= 1e-3:
        return None
    q = qd_design_kN_m2 * spec["deck_width"]      # kN/m
    L = span
    MEd = q * L * L / 8.0                          # kN·m
    VEd = q * L * 0.5                              # kN
    EI = max(0.001, spec["EI_kNm2"])
    delta_mm = 5.0 * q * (L ** 4) / (384.0 * EI) * 1000.0
    delta_lim_mm = L * spec["delta_admissible_ratio"] * 1000.0
    util_M = MEd / max(0.001, spec["MRd_kNm"])
    util_V = VEd / max(0.001, spec["VRd_kN"])
    util_d = delta_mm / max(0.001, delta_lim_mm)
    util_max = max(util_M, util_V, util_d)
    return {
        "deck_id": deck_id,
        "span": L,
        "qd_design": qd_design_kN_m2,
        "MEd_kNm": round(MEd, 3),  "MRd_kNm": spec["MRd_kNm"],  "util_M": round(util_M, 3),
        "VEd_kN":  round(VEd,  2), "VRd_kN":  spec["VRd_kN"],   "util_V": round(util_V, 3),
        "delta_mm": round(delta_mm, 2), "delta_lim_mm": round(delta_lim_mm, 2),
        "util_delta": round(util_d, 3),
        "util_max": round(util_max, 3),
        "pass": util_max <= 1.0,
    }

_BAY_LENGTH_CATALOGS = {
    'GENERIC': [1.0, 1.5, 2.0, 2.5, 3.0],
    'LAYHER':  [0.73, 1.09, 1.40, 1.57, 1.73, 2.07, 2.57, 3.07],
}

_POLE_LENGTH_CATALOGS = {
    'GENERIC': [0.5, 1.0, 1.5, 2.0, 2.5, 3.0],
    'LAYHER':  [0.5, 1.0, 1.5, 2.0, 3.0, 4.0],
}


def _bay_lengths_for_segment(segment_length, catalog_lengths, max_leftover=0.05):
    """Find the combination of standard bay lengths that fits `segment_length` with the
    smallest possible leftover (compensation piece appended at the end if > max_leftover).

    Algorithm: dynamic programming over cm-discretised target. Reconstructs prefering the
    largest standard pieces (fewer joints, fewer pieces).
    """
    if not catalog_lengths or segment_length <= 0.01:
        return [max(0.0, segment_length)]

    target_cm = max(1, round(segment_length * 100))
    lens_cm = sorted({round(L * 100) for L in catalog_lengths if L > 0}, reverse=True)
    if not lens_cm:
        return [segment_length]

    reachable = [False] * (target_cm + 1)
    reachable[0] = True
    for i in range(target_cm + 1):
        if not reachable[i]:
            continue
        for L in lens_cm:
            j = i + L
            if j <= target_cm:
                reachable[j] = True

    best_cm = target_cm
    while best_cm > 0 and not reachable[best_cm]:
        best_cm -= 1

    pieces_cm = []
    cur = best_cm
    while cur > 0:
        for L in lens_cm:
            if L <= cur and reachable[cur - L]:
                pieces_cm.append(L)
                cur -= L
                break
        else:
            break

    pieces = [L / 100.0 for L in pieces_cm]
    leftover = segment_length - sum(pieces)
    if leftover > max_leftover:
        pieces.append(leftover)
    elif pieces and abs(leftover) > 1e-3:
        pieces[-1] += leftover
    return pieces


# Nombres públicos (sin guion bajo) para el resto de módulos.
RINGLOCK_DECK_CATALOG = _RINGLOCK_DECK_CATALOG
BAY_LENGTH_CATALOGS = _BAY_LENGTH_CATALOGS
POLE_LENGTH_CATALOGS = _POLE_LENGTH_CATALOGS
deck_spec = _deck_spec
find_matching_deck = _find_matching_deck
bay_lengths_for_segment = _bay_lengths_for_segment
