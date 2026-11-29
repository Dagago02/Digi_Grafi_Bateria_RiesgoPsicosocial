from decimal import Decimal, ROUND_HALF_UP
from typing import Optional


def round1(value: Optional[float]) -> Optional[float]:
    """
    Redondeo estándar (half-up) a un decimal, como exige el manual:
    "si la segunda cifra decimal es >= 5, sube" (baremos_y_formulas_transformacion.md, sección 0, paso 3).

    Python round() usa redondeo bancario (round(6.25, 1) == 6.2); aquí 6.25 -> 6.3.
    Se usa repr() para partir del decimal más corto que representa al float.
    """
    if value is None:
        return None
    return float(Decimal(repr(float(value))).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))


def transformar(raw: float, factor: float) -> float:
    """Puntaje transformado = (bruto / factor) * 100, redondeado half-up a 1 decimal."""
    return round1(raw / factor * 100.0)
