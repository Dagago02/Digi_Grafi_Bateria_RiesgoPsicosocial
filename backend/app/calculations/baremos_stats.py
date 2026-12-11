"""
Semáforos por sección: promedio del puntaje transformado de cada factor, por sección y forma,
clasificado con los baremos oficiales. Tres tablas: intralaboral, extralaboral y estrés.

La columna TOTAL es el promedio de los promedios de las secciones (cada sección pesa igual, tenga las
personas que tenga), igual que la columna "Total" de official_data/Graficador.py:
`df['Total'] = df.mean(axis=1)`. Se promedia sin redondear y se redondea solo el resultado.
"""
from collections import defaultdict

from sqlalchemy.orm import Session

from app.calculations import estres, extralaboral, intralaboral
from app.calculations.risk_levels import classify_risk
from app.calculations.rounding import round1
from app.models.participant import Participant
from app.models.result import Result

TOTAL_INTRALABORAL = "PUNTAJE TOTAL del cuestionario de factores de riesgo psicosocial intralaboral"
TOTAL_EXTRALABORAL = "PUNTAJE TOTAL del cuestionario de factores de riesgo psicosocial extralaboral"
TOTAL_ESTRES = "PUNTAJE TOTAL de la evaluación de estrés"


def baremos_por_forma() -> dict:
    """
    {"A": {nombre de la fila: [(min, max, nivel), ...]}, "B": {...}} para las filas de los tres semáforos.
    Extralaboral y estrés: Forma A = jefes/profesionales/técnicos, Forma B = auxiliares/operarios.
    """
    def forma(f: str, extra: dict, est: list) -> dict:
        return {
            **getattr(intralaboral, f"BAREMOS_DIMENSIONES_FORMA_{f}"),
            **getattr(intralaboral, f"BAREMOS_DOMINIOS_FORMA_{f}"),
            TOTAL_INTRALABORAL: getattr(intralaboral, f"BAREMOS_TOTAL_FORMA_{f}"),
            **{k: v for k, v in extra.items() if k != "Total"},
            TOTAL_EXTRALABORAL: extra["Total"],
            TOTAL_ESTRES: est,
        }
    return {
        "A": forma("A", extralaboral.BAREMOS_GRUPO1, estres.BAREMOS_ESTRES_GRUPO1),
        "B": forma("B", extralaboral.BAREMOS_GRUPO2, estres.BAREMOS_ESTRES_GRUPO2),
    }


def _filas_intralaboral() -> list[tuple[str, bool]]:
    """(nombre, es_dominio) en el orden oficial; cada dominio seguido de sus dimensiones."""
    filas: dict[str, bool] = {}
    for dominio in intralaboral.DOMAINS_FORMA_A + intralaboral.DOMAINS_FORMA_B:
        filas.setdefault(dominio["name"], True)
        for dim in dominio["dimensions"]:
            filas.setdefault(dim, False)
    return [*filas.items(), (TOTAL_INTRALABORAL, False)]


def calculate_baremos_por_departamento(evaluation_id: int, db: Session) -> dict:
    participants = {p.id: p for p in db.query(Participant).filter(
        Participant.evaluacion_id == evaluation_id,
        Participant.estado_evaluacion == 'completado'
    )}
    if not participants:
        return {"departments": [], "rows": [], "extralaboral": [], "estres": []}

    def seccion(p: Participant) -> str:
        return (p.area or "").strip() or "No especificado"

    departments = sorted({seccion(p) for p in participants.values()})
    totales = {"intralaboral": TOTAL_INTRALABORAL, "extralaboral": TOTAL_EXTRALABORAL, "estres": TOTAL_ESTRES}

    # puntajes[fila][forma][sección] = [puntajes transformados]
    puntajes = defaultdict(lambda: {"A": defaultdict(list), "B": defaultdict(list)})
    for r in db.query(Result).filter(Result.participant_id.in_(list(participants))):
        p = participants[r.participant_id]
        forma = p.tipo_forma or "A"
        # se omiten los no calculables, los obsoletos (de otra forma) y el total general (intra + extra)
        if r.puntaje_transformado is None or r.componente not in (f"intralaboral_{forma}", "extralaboral", "estres"):
            continue
        fila = totales[r.nombre_target] if r.tipo_resultado == "general" else r.nombre_target
        puntajes[fila][forma][seccion(p)].append(r.puntaje_transformado)

    baremos = baremos_por_forma()

    def celda(promedio, nombre: str, forma: str) -> dict:
        if promedio is None:
            return {"score": None, "riskLevel": ""}
        score = round1(promedio)
        return {"score": score, "riskLevel": classify_risk(score, baremos[forma][nombre])}

    def fila(nombre: str, es_dominio: bool = False) -> dict:
        promedios = {f: {d: sum(v) / len(v) for d, v in puntajes[nombre][f].items()} for f in "AB"}
        total = {f: sum(p.values()) / len(p) if p else None for f, p in promedios.items()}
        return {
            "dimension": nombre,
            "isDomain": es_dominio,
            "values": {d: {f"forma{f}": celda(promedios[f].get(d), nombre, f) for f in "AB"} for d in departments},
            "total": {f"forma{f}": celda(total[f], nombre, f) for f in "AB"},
        }

    return {
        "departments": departments,
        "rows": [fila(*f) for f in _filas_intralaboral()],
        "extralaboral": [fila(d["name"]) for d in extralaboral.DIMENSIONS_EXTRALABORAL] + [fila(TOTAL_EXTRALABORAL)],
        "estres": [fila(TOTAL_ESTRES)],
    }
