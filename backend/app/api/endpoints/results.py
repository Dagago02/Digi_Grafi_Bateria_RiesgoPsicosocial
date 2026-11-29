import logging
from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.answer import Answer
from app.models.participant import Participant
from app.models.evaluation import Evaluation
from app.models.result import Result
from app.schemas.result import ResultResponse, ParticipantResultsSummary, EvaluationSummaryResponse, RiskDistribution
from app.calculations.calculator import calculate_participant_results
from app.calculations.dashboard_stats import generate_dashboard_stats
from app.reports.excel_exporter import generate_evaluation_excel
from app.calculations.baremos_stats import calculate_baremos_por_departamento

log = logging.getLogger(__name__)
router = APIRouter()


def _participant_or_404(db: Session, participant_id: int) -> Participant:
    p = db.query(Participant).filter(Participant.id == participant_id).first()
    if not p:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Participante no encontrado.")
    return p


def _evaluation_or_404(db: Session, evaluation_id: int) -> Evaluation:
    ev = db.query(Evaluation).filter(Evaluation.id == evaluation_id).first()
    if not ev:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Evaluación no encontrada.")
    return ev


@router.post("/calculate/{participant_id}", response_model=List[ResultResponse])
def calculate_participant(participant_id: int, db: Session = Depends(get_db)):
    """Ejecuta el motor de cálculo oficial para las respuestas guardadas de un participante."""
    _participant_or_404(db, participant_id)
    try:
        return calculate_participant_results(participant_id, db)
    except Exception as e:  # noqa: BLE001
        log.exception("Error calculando participante %s", participant_id)
        raise HTTPException(status_code=500, detail=f"Error al calcular: {e}")


@router.post("/calculate-evaluation/{evaluation_id}", status_code=status.HTTP_200_OK)
def calculate_all_evaluation(evaluation_id: int, db: Session = Depends(get_db)):
    """Recalcula los resultados de todos los participantes de una evaluación."""
    _evaluation_or_404(db, evaluation_id)
    participants = db.query(Participant.id).filter(Participant.evaluacion_id == evaluation_id).all()
    procesados, errores = 0, []
    for (pid,) in participants:
        try:
            calculate_participant_results(pid, db)
            procesados += 1
        except Exception as e:  # noqa: BLE001
            db.rollback()
            log.exception("Error recalculando participante %s", pid)
            errores.append({"participant_id": pid, "error": str(e)})
    msg = f"Cálculo finalizado para {procesados} participantes de la evaluación."
    if errores:
        msg += f" {len(errores)} con error."
    return {"message": msg, "procesados": procesados, "errores": errores}


@router.get("/participant/{participant_id}", response_model=ParticipantResultsSummary)
def read_participant_results(participant_id: int, db: Session = Depends(get_db)):
    """
    Resultados guardados del participante (solo lectura).
    Antes este GET recalculaba y escribía en cada consulta; ahora el cálculo se hace al guardar
    respuestas o con "Recalcular". Solo si nunca se calculó y hay respuestas, se calcula una vez.
    """
    participant = _participant_or_404(db, participant_id)
    results = db.query(Result).filter(Result.participant_id == participant_id).order_by(Result.id).all()
    if not results and db.query(Answer.id).filter(Answer.participant_id == participant_id).first():
        results = calculate_participant_results(participant_id, db)

    return ParticipantResultsSummary(
        participant_id=participant.id,
        nombres=f"{participant.nombres} {participant.apellidos}",
        cedula=participant.cedula,
        tipo_forma=participant.tipo_forma or "A",
        estado_evaluacion=participant.estado_evaluacion,
        results=[ResultResponse.model_validate(r) for r in results],
    )


def _bucket(dist: RiskDistribution, nivel):
    if not nivel:
        return  # no calculable: no se cuenta
    n = nivel.lower()
    if "sin riesgo" in n or n == "muy bajo":
        dist.sin_riesgo += 1
    elif "muy alto" in n:
        dist.muy_alto += 1
    elif "alto" in n:
        dist.alto += 1
    elif "medio" in n:
        dist.medio += 1
    elif "bajo" in n:
        dist.bajo += 1


