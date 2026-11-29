from datetime import datetime
from typing import List, Literal, Optional
from pydantic import BaseModel, ConfigDict, Field


class AnswerItem(BaseModel):
    question_id: int
    # Cadena vacía = el digitador borró la respuesta (se elimina de la base)
    value: str = Field(..., max_length=500)


class AnswerBatchCreate(BaseModel):
    participant_id: int
    answers: List[AnswerItem] = Field(default_factory=list, max_length=1000)
    # Si se envía, actualiza el estado del participante. "completado" solo se acepta
    # si las 4 secciones están completas (lo valida el backend).
    estado_evaluacion: Optional[Literal["pendiente", "en_progreso", "completado"]] = None


class AnswerResponse(BaseModel):
    id: int
    participant_id: int
    question_id: int
    value: str
    created_at: datetime
    updated_at: datetime
    question_code: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)
