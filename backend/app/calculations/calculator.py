import datetime
from typing import List, Dict

from sqlalchemy.orm import Session

from app.models.participant import Participant
from app.models.answer import Answer
from app.models.question import Question
from app.models.result import Result
from app.calculations.version import ALGORITHM_VERSION
from app.calculations.intralaboral import calculate_intralaboral
from app.calculations.extralaboral import calculate_extralaboral
from app.calculations.estres import calculate_estres
from app.calculations.risk_levels import classify_risk
from app.calculations.rounding import transformar

BAREMOS_TOTAL_GENERAL_FORMA_A = [(0.0, 18.8, "Sin riesgo o riesgo despreciable"), (18.9, 24.4, "Riesgo bajo"), (24.5, 29.5, "Riesgo medio"), (29.6, 35.4, "Riesgo alto"), (35.5, 100.0, "Riesgo muy alto")]
BAREMOS_TOTAL_GENERAL_FORMA_B = [(0.0, 19.9, "Sin riesgo o riesgo despreciable"), (20.0, 24.8, "Riesgo bajo"), (24.9, 29.5, "Riesgo medio"), (29.6, 35.4, "Riesgo alto"), (35.5, 100.0, "Riesgo muy alto")]


def collect_answers(participant: Participant, db: Session):
    """
    Agrupa las respuestas del participante por cuestionario y número de pregunta.

    - Solo preguntas ACTIVAS (las que ya no están en los JSON oficiales se desactivan en el seed).
    - Para el intralaboral solo se toman las preguntas de la forma ACTUAL del participante:
      los números 1..97 existen en ambas formas y antes se mezclaban si se cambiaba de forma.
    """
    forma = participant.tipo_forma or "A"
    rows = (
        db.query(Answer, Question)
        .join(Question, Answer.question_id == Question.id)
        .filter(Answer.participant_id == participant.id, Question.activa.is_(True))
        .all()
    )
    intra: Dict[int, str] = {}
    extra: Dict[int, str] = {}
    estres: Dict[int, str] = {}
    for ans, q in rows:
        if q.forma == forma:
            intra[q.numero] = ans.value
        elif q.forma == "extralaboral":
            extra[q.numero] = ans.value
        elif q.forma == "estres":
            estres[q.numero] = ans.value
    return intra, extra, estres


def calculate_participant_results(participant_id: int, db: Session) -> List[Result]:
    """
    Recalcula TODOS los resultados del participante a partir de sus respuestas originales.

    Los resultados anteriores se borran y se insertan de nuevo dentro de la misma transacción,
    así no quedan resultados obsoletos (p. ej. dimensiones de Forma A tras cambiar a Forma B).
    Las dimensiones que no cumplen el mínimo de ítems se guardan con puntajes y nivel en NULL.
    """
    # Bloquea la fila del participante hasta el commit (PostgreSQL): dos guardados simultáneos del
    # mismo participante se procesan uno detrás de otro en vez de chocar al borrar/insertar resultados.
    participant = db.query(Participant).filter(Participant.id == participant_id).with_for_update().first()
    if not participant:
        raise ValueError(f"Participante id {participant_id} no existe")

    forma = participant.tipo_forma or "A"
    grupo_ocupacional = 1 if forma == "A" else 2
    comp_intra = f"intralaboral_{forma}"

    answers_intra, answers_extra, answers_estres = collect_answers(participant, db)

    res_intra = calculate_intralaboral(answers_intra, forma)
    res_extra = calculate_extralaboral(answers_extra, grupo_ocupacional)
    res_estres = calculate_estres(answers_estres, grupo_ocupacional)

    # Total general (Intralaboral + Extralaboral): solo si ambos totales son válidos
    raw_i = res_intra["total"]["puntaje_bruto"]
    raw_e = res_extra["total"]["puntaje_bruto"]
    if raw_i is None or raw_e is None:
        total_general = (None, None, None)
    else:
        raw_g = raw_i + raw_e
        t_g = transformar(raw_g, 616.0 if forma == "A" else 512.0)
        baremo = BAREMOS_TOTAL_GENERAL_FORMA_A if forma == "A" else BAREMOS_TOTAL_GENERAL_FORMA_B
        total_general = (raw_g, t_g, classify_risk(t_g, baremo))

    nuevos: List[Result] = []
    ahora = datetime.datetime.now(datetime.timezone.utc)

    def add(tipo: str, nombre: str, comp: str, d: dict):
        nuevos.append(Result(
            participant_id=participant_id,
            tipo_resultado=tipo,
            nombre_target=nombre,
            componente=comp,
            puntaje_bruto=d["puntaje_bruto"],
            puntaje_transformado=d["puntaje_transformado"],
            nivel_riesgo=d["nivel_riesgo"],
            algorithm_version=ALGORITHM_VERSION,
            calculated_at=ahora,
        ))

    for name, d in res_intra["dimensiones"].items():
        add("dimension", name, comp_intra, d)
    for name, d in res_intra["dominios"].items():
        add("dominio", name, comp_intra, d)
    add("general", "intralaboral", comp_intra, res_intra["total"])
    for name, d in res_extra["dimensiones"].items():
        add("dimension", name, "extralaboral", d)
    add("general", "extralaboral", "extralaboral", res_extra["total"])
    add("general", "estres", "estres", res_estres["total"])
    add("general", "total_general", "general", dict(zip(("puntaje_bruto", "puntaje_transformado", "nivel_riesgo"), total_general)))

    try:
        db.query(Result).filter(Result.participant_id == participant_id).delete(synchronize_session=False)
        db.add_all(nuevos)
        db.flush()  # asigna los id
        for r in nuevos:
            db.expunge(r)  # conservar los valores tras el commit sin volver a leerlos de la base
        db.commit()
    except Exception:
        db.rollback()
        raise
    return nuevos
