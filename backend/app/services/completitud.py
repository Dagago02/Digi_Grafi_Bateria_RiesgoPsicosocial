"""
Regla única de completitud de las 4 secciones (Pendientes.md, punto 3).

La usan: el guardado de respuestas (para aceptar o rechazar "completado"), la edición del
participante y el endpoint GET /participants/{id}/completitud que consume el Digitador.
"""
from sqlalchemy.orm import Session

from app.calculations.likert import fold
from app.models.answer import Answer
from app.models.participant import Participant
from app.models.question import Question
from app.services.questionnaire_service import filter_sections
from app.services.respuestas import es_filtro, es_valida

SECCIONES = [
    ("datos_generales", "Ficha de Datos Generales"),
    ("intralaboral", "Cuestionario Intralaboral"),
    ("extralaboral", "Cuestionario Extralaboral"),
    ("estres", "Cuestionario de Estrés"),
]


def forma_segun_tipo_cargo(valor: str):
    """Pregunta 14 de la ficha -> forma que corresponde (sección 7 del .md)."""
    v = fold(valor or "")
    if "jefatura" in v or "profesional" in v:
        return "A"
    if "auxiliar" in v or "operario" in v:
        return "B"
    return None


def evaluar_completitud(participant: Participant, db: Session) -> dict:
    forma = participant.tipo_forma or "A"
    formas = {"datos_generales": "datos_generales", "intralaboral": forma,
              "extralaboral": "extralaboral", "estres": "estres"}
    preguntas = (db.query(Question)
                 .filter(Question.activa.is_(True), Question.forma.in_(set(formas.values())))
                 .all())
    respuestas = {a.question_id: a.value for a in
                  db.query(Answer).filter(Answer.participant_id == participant.id)}

    # Ítems que no aplican porque su pregunta filtro se respondió "No"
    no_aplican = set()
    filtros = filter_sections(forma)
    for q in preguntas:
        if q.forma == forma and es_filtro(q) and fold(respuestas.get(q.id) or "") == "no":
            no_aplican.update(filtros.get(q.numero, []))

    secciones = []
    for clave, nombre in SECCIONES:
        qs = [q for q in preguntas if q.forma == formas[clave]]
        if clave == "intralaboral":
            qs = [q for q in qs if es_filtro(q) or q.numero not in no_aplican]
        sin_responder = [q for q in qs if not es_valida(q, respuestas.get(q.id))]
        faltantes = [f"Filtro: {q.texto}" for q in sin_responder if es_filtro(q)] + \
                    [str(q.numero) for q in sorted(sin_responder, key=lambda x: x.numero) if not es_filtro(q)]
        secciones.append({
            "clave": clave,
            "nombre": nombre,
            "requeridas": len(qs),
            "respondidas": len(qs) - len(faltantes),
            "faltantes": faltantes,
        })

    advertencias = []
    q14 = next((q for q in preguntas if q.forma == "datos_generales" and q.numero == 14), None)
    if q14 and respuestas.get(q14.id):
        esperada = forma_segun_tipo_cargo(respuestas[q14.id])
        if esperada and esperada != forma:
            advertencias.append(
                f"La pregunta 14 de la ficha ('{respuestas[q14.id]}') corresponde a la Forma {esperada}, "
                f"pero el participante tiene asignada la Forma {forma}."
            )

    return {
        "participant_id": participant.id,
        "tipo_forma": forma,
        "completo": all(s["respondidas"] == s["requeridas"] and s["requeridas"] > 0 for s in secciones),
        "secciones": secciones,
        "advertencias": advertencias,
    }


def resumen_faltantes(completitud: dict) -> str:
    partes = [f"{s['nombre']}: faltan {s['requeridas'] - s['respondidas']}"
              for s in completitud["secciones"] if s["respondidas"] < s["requeridas"]]
    return "; ".join(partes)
