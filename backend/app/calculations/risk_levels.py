from typing import Optional

from app.calculations.rounding import round1

NO_CALCULABLE = None  # nivel de riesgo cuando la dimensión no cumple el mínimo de ítems


def classify_risk(score: Optional[float], ranges: list[tuple[float, float, str]]) -> Optional[str]:
    """
    Compara un puntaje transformado (0.0 - 100.0) contra una tabla de rangos [(min, max, nivel), ...].
    - score None (dimensión no calculable) -> None.
    - score fuera de 0..100 -> ValueError (el manual dice que indica un error de cálculo).
    """
    if score is None:
        return None
    score_rounded = round1(score)
    if score_rounded < 0.0 or score_rounded > 100.0:
        raise ValueError(f"Puntaje transformado fuera de rango (0-100): {score}")
    for min_val, max_val, level in ranges:
        if min_val <= score_rounded <= max_val:
            return level
    raise ValueError(f"El puntaje {score_rounded} no cae en ningún rango del baremo {ranges}")


RISK_INTERPRETATIONS = {
    "Sin riesgo o riesgo despreciable": "Ausencia de riesgo o riesgo tan bajo que no amerita intervención. Objeto de acciones o programas de promoción.",
    "Riesgo bajo": "No se espera relación con síntomas o respuestas de estrés significativas. Objeto de acciones de intervención para mantenerlo en niveles bajos.",
    "Riesgo medio": "Se esperaría una respuesta de estrés moderada. Amerita observación y acciones sistemáticas de intervención.",
    "Riesgo alto": "Síntomas más críticos y frecuentes; requiere intervención en el marco de un sistema de vigilancia epidemiológica.",
    "Riesgo muy alto": "Respuesta de estrés severa y perjudicial para la salud; requiere intervención inmediata en el marco de un sistema de vigilancia epidemiológica.",
    # Para cuestionario de estrés:
    "Muy bajo": "Ausencia de síntomas de estrés o presencia tan baja que no genera repercusiones.",
    "Bajo": "Síntomas de estrés bajos.",
    "Medio": "Respuesta de estrés moderada. Requiere acciones de prevención y manejo del estrés.",
    "Alto": "Nivel de estrés alto con sintomatología frecuente. Requiere intervención dentro del sistema de vigilancia.",
    "Muy alto": "Nivel de estrés muy alto con severas reacciones fisiológicas y emocionales. Intervención inmediata."
}
