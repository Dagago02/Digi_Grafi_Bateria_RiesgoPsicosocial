"""
Validación de los valores de respuesta antes de guardarlos.

Antes el backend aceptaba cualquier texto y el motor lo calificaba como 0 sin avisar.
Ahora cada valor se valida contra el tipo de pregunta y sus opciones oficiales.
"""
import datetime
from typing import Optional, Tuple

from app.calculations.likert import fold, likert_frequency_0_3, likert_frequency_0_4
from app.models.question import Question

# Rangos razonables para las preguntas numéricas de la Ficha de Datos Generales
ANIO_MINIMO = 1930
EDAD_MINIMA = 14
RANGOS_NUMERICOS = {
    10: (0, 30, "personas a cargo"),
    12: (0, 80, "años en la empresa"),
    15: (0, 80, "años en el cargo"),
    18: (1, 24, "horas de trabajo al día"),
}


def es_filtro(q: Question) -> bool:
    return "_FILTRO_" in (q.codigo or "")


def anio_maximo() -> int:
    return datetime.date.today().year - EDAD_MINIMA


def validar_y_normalizar(q: Question, value: str) -> Tuple[Optional[str], Optional[str]]:
    """
    Devuelve (valor_a_guardar, error). Si error no es None el valor no es válido.
    Las respuestas de escala (intralaboral, extralaboral, estrés) se guardan como el número oficial
    de la escala ("4", "3"...), que es el valor que usan los botones del digitador; así una respuesta
    escrita como texto ("Siempre") se muestra marcada al volver a abrir el participante.
    En las preguntas de opción única de la ficha se guarda la opción oficial exacta.
    """
    v = (value or "").strip()
    if not v:
        return None, "respuesta vacía"

    if q.forma in ("A", "B", "extralaboral"):
        if es_filtro(q):
            if fold(v) in ("si", "no"):
                return ("Si" if fold(v) == "si" else "No"), None
            return None, "la pregunta filtro solo admite 'Si' o 'No'"
        n = likert_frequency_0_4(v)
        if n is None:
            return None, "valor no válido (use 0-4 o Siempre / Casi siempre / Algunas veces / Casi nunca / Nunca)"
        return str(n), None  # se guarda el valor oficial de la escala (Siempre=4 ... Nunca=0)

    if q.forma == "estres":
        n = likert_frequency_0_3(v)
        if n is None:
            return None, "valor no válido (use 0-3 o Siempre / Casi siempre / A veces / Nunca)"
        return str(n), None  # se guarda el valor oficial de la escala (Siempre=3 ... Nunca=0)

    if q.forma == "datos_generales":
        opciones = q.opciones if isinstance(q.opciones, list) else []
        opciones_txt = [o for o in opciones if isinstance(o, str)]
        if opciones_txt:
            for o in opciones_txt:
                if fold(o) == fold(v):
                    return o, None
            return None, f"'{v}' no es una opción válida"
        if q.tipo_respuesta == "numero":
            try:
                n = int(v)
            except ValueError:
                return None, "debe ser un número entero"
            if q.numero == 3:
                if not (ANIO_MINIMO <= n <= anio_maximo()):
                    return None, f"año de nacimiento fuera de rango ({ANIO_MINIMO}-{anio_maximo()}); ¿se escribió la edad?"
            elif q.numero in RANGOS_NUMERICOS:
                lo, hi, nombre = RANGOS_NUMERICOS[q.numero]
                if not (lo <= n <= hi):
                    return None, f"{nombre} fuera de rango ({lo}-{hi})"
            elif n < 0:
                return None, "no puede ser negativo"
            return str(n), None
        return v, None

    return v, None


def es_valida(q: Question, value: Optional[str]) -> bool:
    return value is not None and validar_y_normalizar(q, value)[1] is None
