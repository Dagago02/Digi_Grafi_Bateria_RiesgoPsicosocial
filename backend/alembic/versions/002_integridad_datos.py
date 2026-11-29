"""Integridad de datos: valores permitidos (CHECK) y resultados únicos

- Normaliza valores antiguos antes de crear las restricciones (para que la migración no falle):
  empresas 'activa'/'inactiva'/'archivada' -> 'activo'/'inactivo', etc.
- Elimina resultados duplicados (se pueden recalcular desde las respuestas originales).
- CHECK en estados de empresa, evaluación, participante, forma A/B y fechas de la evaluación.
- UNIQUE (participant_id, componente, tipo_resultado, nombre_target) en results.

Revision ID: 002_integridad_datos
Revises: 001_initial_schema
"""
from alembic import op

revision = "002_integridad_datos"
down_revision = "001_initial_schema"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 1. Normalizar datos existentes
    op.execute("UPDATE companies SET estado = 'activo' WHERE estado IS NULL OR lower(estado) IN ('activa', 'activo')")
    op.execute("UPDATE companies SET estado = 'inactivo' WHERE estado <> 'activo'")
    op.execute("UPDATE evaluations SET estado = 'activa' WHERE estado NOT IN ('activa', 'completada', 'archivada')")
    op.execute("UPDATE participants SET estado_evaluacion = 'en_progreso' "
               "WHERE estado_evaluacion NOT IN ('pendiente', 'en_progreso', 'completado')")
    op.execute("UPDATE participants SET tipo_forma = upper(tipo_forma) WHERE upper(tipo_forma) IN ('A', 'B')")
    op.execute("UPDATE participants SET tipo_forma = NULL WHERE tipo_forma NOT IN ('A', 'B')")
    op.execute("UPDATE evaluations SET fecha_fin = NULL WHERE fecha_fin < fecha_inicio")
    op.execute("""
        DELETE FROM results r USING results r2
        WHERE r.participant_id = r2.participant_id
          AND COALESCE(r.componente, '') = COALESCE(r2.componente, '')
          AND r.tipo_resultado = r2.tipo_resultado
          AND r.nombre_target = r2.nombre_target
          AND r.id < r2.id
    """)

    # 2. Restricciones
    op.create_check_constraint("ck_company_estado", "companies", "estado IN ('activo', 'inactivo')")
    op.create_check_constraint("ck_evaluation_estado", "evaluations", "estado IN ('activa', 'completada', 'archivada')")
    op.create_check_constraint("ck_evaluation_fechas", "evaluations",
                               "fecha_fin IS NULL OR fecha_inicio IS NULL OR fecha_fin >= fecha_inicio")
    op.create_check_constraint("ck_participant_estado", "participants",
                               "estado_evaluacion IN ('pendiente', 'en_progreso', 'completado')")
    op.create_check_constraint("ck_participant_forma", "participants", "tipo_forma IS NULL OR tipo_forma IN ('A', 'B')")
    op.create_unique_constraint("uq_result_participant_target", "results",
                                ["participant_id", "componente", "tipo_resultado", "nombre_target"])


def downgrade() -> None:
    op.drop_constraint("uq_result_participant_target", "results", type_="unique")
    op.drop_constraint("ck_participant_forma", "participants", type_="check")
    op.drop_constraint("ck_participant_estado", "participants", type_="check")
    op.drop_constraint("ck_evaluation_fechas", "evaluations", type_="check")
    op.drop_constraint("ck_evaluation_estado", "evaluations", type_="check")
    op.drop_constraint("ck_company_estado", "companies", type_="check")
