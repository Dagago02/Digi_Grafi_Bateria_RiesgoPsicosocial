from typing import Any, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.question import Question
from app.schemas.question import QuestionResponse
from app.services.questionnaire_service import (
    ensure_questions_seeded, get_questionnaire_structure, seed_questions_from_json,
)

router = APIRouter()


@router.post("/seed", status_code=status.HTTP_200_OK)
def seed_questions(db: Session = Depends(get_db)):
    """Sincroniza las preguntas oficiales desde los JSON de /official_data/ (idempotente)."""
    total = seed_questions_from_json(db)
    return {"message": "Preguntas oficiales cargadas exitosamente", "total_preguntas": total}


@router.get("/structure/{forma}", response_model=Any)
def read_questionnaire_structure(forma: str, db: Session = Depends(get_db)):
    """Cuestionario estructurado (secciones, instrucciones, escala y preguntas) con los ids de la base."""
    ensure_questions_seeded(db)
    try:
        return get_questionnaire_structure(forma, db)
    except ValueError as ve:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(ve))
    except FileNotFoundError as fe:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(fe))


@router.get("/", response_model=List[QuestionResponse])
def read_questions(
    forma: Optional[str] = Query(None, description="Filtrar por forma ('A', 'B', 'extralaboral', 'estres', 'datos_generales')"),
    incluir_inactivas: bool = False,
    skip: int = Query(0, ge=0),
    limit: int = Query(1000, ge=1, le=10000),
    db: Session = Depends(get_db),
):
    query = db.query(Question)
    if not incluir_inactivas:
        query = query.filter(Question.activa.is_(True))
    if forma:
        query = query.filter(Question.forma == forma)
    return query.order_by(Question.forma, Question.numero.asc()).offset(skip).limit(limit).all()
