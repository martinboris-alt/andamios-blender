"""Núcleo de Andamios: generador geométrico y catálogo, sin dependencias de
Blender ni de Qt.

Uso típico::

    from andamios_core import ScaffoldParams, generate_parts
    parts, stats = generate_parts([(0, 0, 0), (8, 0, 0)], ScaffoldParams())
"""

from .catalog import RINGLOCK_DECK_CATALOG  # noqa: F401
from .generator import generate_scaffold  # noqa: F401
from .params import ScaffoldParams  # noqa: F401
from .parts import (  # noqa: F401
    CATEGORY_COLORS, COLLECTIONS, ROOT_COLLECTION, Builder, Part, PartsBuilder,
)
from .vec import Vector  # noqa: F401

__version__ = "0.8.0.dev0"


def generate_parts(points, params=None):
    """Genera el andamio y devuelve `(parts, stats)`."""
    if params is None:
        params = ScaffoldParams()
    builder = PartsBuilder()
    stats = generate_scaffold(points, params, builder)
    return builder.parts, stats
