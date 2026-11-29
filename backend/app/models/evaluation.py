from sqlalchemy import Column, Integer, String, Date, DateTime, ForeignKey, CheckConstraint, func
from sqlalchemy.orm import relationship

from app.db.session import Base


class Evaluation(Base):
    __tablename__ = "evaluations"

    id = Column(Integer, primary_key=True, index=True)
    empresa_id = Column(Integer, ForeignKey("companies.id", ondelete="RESTRICT"), nullable=False, index=True)
    nombre = Column(String, nullable=False)
    fecha_inicio = Column(Date, nullable=True)
    fecha_fin = Column(Date, nullable=True)
    estado = Column(String, default="activa", nullable=False)  # "activa", "completada", "archivada"

    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    __table_args__ = (
        CheckConstraint("estado IN ('activa', 'completada', 'archivada')", name="ck_evaluation_estado"),
        CheckConstraint("fecha_fin IS NULL OR fecha_inicio IS NULL OR fecha_fin >= fecha_inicio", name="ck_evaluation_fechas"),
    )

    # Relationships
    empresa = relationship("Company", back_populates="evaluaciones")
    participantes = relationship("Participant", back_populates="evaluacion", cascade="all, delete-orphan")
