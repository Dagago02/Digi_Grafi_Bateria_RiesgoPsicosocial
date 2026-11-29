"""Esquema inicial: companies, evaluations, participants, questions, answers, results

Antes esta migración no hacía nada (`pass`) y las tablas se creaban a mano con create_all(),
por lo que una instalación nueva arrancaba SIN tablas. Ahora crea el esquema tal como existía
en la versión original de la app (idéntico al de las bases ya instaladas).

Las bases existentes que no tenían tabla alembic_version se marcan ("stamp") en esta revisión
automáticamente por app/db/migrate.py, así que esta migración no se ejecuta sobre ellas.

Revision ID: 001_initial_schema
Revises:
Create Date: 2026-08-22
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = '001_initial_schema'
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _timestamps():
    return [
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    ]


def upgrade() -> None:
    op.create_table(
        "companies",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("nombre", sa.String(), nullable=False),
        sa.Column("NIT", sa.String(), nullable=False),
        sa.Column("email", sa.String()),
        sa.Column("telefono", sa.String()),
        sa.Column("direccion", sa.String()),
        sa.Column("estado", sa.String(), nullable=False),
        *_timestamps(),
    )
    op.create_index("ix_companies_id", "companies", ["id"])
    op.create_index("ix_companies_NIT", "companies", ["NIT"], unique=True)

    op.create_table(
        "questions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("codigo", sa.String(), nullable=False),
        sa.Column("texto", sa.String(), nullable=False),
        sa.Column("seccion", sa.String()),
        sa.Column("forma", sa.String(), nullable=False),
        sa.Column("numero", sa.Integer(), nullable=False),
        sa.Column("tipo_respuesta", sa.String(), nullable=False),
        sa.Column("opciones", sa.JSON()),
        sa.Column("activa", sa.Boolean(), nullable=False),
        *_timestamps(),
    )
    op.create_index("ix_questions_id", "questions", ["id"])
    op.create_index("ix_questions_codigo", "questions", ["codigo"], unique=True)

    op.create_table(
        "evaluations",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("empresa_id", sa.Integer(), sa.ForeignKey("companies.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("nombre", sa.String(), nullable=False),
        sa.Column("fecha_inicio", sa.Date()),
        sa.Column("fecha_fin", sa.Date()),
        sa.Column("estado", sa.String(), nullable=False),
        *_timestamps(),
    )
    op.create_index("ix_evaluations_id", "evaluations", ["id"])
    op.create_index("ix_evaluations_empresa_id", "evaluations", ["empresa_id"])

    op.create_table(
        "participants",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("empresa_id", sa.Integer(), sa.ForeignKey("companies.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("evaluacion_id", sa.Integer(), sa.ForeignKey("evaluations.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("cedula", sa.String(), nullable=False),
        sa.Column("nombres", sa.String(), nullable=False),
        sa.Column("apellidos", sa.String(), nullable=False),
        sa.Column("sexo", sa.String()),
        sa.Column("edad", sa.Integer()),
        sa.Column("estado_civil", sa.String()),
        sa.Column("nivel_educativo", sa.String()),
        sa.Column("cargo", sa.String()),
        sa.Column("area", sa.String()),
        sa.Column("tipo_contrato", sa.String()),
        sa.Column("tiempo_empresa", sa.String()),
        sa.Column("tipo_forma", sa.String()),
        sa.Column("estado_evaluacion", sa.String(), nullable=False),
        *_timestamps(),
        sa.UniqueConstraint("cedula", "evaluacion_id", name="uq_participant_cedula_evaluacion"),
    )
    op.create_index("ix_participants_id", "participants", ["id"])
    op.create_index("ix_participants_cedula", "participants", ["cedula"])
    op.create_index("ix_participants_empresa_id", "participants", ["empresa_id"])
    op.create_index("ix_participants_evaluacion_id", "participants", ["evaluacion_id"])
    op.create_index("ix_participant_empresa_evaluacion", "participants", ["empresa_id", "evaluacion_id"])

    op.create_table(
        "answers",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("participant_id", sa.Integer(), sa.ForeignKey("participants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("question_id", sa.Integer(), sa.ForeignKey("questions.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("value", sa.String(), nullable=False),
        *_timestamps(),
        sa.UniqueConstraint("participant_id", "question_id", name="uq_answer_participant_question"),
    )
    op.create_index("ix_answers_id", "answers", ["id"])
    op.create_index("ix_answers_participant_id", "answers", ["participant_id"])
    op.create_index("ix_answers_question_id", "answers", ["question_id"])
    op.create_index("ix_answer_participant_question", "answers", ["participant_id", "question_id"])

    op.create_table(
        "results",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("participant_id", sa.Integer(), sa.ForeignKey("participants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("tipo_resultado", sa.String(), nullable=False),
        sa.Column("nombre_target", sa.String(), nullable=False),
        sa.Column("componente", sa.String()),
        sa.Column("puntaje_bruto", sa.Float()),
        sa.Column("puntaje_transformado", sa.Float()),
        sa.Column("percentil", sa.Float()),
        sa.Column("nivel_riesgo", sa.String()),
        sa.Column("algorithm_version", sa.String(), nullable=False),
        sa.Column("calculated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_results_id", "results", ["id"])
    op.create_index("ix_results_participant_id", "results", ["participant_id"])
    op.create_index("ix_result_participant_tipo", "results", ["participant_id", "tipo_resultado", "nombre_target"])


def downgrade() -> None:
    op.drop_table('results')
    op.drop_table('answers')
    op.drop_table('participants')
    op.drop_table('evaluations')
    op.drop_table('questions')
    op.drop_table('companies')