@router.get("/evaluation/{evaluation_id}/summary", response_model=EvaluationSummaryResponse)
def read_evaluation_summary(evaluation_id: int, db: Session = Depends(get_db)):
    """Distribución de niveles de riesgo (solo participantes completados)."""
    evaluation = _evaluation_or_404(db, evaluation_id)
    part_ids = [pid for (pid,) in db.query(Participant.id).filter(
        Participant.evaluacion_id == evaluation_id, Participant.estado_evaluacion == "completado")]
    results = db.query(Result).filter(Result.participant_id.in_(part_ids), Result.tipo_resultado == "general").all() if part_ids else []

    dists = {k: RiskDistribution() for k in ("total_general", "intralaboral", "extralaboral", "estres")}
    for r in results:
        # Antes se buscaba tipo_resultado "total:general", que nunca se guarda: siempre devolvía ceros
        if r.nombre_target in dists:
            _bucket(dists[r.nombre_target], r.nivel_riesgo)

    return EvaluationSummaryResponse(
        evaluation_id=evaluation.id,
        nombre=evaluation.nombre,
        total_participantes=len(part_ids),
        participantes_evaluados=len({r.participant_id for r in results if r.nivel_riesgo}),
        distribucion_general=dists["total_general"],
        distribucion_intralaboral=dists["intralaboral"],
        distribucion_extralaboral=dists["extralaboral"],
        distribucion_estres=dists["estres"],
    )


@router.get("/export/evaluation/{evaluation_id}/excel")
def export_evaluation_excel(evaluation_id: int, db: Session = Depends(get_db)):
    """Descarga la base de datos de la evaluación en Excel (.xlsx), solo participantes completados."""
    _evaluation_or_404(db, evaluation_id)
    excel_file = generate_evaluation_excel(evaluation_id, db)
    filename = f"Base_Datos_Riesgo_Psicosocial_Eval_{evaluation_id}.xlsx"
    return StreamingResponse(
        excel_file,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


@router.get("/evaluation/{evaluation_id}/dashboard-stats")
def get_evaluation_dashboard_stats(evaluation_id: int, db: Session = Depends(get_db)):
    """Estadísticas demográficas y de riesgo de la evaluación (solo participantes completados)."""
    _evaluation_or_404(db, evaluation_id)
    participants = db.query(Participant).filter(Participant.evaluacion_id == evaluation_id,
                                                Participant.estado_evaluacion == "completado").all()
    if not participants:
        raise HTTPException(status_code=404, detail="No hay participantes completados en esta evaluación.")
    results = db.query(Result).filter(Result.participant_id.in_([p.id for p in participants])).all()
    return generate_dashboard_stats(participants, results, db)


@router.get("/evaluation/{evaluation_id}/baremos-por-departamento")
def get_evaluation_baremos_departamento(evaluation_id: int, db: Session = Depends(get_db)):
    """Promedio del puntaje transformado por dimensión/dominio y departamento, clasificado con los baremos."""
    _evaluation_or_404(db, evaluation_id)
    return calculate_baremos_por_departamento(evaluation_id, db)


@router.get("/baremos-oficiales")
def get_baremos_oficiales():
    """
    Baremos oficiales del intralaboral (dimensiones, dominios y total) por forma, tal como los usa el motor.
    La página "Base Externa" los usa para clasificar promedios: así hay una sola fuente de baremos.
    Formato: {"A": {nombre: [[min, max, nivel], ...]}, "B": {...}}; el total va con la clave "total".
    """
    from app.calculations import intralaboral as I
    return {
        forma: {
            **getattr(I, f"BAREMOS_DIMENSIONES_FORMA_{forma}"),
            **getattr(I, f"BAREMOS_DOMINIOS_FORMA_{forma}"),
            "total": getattr(I, f"BAREMOS_TOTAL_FORMA_{forma}"),
        }
        for forma in ("A", "B")
    }
