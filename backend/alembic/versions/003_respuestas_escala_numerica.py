"""Respuestas de escala guardadas como el número oficial

Las respuestas de intralaboral, extralaboral y estrés cargadas como texto ("Siempre", "A veces"...)
se convierten al valor numérico de la escala oficial, que es el que usan los botones del digitador.
Antes, esas respuestas no aparecían marcadas al abrir el participante (aunque sí se calculaban).
La conversión no cambia ningún resultado: el motor da el mismo puntaje al texto y al número.
Los valores no reconocidos (p. ej. "Casi nunca" en estrés, que no es opción oficial) no se tocan.

Revision ID: 003_respuestas_escala_numerica
Revises: 002_integridad_datos
"""
import sqlalchemy as sa
from alembic import op

from app.calculations.likert import likert_frequency_0_3, likert_frequency_0_4

revision = "003_respuestas_escala_numerica"
down_revision = "002_integridad_datos"
branch_labels = None
depends_on = None

_GRUPOS = [
    (("A", "B", "extralaboral"), likert_frequency_0_4),
    (("estres",), likert_frequency_0_3),
]


def upgrade():
    conn = op.get_bind()
    for formas, convertir in _GRUPOS:
        filtro = ("a.question_id IN (SELECT id FROM questions WHERE forma IN :formas "
                  "AND codigo NOT LIKE '%FILTRO%')")
        valores = conn.execute(
            sa.text(f"SELECT DISTINCT a.value FROM answers a WHERE {filtro}").bindparams(
                sa.bindparam("formas", expanding=True)),
            {"formas": list(formas)},
        ).scalars().all()
        for viejo in valores:
            n = convertir(viejo)
            if n is None or str(n) == viejo:
                continue
            conn.execute(
                sa.text(f"UPDATE answers SET value = :nuevo WHERE value = :viejo AND "
                        f"{filtro.replace('a.question_id', 'question_id')}").bindparams(
                    sa.bindparam("formas", expanding=True)),
                {"nuevo": str(n), "viejo": viejo, "formas": list(formas)},
            )


def downgrade():
    # Conversión sin pérdida de información (el texto original es equivalente al número); no se revierte.
    pass
