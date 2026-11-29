import logging
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.calculations.calculator import calculate_participant_results
from app.db.session import get_db
from app.models.evaluation import Evaluation
from app.models.participant import Participant
from app.schemas.participant import ParticipantCreate, ParticipantUpdate, ParticipantResponse
from app.services.completitud import evaluar_completitud, resumen_faltantes

log = logging.getLogger(__name__)
router = APIRouter()

# Antes el límite por defecto era 100 y el frontend no paginaba: con más de 100 trabajadores
# "desaparecían" participantes. Ahora el límite por defecto cubre cualquier evaluación realista.
LIMITE_POR_DEFECTO = 10000


def _response(p: Participant) -> ParticipantResponse:
    res = ParticipantResponse.model_validate(p)
    if p.evaluacion:
        res.evaluacion_nombre = p.evaluacion.nombre
        if p.evaluacion.empresa:
            res.empresa_nombre = p.evaluacion.empresa.nombre
    return res


def _get_or_404(db: Session, participant_id: int) -> Participant:
    p = db.query(Participant).filter(Participant.id == participant_id).first()
    if not p:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Participante no encontrado.")
    return p


@router.post("/", response_model=ParticipantResponse, status_code=status.HTTP_201_CREATED)
def create_participant(part_in: ParticipantCreate, db: Session = Depends(get_db)):
    evaluation = db.query(Evaluation).filter(Evaluation.id == part_in.evaluacion_id).first()
    if not evaluation:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="La evaluación especificada no existe.")
    if evaluation.empresa_id != part_in.empresa_id:
        raise HTTPException(status_code=422, detail="La evaluación seleccionada no pertenece a la empresa indicada.")
    if evaluation.estado == "completada":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT,
                            detail="No se pueden añadir participantes a una evaluación completada.")
    if part_in.estado_evaluacion == "completado":
        raise HTTPException(status_code=422,
                            detail="Un participante nuevo no puede crearse como 'completado': primero se digitan sus encuestas.")

    existing = db.query(Participant).filter(Participant.cedula == part_in.cedula,
                                            Participant.evaluacion_id == part_in.evaluacion_id).first()
    if existing:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
                            detail="Ya existe un participante con esta cédula registrado en esta evaluación.")

    participant = Participant(**part_in.model_dump())
    db.add(participant)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=400, detail="Ya existe un participante con esta cédula registrado en esta evaluación.")
    db.refresh(participant)
    return _response(participant)


@router.get("/", response_model=List[ParticipantResponse])
def read_participants(
    empresa_id: Optional[int] = Query(None, description="Filtrar por ID de empresa"),
    evaluacion_id: Optional[int] = Query(None, description="Filtrar por ID de evaluación"),
    estado_evaluacion: Optional[str] = Query(None, description="Filtrar por estado de encuesta"),
    tipo_forma: Optional[str] = Query(None, description="Filtrar por forma (A o B)"),
    search: Optional[str] = Query(None, description="Búsqueda por cédula, nombres o apellidos"),
    skip: int = Query(0, ge=0),
    limit: int = Query(LIMITE_POR_DEFECTO, ge=1, le=100000),
    db: Session = Depends(get_db),
):
    query = db.query(Participant).options(joinedload(Participant.evaluacion).joinedload(Evaluation.empresa))
    if empresa_id is not None:
        query = query.filter(Participant.empresa_id == empresa_id)
    if evaluacion_id is not None:
        query = query.filter(Participant.evaluacion_id == evaluacion_id)
    if estado_evaluacion:
        query = query.filter(Participant.estado_evaluacion == estado_evaluacion)
    if tipo_forma:
        query = query.filter(Participant.tipo_forma == tipo_forma)
    if search and search.strip():
        pattern = f"%{search.strip()}%"
        query = query.filter(or_(Participant.cedula.ilike(pattern), Participant.nombres.ilike(pattern),
                                 Participant.apellidos.ilike(pattern)))
    participants = query.order_by(Participant.id).offset(skip).limit(limit).all()
    return [_response(p) for p in participants]


@router.get("/count")
def count_participants(evaluacion_id: Optional[int] = None, db: Session = Depends(get_db)):
    """Totales por estado (para el Dashboard; no depende del límite de los listados)."""
    q = db.query(Participant.estado_evaluacion, func.count(Participant.id))
    if evaluacion_id is not None:
        q = q.filter(Participant.evaluacion_id == evaluacion_id)
    por_estado = dict(q.group_by(Participant.estado_evaluacion).all())
    return {"total": sum(por_estado.values()), "por_estado": por_estado,
            "completados": por_estado.get("completado", 0)}


@router.get("/{participant_id}", response_model=ParticipantResponse)
def read_participant(participant_id: int, db: Session = Depends(get_db)):
    return _response(_get_or_404(db, participant_id))


@router.get("/{participant_id}/completitud")
def read_participant_completitud(participant_id: int, db: Session = Depends(get_db)):
    """Preguntas faltantes por sección y advertencias (p. ej. forma vs. tipo de cargo de la ficha)."""
    return evaluar_completitud(_get_or_404(db, participant_id), db)


@router.put("/{participant_id}", response_model=ParticipantResponse)
def update_participant(participant_id: int, part_in: ParticipantUpdate, db: Session = Depends(get_db)):
    participant = _get_or_404(db, participant_id)
    update_data = part_in.model_dump(exclude_unset=True)

    if update_data.get("cedula") and update_data["cedula"] != participant.cedula:
        existing = db.query(Participant).filter(Participant.cedula == update_data["cedula"],
                                                Participant.evaluacion_id == participant.evaluacion_id,
                                                Participant.id != participant_id).first()
        if existing:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
                                detail="Ya existe un participante con esta cédula en la misma evaluación.")

    cambia_forma = "tipo_forma" in update_data and update_data["tipo_forma"] != participant.tipo_forma
    for field, value in update_data.items():
        setattr(participant, field, value)

    # "completado" solo si de verdad están las 4 secciones (antes se podía forzar desde aquí)
    if participant.estado_evaluacion == "completado" and (cambia_forma or update_data.get("estado_evaluacion") == "completado"):
        db.flush()
        comp = evaluar_completitud(participant, db)
        if not comp["completo"]:
            if update_data.get("estado_evaluacion") == "completado" and not cambia_forma:
                db.rollback()
                raise HTTPException(status_code=422,
                                    detail="No se puede marcar como completado: " + resumen_faltantes(comp))
            participant.estado_evaluacion = "en_progreso"

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=400, detail="Ya existe un participante con esta cédula en la misma evaluación.")

    if cambia_forma:
        # Recalcular para borrar resultados de la forma anterior
        try:
            calculate_participant_results(participant.id, db)
        except Exception:  # noqa: BLE001
            log.exception("Error recalculando participante %s tras cambiar de forma", participant.id)
    db.refresh(participant)
    return _response(participant)


@router.delete("/{participant_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_participant(participant_id: int, db: Session = Depends(get_db)):
    participant = _get_or_404(db, participant_id)
    db.delete(participant)
    db.commit()
    return None
