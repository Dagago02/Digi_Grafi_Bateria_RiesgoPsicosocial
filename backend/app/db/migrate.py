"""
Aplica las migraciones de Alembic al arrancar el backend (lo llama el Dockerfile).

- Base nueva (sin tablas): crea todo el esquema (001) y las restricciones (002).
- Base antigua creada con create_all() y SIN tabla alembic_version: se marca como 001
  (el esquema ya existe) y luego se aplica 002.
- Base ya migrada: aplica solo lo que falte.

Reintenta la conexión unos segundos por si PostgreSQL aún no está listo.
"""
import logging
import sys
import time
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect
from sqlalchemy.engine import Engine

log = logging.getLogger("migrate")
BACKEND_DIR = Path(__file__).resolve().parents[2]


def _config(url: str) -> Config:
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    cfg.set_main_option("sqlalchemy.url", url.replace("%", "%%"))
    cfg.attributes["skip_logging_config"] = True
    return cfg


def _wait_for_db(engine: Engine, intentos: int = 30) -> None:
    for i in range(intentos):
        try:
            with engine.connect():
                return
        except Exception as e:  # noqa: BLE001
            log.warning("Base de datos no disponible (%s/%s): %s", i + 1, intentos, e)
            time.sleep(2)
    raise RuntimeError("No fue posible conectar con la base de datos")


def run_migrations(url: str = None) -> None:
    if url is None:
        from app.core.config import settings
        url = settings.DATABASE_URL
    engine = create_engine(url, pool_pre_ping=True)
    _wait_for_db(engine)
    cfg = _config(url)
    tablas = set(inspect(engine).get_table_names())
    engine.dispose()
    if "companies" in tablas and "alembic_version" not in tablas:
        log.info("Base existente sin control de versiones: se marca como 001_initial_schema")
        command.stamp(cfg, "001_initial_schema")
    command.upgrade(cfg, "head")
    log.info("Migraciones aplicadas")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, stream=sys.stdout)
    run_migrations()
