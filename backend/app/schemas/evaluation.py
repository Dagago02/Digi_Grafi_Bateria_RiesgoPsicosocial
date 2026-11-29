from datetime import date, datetime
from typing import Literal, Optional
from pydantic import BaseModel, ConfigDict, Field, model_validator

EstadoEvaluacion = Literal["activa", "completada", "archivada"]


class EvaluationBase(BaseModel):
    nombre: str = Field(..., min_length=1, max_length=150)
    fecha_inicio: Optional[date] = None
    fecha_fin: Optional[date] = None
    estado: EstadoEvaluacion = "activa"

    @model_validator(mode="after")
    def _fechas(self):
        if self.fecha_inicio and self.fecha_fin and self.fecha_fin < self.fecha_inicio:
            raise ValueError("La fecha de fin no puede ser anterior a la fecha de inicio")
        return self


class EvaluationCreate(EvaluationBase):
    empresa_id: int


class EvaluationUpdate(BaseModel):
    nombre: Optional[str] = Field(None, min_length=1, max_length=150)
    fecha_inicio: Optional[date] = None
    fecha_fin: Optional[date] = None
    estado: Optional[EstadoEvaluacion] = None


class EvaluationResponse(BaseModel):
    id: int
    empresa_id: int
    nombre: str
    fecha_inicio: Optional[date] = None
    fecha_fin: Optional[date] = None
    estado: str
    created_at: datetime
    updated_at: datetime
    total_participantes: Optional[int] = 0
    empresa_nombre: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)
