from typing import Dict, Any, Optional
from app.calculations.risk_levels import classify_risk
from app.calculations.likert import likert_frequency_0_3
from app.calculations.rounding import transformar, round1

GROUP_A_ITEMS = {1, 2, 3, 9, 13, 14, 15, 23, 24}
GROUP_B_ITEMS = {4, 5, 6, 10, 11, 16, 17, 18, 19, 25, 26, 27, 28}
GROUP_C_ITEMS = {7, 8, 12, 20, 21, 22, 29, 30, 31}

BAREMOS_ESTRES_GRUPO1 = [
    (0.0, 7.8, "Muy bajo"),
    (7.9, 12.6, "Bajo"),
    (12.7, 17.7, "Medio"),
    (17.8, 25.0, "Alto"),
    (25.1, 100.0, "Muy alto")
]

BAREMOS_ESTRES_GRUPO2 = [
    (0.0, 6.5, "Muy bajo"),
    (6.6, 11.8, "Bajo"),
    (11.9, 17.0, "Medio"),
    (17.1, 23.4, "Alto"),
    (23.5, 100.0, "Muy alto")
]

def score_item_estres(q_num: int, val_str) -> Optional[float]:
    """Puntaje 0-9 / 0-6 / 0-3 según el grupo del ítem (Tabla 4). None si falta o no es válido."""
    raw = likert_frequency_0_3(val_str)
    if raw is None:
        return None
    if q_num in GROUP_A_ITEMS:      # Siempre 9, Casi siempre 6, A veces 3, Nunca 0
        return float(raw * 3)
    if q_num in GROUP_B_ITEMS:      # 6, 4, 2, 0
        return float(raw * 2)
    return float(raw)               # Grupo C: 3, 2, 1, 0


def calculate_estres(answers_map: Dict[int, str], grupo_ocupacional: int = 1) -> Dict[str, Any]:
    """
    Puntaje de Estrés con promedios ponderados por bloque:
      a = promedio(1..8)*4, b = promedio(9..12)*3, c = promedio(13..22)*2, d = promedio(23..31)*1
      Bruto = a+b+c+d ; Transformado = Bruto / 61.16 * 100
    Requiere los 31 ítems respondidos; si falta alguno el puntaje no se calcula (None).
    """
    scores = {q: score_item_estres(q, answers_map.get(q)) for q in range(1, 32)}
    if any(v is None for v in scores.values()):
        return {"total": {"puntaje_bruto": None, "puntaje_transformado": None, "nivel_riesgo": None}}

    def promedio(a: int, b: int) -> float:
        vals = [scores[i] for i in range(a, b + 1)]
        return sum(vals) / len(vals)

    raw_total = promedio(1, 8) * 4.0 + promedio(9, 12) * 3.0 + promedio(13, 22) * 2.0 + promedio(23, 31) * 1.0
    trans_total = transformar(raw_total, 61.16)
    baremos = BAREMOS_ESTRES_GRUPO1 if grupo_ocupacional == 1 else BAREMOS_ESTRES_GRUPO2
    return {
        "total": {
            "puntaje_bruto": round(raw_total, 2),
            "puntaje_transformado": trans_total,
            "nivel_riesgo": classify_risk(trans_total, baremos),
        }
    }
