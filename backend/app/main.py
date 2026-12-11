import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

import app.models  # noqa: F401  (registra todos los modelos)
from app.calculations.version import ALGORITHM_VERSION
from app.core.config import settings
from app.api.endpoints import companies, evaluations, participants, questions, answers, results
from app.db.session import SessionLocal
from app.services.questionnaire_service import seed_questions_from_json

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("app")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # Sembrar las preguntas oficiales una sola vez al arrancar. Antes se sembraban "perezosamente"
    # en la primera petición y el Digitador pide 4 estructuras en paralelo: en una base nueva
    # varias peticiones intentaban insertar las mismas preguntas a la vez (error de clave única).
    db = SessionLocal()
    try:
        seed_questions_from_json(db)
    except Exception:  # noqa: BLE001 - la API debe arrancar aunque falle (p. ej. tests sin base)
        log.exception("No se pudieron sembrar las preguntas al arrancar")
    finally:
        db.close()
    yield


app = FastAPI(
    title="Batería de Riesgo Psicosocial API",
    openapi_url=f"{settings.API_V1_STR}/openapi.json",
    lifespan=lifespan,
)

if settings.CORS_ORIGINS:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[str(origin) for origin in settings.CORS_ORIGINS],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

app.include_router(companies.router, prefix=f"{settings.API_V1_STR}/companies", tags=["Companies"])
app.include_router(evaluations.router, prefix=f"{settings.API_V1_STR}/evaluations", tags=["Evaluations"])
app.include_router(participants.router, prefix=f"{settings.API_V1_STR}/participants", tags=["Participants"])
app.include_router(questions.router, prefix=f"{settings.API_V1_STR}/questions", tags=["Questions"])
app.include_router(answers.router, prefix=f"{settings.API_V1_STR}/answers", tags=["Answers"])
app.include_router(results.router, prefix=f"{settings.API_V1_STR}/results", tags=["Results"])


@app.get("/")
def read_root():
    return {"message": "Batería de Riesgo Psicosocial API"}


@app.get(f"{settings.API_V1_STR}/health", tags=["Health"])
def health_check():
    return {"status": "healthy", "algorithm_version": ALGORITHM_VERSION}
