import datetime
import logging
from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.answer import Answer
from app.models.participant import Participant
from app.models.question import Question
from app.schemas.answer import AnswerBatchCreate, AnswerResponse
from app.calculations.calculator import calculate_participant_results
from app.calculations.dashboard_stats import get_years_range
from app.services.completitud import evaluar_completitud, resumen_faltantes
from app.services.respuestas import validar_y_normalizar

log = logging.getLogger(__name__)
router = APIRouter()

# Pregunta de la ficha -> campo del participante que se sincroniza
_SYNC_FICHA = {2: "sexo", 4: "estado_civil", 5: "nivel_educativo", 13: "cargo", 16: "area", 17: "tipo_contrato"}


def _sincronizar_ficha(participant: Participant, q: Question, value):
    """Copia al participante los datos demográficos de la ficha (los usan dashboard y Excel)."""
    if q.forma != "datos_generales":
        return
    if q.numero in _SYNC_FICHA:
        setattr(participant, _SYNC_FICHA[q.numero], value)
    elif q.numero == 3:
        participant.edad = (datetime.date.today().year - int(value)) if value else None
    elif q.numero == 12:
        participant.tiempo_empresa = get_years_range(value) if value else None


def _to_response(ans: Answer, q: Question) -> AnswerResponse:
    r = AnswerResponse.model_validate(ans)
    r.question_code = q.codigo
    return r


@router.post("/batch", response_model=List[AnswerResponse], status_code=status.HTTP_200_OK)
def save_answers_batch(batch_in: AnswerBatchCreate, db: Session = Depends(get_db)):
    """
    Guarda o actualiza en lote las respuestas de un participante y recalcula sus resultados.

    - Todas las respuestas se validan ANTES de guardar; si alguna no es válida no se guarda nada (422).
    - Un valor vacío ("") borra la respuesta guardada (el digitador limpió el campo).
    - `estado_evaluacion="completado"` solo se acepta si las 4 secciones están completas. Si no lo
      están, las respuestas SÍ se guardan (no se pierde el trabajo) y se responde 422 indicando qué falta.
    """
    # Bloqueo de la fila del participante (PostgreSQL) hasta el commit: guardados simultáneos del
    # mismo participante (dos pestañas, doble clic) se serializan en vez de chocar.
    participant = (db.query(Participant).filter(Participant.id == batch_in.participant_id)
                   .with_for_update().first())
    if not participant:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="El participante especificado no existe.")

    # 1. Cargar en una sola consulta las preguntas y respuestas implicadas
    ids = {item.question_id for item in batch_in.answers}
    preguntas = {q.id: q for q in db.query(Question).filter(Question.id.in_(ids))} if ids else {}
    inexistentes = sorted(ids - set(preguntas))
    if inexistentes:
        raise HTTPException(status_code=422, detail=f"Preguntas inexistentes: {inexistentes}")

    existentes = {a.question_id: a for a in
                  db.query(Answer).filter(Answer.participant_id == participant.id, Answer.question_id.in_(ids))} if ids else {}

    # 2. Validar todo antes de escribir
    errores, cambios = [], []
    for item in batch_in.answers:
        q = preguntas[item.question_id]
        if not item.value.strip():
            cambios.append((q, None))
            continue
        valor, error = validar_y_normalizar(q, item.value)
        if error:
            etiqueta = f"pregunta {q.numero}" if q.numero < 90000 else "pregunta filtro"
            errores.append(f"{q.forma} {etiqueta}: {error}")
        else:
            cambios.append((q, valor))
    if errores:
        extra = f" (y {len(errores) - 10} más)" if len(errores) > 10 else ""
        raise HTTPException(status_code=422, detail="Respuestas no válidas: " + "; ".join(errores[:10]) + extra)

    # Pasos 3 y 4 dentro del try: los flush intermedios también pueden chocar con otro guardado
    # simultáneo (SQLite no soporta FOR UPDATE) y deben responder 409, no 500.
    try:
        # 3. Aplicar cambios
        guardadas = []
        for q, valor in cambios:
            ans = existentes.get(q.id)
            if valor is None:
                if ans is not None:
                    db.delete(ans)
            elif ans is not None:
                ans.value = valor
                guardadas.append((ans, q))
            else:
                ans = Answer(participant_id=participant.id, question_id=q.id, value=valor)
                db.add(ans)
                guardadas.append((ans, q))
            _sincronizar_ficha(participant, q, valor)

        # 4. Estado del participante (validando completitud en el backend)
        error_completitud = None
        if batch_in.estado_evaluacion:
            db.flush()
            if batch_in.estado_evaluacion == "completado":
                comp = evaluar_completitud(participant, db)
                if comp["completo"]:
                    participant.estado_evaluacion = "completado"
                else:
                    participant.estado_evaluacion = "en_progreso"
                    error_completitud = ("Las respuestas se guardaron, pero no se puede marcar como completado: "
                                         + resumen_faltantes(comp))
            else:
                participant.estado_evaluacion = batch_in.estado_evaluacion
        elif participant.estado_evaluacion == "completado" and cambios:
            # Se editó un participante completado sin indicar estado: si quedó incompleto, deja de contar
            db.flush()
            if not evaluar_completitud(participant, db)["completo"]:
                participant.estado_evaluacion = "en_progreso"
        db.commit()
    except IntegrityError as e:
        db.rollback()
        log.exception("Error de integridad guardando respuestas")
        raise HTTPException(status_code=409, detail=f"No se pudieron guardar las respuestas: {e.orig}")

    # 5. Recalcular resultados (si falla, las respuestas ya están guardadas y se informa)
    try:
        calculate_participant_results(participant.id, db)
    except IntegrityError as e:
        log.exception("Conflicto recalculando resultados del participante %s", participant.id)
        raise HTTPException(status_code=409, detail=f"Las respuestas se guardaron, pero otro guardado simultáneo "
                                                    f"impidió recalcular; vuelva a guardar. ({e.orig})")
    except Exception as e:  # noqa: BLE001
        log.exception("Error calculando resultados del participante %s", participant.id)
        raise HTTPException(status_code=500,
                            detail=f"Las respuestas se guardaron, pero falló el cálculo de resultados: {e}")

    if error_completitud:
        raise HTTPException(status_code=422, detail=error_completitud)

    for ans, _ in guardadas:
        db.refresh(ans)
    return [_to_response(ans, q) for ans, q in guardadas]


@router.get("/participant/{participant_id}", response_model=List[AnswerResponse])
def read_participant_answers(participant_id: int, db: Session = Depends(get_db)):
    """Obtiene todas las respuestas originales almacenadas para un participante."""
    participant = db.query(Participant).filter(Participant.id == participant_id).first()
    if not participant:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="El participante especificado no existe.")
    rows = (db.query(Answer, Question).join(Question, Answer.question_id == Question.id)
            .filter(Answer.participant_id == participant_id).all())
    return [_to_response(a, q) for a, q in rows]
