"""
Conversión de la respuesta guardada (etiqueta o valor numérico) a frecuencia cruda.

Devuelve None cuando el valor no es reconocido: el motor lo trata como DATO PERDIDO
(nunca como 0), según las reglas de invalidación del manual.
"""
import unicodedata
from typing import Optional


def fold(text: str) -> str:
    normalized = unicodedata.normalize("NFD", str(text).strip().lower())
    return "".join(ch for ch in normalized if unicodedata.category(ch) != "Mn")


# Mantener el nombre antiguo por compatibilidad
_fold = fold

# Intralaboral y extralaboral: Siempre=4 ... Nunca=0 (ANTES de aplicar directo/inverso).
_FREQ_0_4 = {
    "siempre": 4,
    "casi siempre": 3,
    "algunas veces": 2,
    "a veces": 2,
    "casi nunca": 1,
    "nunca": 0,
    "4": 4,
    "3": 3,
    "2": 2,
    "1": 1,
    "0": 0,
}

# Estrés (4 opciones oficiales): Siempre=3, Casi siempre=2, A veces=1, Nunca=0.
# "Casi nunca" NO es una opción del cuestionario de estrés, por eso no se acepta.
_FREQ_0_3 = {
    "siempre": 3,
    "casi siempre": 2,
    "a veces": 1,
    "algunas veces": 1,
    "nunca": 0,
    "3": 3,
    "2": 2,
    "1": 1,
    "0": 0,
}


def likert_frequency_0_4(val_str) -> Optional[int]:
    if val_str is None:
        return None
    return _FREQ_0_4.get(fold(val_str))


def likert_frequency_0_3(val_str) -> Optional[int]:
    if val_str is None:
        return None
    return _FREQ_0_3.get(fold(val_str))
