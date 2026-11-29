from datetime import datetime
from typing import Literal, Optional
from pydantic import BaseModel, ConfigDict, Field, field_validator

TipoForma = Literal["A", "B"]
EstadoParticipante = Literal["pendiente", "en_progreso", "completado"]


def _forma_mayuscula(v):
    if isinstance(v, str):
        v = v.strip().upper()
        return v or None
    return v


class ParticipantBase(BaseModel):
    cedula: str = Field(..., min_length=1, max_length=30)
    nombres: str = Field(..., min_length=1, max_length=100)
    apellidos: str = Field(..., min_length=1, max_length=100)
    # Los datos demográficos se toman de la Ficha de Datos Generales al digitarla;
    # se mantienen aquí como opcionales por compatibilidad.
    sexo: Optional[str] = None
    edad: Optional[int] = Field(None, ge=14, le=100)
    estado_civil: Optional[str] = None
    nivel_educativo: Optional[str] = None
    cargo: Optional[str] = None
    area: Optional[str] = None
    tipo_contrato: Optional[str] = None
    tiempo_empresa: Optional[str] = None
    tipo_forma: Optional[TipoForma] = None
    estado_evaluacion: EstadoParticipante = "pendiente"

    _forma = field_validator("tipo_forma", mode="before")(_forma_mayuscula)

    @field_validator("cedula", "nombres", "apellidos")
    @classmethod
    def _strip(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("No puede estar vacío")
        return v


class ParticipantCreate(ParticipantBase):
    empresa_id: int
    evaluacion_id: int


class ParticipantUpdate(BaseModel):
    cedula: Optional[str] = Field(None, min_length=1, max_length=30)
    nombres: Optional[str] = Field(None, min_length=1, max_length=100)
    apellidos: Optional[str] = Field(None, min_length=1, max_length=100)
    sexo: Optional[str] = None
    edad: Optional[int] = Field(None, ge=14, le=100)
    estado_civil: Optional[str] = None
    nivel_educativo: Optional[str] = None
    cargo: Optional[str] = None
    area: Optional[str] = None
    tipo_contrato: Optional[str] = None
    tiempo_empresa: Optional[str] = None
    tipo_forma: Optional[TipoForma] = None
    estado_evaluacion: Optional[EstadoParticipante] = None

    _forma = field_validator("tipo_forma", mode="before")(_forma_mayuscula)


class ParticipantResponse(BaseModel):
    id: int
    empresa_id: int
    evaluacion_id: int
    cedula: str
    nombres: str
    apellidos: str
    sexo: Optional[str] = None
    edad: Optional[int] = None
    estado_civil: Optional[str] = None
    nivel_educativo: Optional[str] = None
    cargo: Optional[str] = None
    area: Optional[str] = None
    tipo_contrato: Optional[str] = None
    tiempo_empresa: Optional[str] = None
    tipo_forma: Optional[str] = None
    estado_evaluacion: str
    created_at: datetime
    updated_at: datetime
    empresa_nombre: Optional[str] = None
    evaluacion_nombre: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)
