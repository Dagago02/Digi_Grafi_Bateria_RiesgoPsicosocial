import json
import logging
import os
from functools import lru_cache
from pathlib import Path

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.question import Question

log = logging.getLogger(__name__)

# forma -> (archivo JSON oficial, prefijo del código de pregunta)
FORMAS = {
    "A": ("cuestionario_intralaboral_forma_a.json", "FA"),
    "B": ("cuestionario_intralaboral_forma_b.json", "FB"),
    "extralaboral": ("cuestionario_factores_extralaborales.json", "EXT"),
    "estres": ("cuestionario_estres.json", "EST"),
    "datos_generales": ("ficha_datos_generales.json", "DG"),
}


def canonicalize_forma(forma: str) -> str:
    return forma


def find_official_data_dir() -> Path:
    env_dir = os.environ.get("OFFICIAL_DATA_DIR")
    if env_dir and Path(env_dir).exists():
        return Path(env_dir)
    here = Path(__file__).resolve()
    candidates = [
        here.parents[3] / "official_data",
        here.parents[2] / "official_data",
        Path("/app/official_data"),
        Path("./official_data"),
        Path("../official_data"),
    ]
    for c in candidates:
        if (c / "cuestionario_intralaboral_forma_a.json").exists():
            return c
    return candidates[0]


def get_official_data_path(filename: str) -> Path:
    return find_official_data_dir() / filename


@lru_cache(maxsize=None)
def _load_json_cached(filename: str) -> str:
    path = get_official_data_path(filename)
    if not path.exists():
        raise FileNotFoundError(f"Archivo de datos no encontrado: {filename}")
    return path.read_text(encoding="utf-8")


def load_questionnaire(forma: str) -> dict:
    """Devuelve una COPIA nueva del JSON oficial (se puede modificar sin afectar la caché)."""
    if forma not in FORMAS:
        raise ValueError(f"Forma no válida: {forma}")
    return json.loads(_load_json_cached(FORMAS[forma][0]))


def filter_sections(forma: str) -> dict[int, list[int]]:
    """{numero_pregunta_filtro: [números de los ítems que dependen de ese filtro]} (solo intralaboral)."""
    if forma not in ("A", "B"):
        return {}
    out = {}
    for sec in load_questionnaire(forma).get("secciones", []):
        if "condicional" in sec:
            out[sec["condicional"]["id_filtro"]] = [q["id"] for q in sec.get("preguntas", [])]
    return out


def _expected_questions():
    """Genera (codigo, datos) de todas las preguntas definidas en los JSON oficiales."""
    for forma, (filename, prefix) in FORMAS.items():
        try:
            data = load_questionnaire(forma)
        except FileNotFoundError:
            log.warning("No existe el archivo oficial %s", filename)
            continue
        escala = data.get("escala_respuesta") or []
        if "secciones" in data:
            for sec in data["secciones"]:
                seccion = sec.get("nombre", "")
                for q in sec.get("preguntas", []):
                    opciones = q.get("opciones") or escala
                    tipo = "likert5" if len(opciones) == 5 else ("likert4" if len(opciones) == 4 else "opcion_unica")
                    yield f"{prefix}_{q['id']}", dict(texto=q["texto"], seccion=seccion, forma=forma,
                                                      numero=q["id"], tipo_respuesta=tipo, opciones=opciones)
                if "condicional" in sec:
                    cond = sec["condicional"]
                    yield f"{prefix}_FILTRO_{cond['id_filtro']}", dict(
                        texto=cond["pregunta_filtro"], seccion=seccion, forma=forma, numero=cond["id_filtro"],
                        tipo_respuesta=cond.get("tipo_filtro", "si_no"),
                        opciones=[{"label": "Si", "value": "Si"}, {"label": "No", "value": "No"}])
        else:
            for q in data.get("preguntas", []):
                opciones = q.get("opciones") or escala
                tipo = q.get("tipo") or ("likert5" if len(opciones) == 5 else "likert4" if len(opciones) == 4 else "opcion_unica")
                yield f"{prefix}_{q['id']}", dict(texto=q["texto"], seccion=q.get("seccion"), forma=forma,
                                                  numero=q["id"], tipo_respuesta=tipo, opciones=opciones)


def seed_questions_from_json(db: Session) -> int:
    """
    Sincroniza de forma idempotente la tabla questions con los JSON oficiales.
    - Crea las preguntas nuevas y actualiza texto/sección/opciones de las existentes.
    - DESACTIVA (activa=False) las preguntas que ya no están en los JSON: antes quedaban
      activas preguntas huérfanas de versiones anteriores (p. ej. FA_90106) que compartían
      número con las preguntas filtro.
    Devuelve el número de preguntas activas.
    """
    expected = dict(_expected_questions())
    existing = {q.codigo: q for q in db.query(Question).all()}

    for codigo, datos in expected.items():
        q = existing.get(codigo)
        if q is None:
            db.add(Question(codigo=codigo, activa=True, **datos))
        else:
            q.texto = datos["texto"]
            q.seccion = datos["seccion"]
            q.opciones = datos["opciones"]
            q.tipo_respuesta = datos["tipo_respuesta"]
            q.activa = True

    formas_gestionadas = set(FORMAS)
    for codigo, q in existing.items():
        if codigo not in expected and q.forma in formas_gestionadas and q.activa:
            log.info("Desactivando pregunta que ya no está en los JSON oficiales: %s", codigo)
            q.activa = False

    try:
        db.commit()
    except IntegrityError:
        # Otra petición sembró al mismo tiempo (p. ej. varias pestañas): no es un error.
        db.rollback()
    return len(expected)


def ensure_questions_seeded(db: Session) -> None:
    """Siembra las preguntas solo si faltan (barato de llamar en cada petición)."""
    if db.query(Question.id).filter(Question.activa.is_(True)).count() < sum(1 for _ in _expected_questions()):
        seed_questions_from_json(db)


def get_questionnaire_structure(forma: str, db: Session) -> dict:
    """
    Estructura del cuestionario (nombre, instrucciones, escala y preguntas) desde el JSON oficial,
    con el id de base de datos de cada pregunta en `db_id` y el de cada filtro en `id_filtro`.
    """
    if forma not in FORMAS:
        raise ValueError(f"Forma no válida: {forma}")
    data = load_questionnaire(forma)
    prefix = FORMAS[forma][1]
    ids = {q.codigo: q.id for q in db.query(Question).filter(Question.forma == forma, Question.activa.is_(True))}

    if "secciones" in data:
        for sec in data["secciones"]:
            if "condicional" in sec:
                cond_qid = ids.get(f"{prefix}_FILTRO_{sec['condicional']['id_filtro']}")
                if cond_qid is None:
                    raise ValueError(f"La pregunta filtro de '{sec.get('nombre')}' no está cargada en la base")
                sec["condicional"]["id_filtro"] = cond_qid
            for q in sec.get("preguntas", []):
                q["db_id"] = ids.get(f"{prefix}_{q['id']}")
    else:
        for q in data.get("preguntas", []):
            q["db_id"] = ids.get(f"{prefix}_{q['id']}")
    return data
