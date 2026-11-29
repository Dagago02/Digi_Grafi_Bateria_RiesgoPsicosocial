from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.company import Company
from app.models.evaluation import Evaluation
from app.models.participant import Participant
from app.schemas.evaluation import EvaluationCreate, EvaluationUpdate, EvaluationResponse

router = APIRouter()


def _response(ev: Evaluation, conteos: dict) -> EvaluationResponse:
    res = EvaluationResponse.model_validate(ev)
    res.total_participantes = conteos.get(ev.id, 0)
    if ev.empresa:
        res.empresa_nombre = ev.empresa.nombre
    return res


def _conteos(db: Session, ids) -> dict:
    if not ids:
        return {}
    return dict(db.query(Participant.evaluacion_id, func.count(Participant.id))
                .filter(Participant.evaluacion_id.in_(ids)).group_by(Participant.evaluacion_id).all())


def _get_or_404(db: Session, evaluation_id: int) -> Evaluation:
    ev = db.query(Evaluation).filter(Evaluation.id == evaluation_id).first()
    if not ev:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Evaluación no encontrada.")
    return ev


@router.post("/", response_model=EvaluationResponse, status_code=status.HTTP_201_CREATED)
def create_evaluation(eval_in: EvaluationCreate, db: Session = Depends(get_db)):
    company = db.query(Company).filter(Company.id == eval_in.empresa_id).first()
    if not company:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="La empresa especificada no existe.")
    # Antes se comparaba con "inactiva"/"archivada", pero el estado real es "inactivo": la regla no funcionaba
    if company.estado != "activo":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT,
                            detail="No se pueden crear evaluaciones para una empresa inactiva.")
    evaluation = Evaluation(**eval_in.model_dump())
    db.add(evaluation)
    db.commit()
    db.refresh(evaluation)
    return _response(evaluation, {})


@router.get("/", response_model=List[EvaluationResponse])
def read_evaluations(
    empresa_id: Optional[int] = Query(None, description="Filtrar por ID de empresa"),
    estado: Optional[str] = Query(None, description="Filtrar por estado"),
    skip: int = Query(0, ge=0),
    limit: int = Query(10000, ge=1, le=100000),
    db: Session = Depends(get_db),
):
    query = db.query(Evaluation)
    if empresa_id is not None:
        query = query.filter(Evaluation.empresa_id == empresa_id)
    if estado:
        query = query.filter(Evaluation.estado == estado)
    evaluations = query.order_by(Evaluation.id.desc()).offset(skip).limit(limit).all()
    conteos = _conteos(db, [e.id for e in evaluations])
    return [_response(ev, conteos) for ev in evaluations]


@router.get("/{evaluation_id}", response_model=EvaluationResponse)
def read_evaluation(evaluation_id: int, db: Session = Depends(get_db)):
    ev = _get_or_404(db, evaluation_id)
    return _response(ev, _conteos(db, [ev.id]))


@router.put("/{evaluation_id}", response_model=EvaluationResponse)
def update_evaluation(evaluation_id: int, eval_in: EvaluationUpdate, db: Session = Depends(get_db)):
    evaluation = _get_or_404(db, evaluation_id)
    for field, value in eval_in.model_dump(exclude_unset=True).items():
        if value is None and field in ("nombre", "estado"):
            continue
        setattr(evaluation, field, value)
    if evaluation.fecha_inicio and evaluation.fecha_fin and evaluation.fecha_fin < evaluation.fecha_inicio:
        db.rollback()
        raise HTTPException(status_code=422, detail="La fecha de fin no puede ser anterior a la fecha de inicio.")
    db.commit()
    db.refresh(evaluation)
    return _response(evaluation, _conteos(db, [evaluation.id]))


@router.delete("/{evaluation_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_evaluation(evaluation_id: int, db: Session = Depends(get_db)):
    """Elimina la evaluación con sus participantes, respuestas y resultados (cascada)."""
    evaluation = _get_or_404(db, evaluation_id)
    db.delete(evaluation)
    db.commit()
    return None
