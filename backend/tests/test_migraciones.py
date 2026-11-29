"""
Migraciones de base de datos (solo PostgreSQL: requiere TEST_DATABASE_URL apuntando a una base de PRUEBAS;
el test BORRA todo el esquema public).

Verifica:
  1. Instalación nueva: las migraciones crean exactamente el esquema de los modelos.
  2. Base antigua (creada sin Alembic, como la que ya está instalada): se marca y se actualiza
     sin perder datos, normalizando valores antiguos y eliminando resultados duplicados.
  3. Las restricciones nuevas rechazan datos inválidos.
"""
import os

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import IntegrityError

from app.db import migrate
from app.db.session import Base
import app.models  # noqa: F401

URL = os.environ.get("TEST_DATABASE_URL", "")
pytestmark = pytest.mark.skipif(not URL.startswith("postgresql"), reason="requiere TEST_DATABASE_URL de PostgreSQL")


@pytest.fixture()
def eng():
    e = create_engine(URL)
    with e.begin() as c:
        c.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public;"))
    yield e
    e.dispose()


def _diferencias(e):
    with e.connect() as c:
        diffs = compare_metadata(MigrationContext.configure(c), Base.metadata)
    # Diferencias cosméticas que no afectan el funcionamiento
    return [d for d in diffs if not (isinstance(d, tuple) and d[0] in ("modify_default",))]


def test_instalacion_nueva_crea_el_esquema_de_los_modelos(eng):
    migrate.run_migrations(URL)
    insp = inspect(eng)
    assert {"companies", "evaluations", "participants", "questions", "answers", "results", "alembic_version"} <= set(insp.get_table_names())
    with eng.connect() as c:
        assert c.execute(text("SELECT version_num FROM alembic_version")).scalar() == "003_respuestas_escala_numerica"
    assert _diferencias(eng) == []
    migrate.run_migrations(URL)  # idempotente


def test_base_antigua_sin_alembic_se_actualiza_sin_perder_datos(eng):
    cfg = migrate._config(URL)
    command.upgrade(cfg, "001_initial_schema")
    with eng.begin() as c:
        c.execute(text("DROP TABLE alembic_version"))  # así quedó la base instalada originalmente
        c.execute(text("""INSERT INTO companies (id, nombre, "NIT", estado) VALUES (1, 'Vieja', '900', 'activa'), (2, 'Otra', '901', 'archivada')"""))
        c.execute(text("INSERT INTO evaluations (id, empresa_id, nombre, estado) VALUES (1, 1, 'E', 'activa')"))
        c.execute(text("""INSERT INTO participants (id, empresa_id, evaluacion_id, cedula, nombres, apellidos, tipo_forma, estado_evaluacion)
                          VALUES (1, 1, 1, '1', 'Ñandú', 'Peña', 'a', 'completado'), (2, 1, 1, '2', 'B', 'C', 'X', 'raro')"""))
        for i in range(2):  # resultado duplicado
            c.execute(text("""INSERT INTO results (participant_id, tipo_resultado, nombre_target, componente, algorithm_version)
                              VALUES (1, 'general', 'estres', 'estres', '1.0.0')"""))

    migrate.run_migrations(URL)

    with eng.connect() as c:
        assert c.execute(text("SELECT version_num FROM alembic_version")).scalar() == "003_respuestas_escala_numerica"
        assert dict(c.execute(text('SELECT id, estado FROM companies')).all()) == {1: "activo", 2: "inactivo"}
        part = {r[0]: r[1:] for r in c.execute(text("SELECT id, tipo_forma, estado_evaluacion, nombres FROM participants"))}
        assert part[1] == ("A", "completado", "Ñandú")
        assert part[2] == (None, "en_progreso", "B")
        assert c.execute(text("SELECT count(*) FROM results")).scalar() == 1
    assert _diferencias(eng) == []


