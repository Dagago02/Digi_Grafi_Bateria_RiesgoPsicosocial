from typing import List

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.company import Company
from app.models.evaluation import Evaluation
from app.schemas.company import CompanyCreate, CompanyUpdate, CompanyResponse

router = APIRouter()

NIT_DUPLICADO = "Una empresa con este NIT ya se encuentra registrada."


def _get_or_404(db: Session, company_id: int) -> Company:
    company = db.query(Company).filter(Company.id == company_id).first()
    if not company:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Empresa no encontrada.")
    return company


@router.post("/", response_model=CompanyResponse, status_code=status.HTTP_201_CREATED)
def create_company(company_in: CompanyCreate, db: Session = Depends(get_db)):
    if db.query(Company).filter(Company.NIT == company_in.NIT).first():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=NIT_DUPLICADO)
    company = Company(**company_in.model_dump())
    db.add(company)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=NIT_DUPLICADO)
    db.refresh(company)
    return company


@router.get("/", response_model=List[CompanyResponse])
def read_companies(skip: int = Query(0, ge=0), limit: int = Query(10000, ge=1, le=100000), db: Session = Depends(get_db)):
    return db.query(Company).order_by(Company.nombre).offset(skip).limit(limit).all()


@router.get("/{company_id}", response_model=CompanyResponse)
def read_company(company_id: int, db: Session = Depends(get_db)):
    return _get_or_404(db, company_id)


@router.put("/{company_id}", response_model=CompanyResponse)
def update_company(company_id: int, company_in: CompanyUpdate, db: Session = Depends(get_db)):
    company = _get_or_404(db, company_id)
    update_data = company_in.model_dump(exclude_unset=True)
    if update_data.get("NIT") and update_data["NIT"] != company.NIT:
        if db.query(Company).filter(Company.NIT == update_data["NIT"]).first():
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=NIT_DUPLICADO)
    for field, value in update_data.items():
        if value is None and field in ("nombre", "NIT", "estado"):
            continue  # campos obligatorios: ignorar null
        setattr(company, field, value)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=NIT_DUPLICADO)
    db.refresh(company)
    return company


@router.delete("/{company_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_company(company_id: int, db: Session = Depends(get_db)):
    company = _get_or_404(db, company_id)
    n = db.query(Evaluation).filter(Evaluation.empresa_id == company_id).count()
    if n:
        # Antes: error 500 (la base rechaza el borrado). Ahora un mensaje claro.
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"La empresa tiene {n} evaluación(es). Elimínelas primero o marque la empresa como inactiva.",
        )
    db.delete(company)
    db.commit()
    return None
