from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base

from app.core.config import settings

# Sin "fallback" a SQLite: si el driver de PostgreSQL no está instalado la app debe fallar al arrancar
# (antes guardaba en silencio en un archivo local.db dentro del contenedor y los datos se perdían).
engine = create_engine(settings.DATABASE_URL, pool_pre_ping=True)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
