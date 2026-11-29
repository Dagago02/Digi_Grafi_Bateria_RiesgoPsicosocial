from datetime import datetime
from typing import Literal, Optional
from pydantic import BaseModel, EmailStr, Field, ConfigDict, field_validator

EstadoEmpresa = Literal["activo", "inactivo"]

# Valores antiguos o escritos de otra forma que se aceptan y se normalizan
_ALIAS_ESTADO = {"activa": "activo", "activo": "activo", "inactiva": "inactivo",
                 "inactivo": "inactivo", "archivada": "inactivo", "archivado": "inactivo"}


def _normalizar_estado(v):
    if isinstance(v, str):
        return _ALIAS_ESTADO.get(v.strip().lower(), v)
    return v


def _email_vacio(v):
    return None if isinstance(v, str) and not v.strip() else v


class CompanyBase(BaseModel):
    nombre: str = Field(..., min_length=1, max_length=100)
    NIT: str = Field(..., min_length=5, max_length=50)
    email: Optional[EmailStr] = None
    telefono: Optional[str] = None
    direccion: Optional[str] = None
    estado: EstadoEmpresa = "activo"

    _norm_estado = field_validator("estado", mode="before")(_normalizar_estado)
    _norm_email = field_validator("email", mode="before")(_email_vacio)

    @field_validator("nombre", "NIT")
    @classmethod
    def _strip(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("No puede estar vacío")
        return v


class CompanyCreate(CompanyBase):
    pass


class CompanyUpdate(BaseModel):
    nombre: Optional[str] = Field(None, min_length=1, max_length=100)
    NIT: Optional[str] = Field(None, min_length=5, max_length=50)
    email: Optional[EmailStr] = None
    telefono: Optional[str] = None
    direccion: Optional[str] = None
    estado: Optional[EstadoEmpresa] = None

    _norm_estado = field_validator("estado", mode="before")(_normalizar_estado)
    _norm_email = field_validator("email", mode="before")(_email_vacio)


class CompanyResponse(BaseModel):
    id: int
    nombre: str
    NIT: str
    email: Optional[str] = None
    telefono: Optional[str] = None
    direccion: Optional[str] = None
    estado: str
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)