def test_restricciones_rechazan_datos_invalidos(eng):
    migrate.run_migrations(URL)
    with eng.begin() as c:
        c.execute(text("""INSERT INTO companies (id, nombre, "NIT", estado) VALUES (1, 'X', '1', 'activo')"""))
        c.execute(text("INSERT INTO evaluations (id, empresa_id, nombre, estado) VALUES (1, 1, 'E', 'activa')"))
        c.execute(text("""INSERT INTO participants (id, empresa_id, evaluacion_id, cedula, nombres, apellidos, estado_evaluacion)
                          VALUES (1, 1, 1, '1', 'a', 'b', 'pendiente')"""))
    malos = [
        """INSERT INTO companies (nombre, "NIT", estado) VALUES ('Y', '2', 'borrada')""",
        "INSERT INTO evaluations (empresa_id, nombre, estado) VALUES (1, 'E2', 'cerrada')",
        "INSERT INTO evaluations (empresa_id, nombre, estado, fecha_inicio, fecha_fin) VALUES (1, 'E3', 'activa', '2026-05-01', '2026-01-01')",
        """INSERT INTO participants (empresa_id, evaluacion_id, cedula, nombres, apellidos, tipo_forma, estado_evaluacion)
           VALUES (1, 1, '2', 'a', 'b', 'C', 'pendiente')""",
        """INSERT INTO participants (empresa_id, evaluacion_id, cedula, nombres, apellidos, estado_evaluacion)
           VALUES (1, 1, '3', 'a', 'b', 'listo')""",
    ]
    for sql in malos:
        with pytest.raises(IntegrityError):
            with eng.begin() as c:
                c.execute(text(sql))
    with eng.begin() as c:
        c.execute(text("""INSERT INTO results (participant_id, tipo_resultado, nombre_target, componente, algorithm_version)
                          VALUES (1, 'general', 'estres', 'estres', '1')"""))
    with pytest.raises(IntegrityError):
        with eng.begin() as c:
            c.execute(text("""INSERT INTO results (participant_id, tipo_resultado, nombre_target, componente, algorithm_version)
                              VALUES (1, 'general', 'estres', 'estres', '1')"""))


def test_respuestas_de_texto_se_convierten_al_numero_de_la_escala(eng):
    """Migración 003: las respuestas cargadas como texto se muestran marcadas en el digitador."""
    cfg = migrate._config(URL)
    command.upgrade(cfg, "002_integridad_datos")
    preguntas = [(1, "FA_1", "A", 1), (2, "FB_2", "B", 2), (3, "EX_3", "extralaboral", 3), (4, "ES_4", "estres", 4),
                 (5, "ES_5", "estres", 5), (6, "FA_FILTRO_90106", "A", 90106), (7, "DG_2", "datos_generales", 2)]
    respuestas = {1: "Siempre", 2: "A veces", 3: "casi nunca", 4: "A veces", 5: "Casi nunca", 6: "Si", 7: "Nunca"}
    with eng.begin() as c:
        c.execute(text("""INSERT INTO companies (id, nombre, "NIT", estado) VALUES (1, 'X', '1', 'activo')"""))
        c.execute(text("INSERT INTO evaluations (id, empresa_id, nombre, estado) VALUES (1, 1, 'E', 'activa')"))
        c.execute(text("""INSERT INTO participants (id, empresa_id, evaluacion_id, cedula, nombres, apellidos, estado_evaluacion)
                          VALUES (1, 1, 1, '1', 'a', 'b', 'en_progreso')"""))
        for qid, cod, forma, num in preguntas:
            c.execute(text("INSERT INTO questions (id, codigo, texto, forma, numero, tipo_respuesta, activa) "
                           "VALUES (:i, :c, 't', :f, :n, 'x', true)"), {"i": qid, "c": cod, "f": forma, "n": num})
        for qid, v in respuestas.items():
            c.execute(text("INSERT INTO answers (participant_id, question_id, value) VALUES (1, :q, :v)"), {"q": qid, "v": v})

    migrate.run_migrations(URL)

    with eng.connect() as c:
        guardado = dict(c.execute(text("SELECT question_id, value FROM answers")).all())
    assert guardado == {
        1: "4",           # Siempre (escala 0-4)
        2: "2",           # "A veces" = Algunas veces
        3: "1",           # Casi nunca, sin importar mayúsculas
        4: "1",           # estrés: A veces = 1 (escala 0-3)
        5: "Casi nunca",  # no es opción oficial del estrés: no se toca (sigue siendo dato perdido)
        6: "Si",          # pregunta filtro: no se toca
        7: "Nunca",       # ficha de datos generales: no se toca
    }
