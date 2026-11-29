"""
Pone al día los datos existentes con las reglas nuevas (ver Solv.auditoria.md).

Por defecto NO modifica nada: solo muestra un informe (modo simulación).
Para aplicar los cambios:

    docker exec bateria_backend python -m scripts.mantenimiento --aplicar

Pasos:
 1. Sincroniza las preguntas con los JSON oficiales (desactiva las huérfanas, p. ej. FA_90106).
 2. Re-sincroniza los datos demográficos de cada participante desde su Ficha de Datos Generales
    (corrige categorías duplicadas como "Soltero(a)" / "Soltero (a)" o "M" / "Masculino").
 3. Recalcula los resultados de todos los participantes con el motor corregido.
 4. Informa los participantes "completado" a los que les faltan respuestas válidas según la
    validación nueva (no se les cambia el estado automáticamente; revíselos en el Digitador).

Haga un backup antes de aplicar (backup.ps1).
"""
import argparse
import datetime
import sys
from collections import Counter

from app.calculations.calculator import calculate_participant_results
from app.calculations.dashboard_stats import get_years_range
from app.db.session import SessionLocal
from app.models.answer import Answer
from app.models.participant import Participant
from app.models.question import Question
from app.services.completitud import evaluar_completitud, resumen_faltantes
from app.services.questionnaire_service import seed_questions_from_json
from app.services.respuestas import validar_y_normalizar

CAMPOS = {2: "sexo", 4: "estado_civil", 5: "nivel_educativo", 13: "cargo", 16: "area", 17: "tipo_contrato"}


def main(aplicar: bool) -> int:
    db = SessionLocal()
    try:
        print("Modo:", "APLICAR CAMBIOS" if aplicar else "SIMULACIÓN (no se modifica nada; use --aplicar)")

        # 1. Preguntas
        activas_antes = {q.codigo for q in db.query(Question).filter(Question.activa.is_(True))}
        seed_questions_from_json(db) if aplicar else None
        if aplicar:
            activas_despues = {q.codigo for q in db.query(Question).filter(Question.activa.is_(True))}
            print(f"1. Preguntas desactivadas por no estar en los JSON: {sorted(activas_antes - activas_despues) or 'ninguna'}")
        else:
            huerfanas = sorted(c for c in activas_antes if "_" in c and c.split("_", 1)[1].isdigit() and int(c.split("_", 1)[1]) > 1000)
            print(f"1. Preguntas huérfanas que se desactivarían: {huerfanas or 'ninguna'}")

        # 2. Demografía desde la ficha
        cambios = Counter()
        ficha = {}
        for pid, q, valor in (db.query(Answer.participant_id, Question, Answer.value)
                              .join(Question, Answer.question_id == Question.id)
                              .filter(Question.forma == "datos_generales", Question.activa.is_(True))):
            ficha.setdefault(pid, {})[q.numero] = (q, valor)
        for p in db.query(Participant):
            f = ficha.get(p.id, {})
            for numero, campo in CAMPOS.items():
                if numero in f:
                    q, valor = f[numero]
                    normal, error = validar_y_normalizar(q, valor)
                    nuevo = normal if not error else valor
                    if getattr(p, campo) != nuevo:
                        cambios[campo] += 1
                        if aplicar:
                            setattr(p, campo, nuevo)
            if 3 in f:
                try:
                    edad = datetime.date.today().year - int(f[3][1])
                    if p.edad != edad:
                        cambios["edad"] += 1
                        if aplicar:
                            p.edad = edad
                except ValueError:
                    pass
            if 12 in f and p.tiempo_empresa != get_years_range(f[12][1]):
                cambios["tiempo_empresa"] += 1
                if aplicar:
                    p.tiempo_empresa = get_years_range(f[12][1])
        if aplicar:
            db.commit()
        print(f"2. Campos demográficos {'corregidos' if aplicar else 'a corregir'} desde la ficha: {dict(cambios) or 'ninguno'}")

        # 3. Recalcular
        participantes = db.query(Participant).order_by(Participant.id).all()
        if aplicar:
            errores = 0
            for p in participantes:
                try:
                    calculate_participant_results(p.id, db)
                except Exception as e:  # noqa: BLE001
                    db.rollback()
                    errores += 1
                    print(f"   Error recalculando participante {p.id}: {e}")
            print(f"3. Resultados recalculados: {len(participantes) - errores} participantes ({errores} con error)")
        else:
            print(f"3. Se recalcularían los resultados de {len(participantes)} participantes")

        # 4. Completados incompletos
        incompletos = []
        for p in participantes:
            if p.estado_evaluacion == "completado":
                comp = evaluar_completitud(p, db)
                if not comp["completo"]:
                    incompletos.append((p.id, p.cedula, resumen_faltantes(comp)))
        print(f"4. Participantes 'completado' con respuestas faltantes o no válidas: {len(incompletos)}")
        for pid, cedula, resumen in incompletos[:50]:
            print(f"   - id {pid} (cédula {cedula}): {resumen}")
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--aplicar", action="store_true", help="Aplicar los cambios (sin esto solo simula)")
    sys.exit(main(parser.parse_args().aplicar))
