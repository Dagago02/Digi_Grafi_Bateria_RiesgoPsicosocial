"""
Segunda auditoría: pruebas profundas de los cambios de Solv.auditoria.md.

- Reglas de invalidación del manual (ítems faltantes, tolerancia de 1 ítem, filtros).
- Validación de valores de entrada y normalización.
- Completitud y estados del participante.
- Reglas de negocio y errores claros (sin 500).
- Dashboard / Excel con resultados no calculables.
- Concurrencia (dos guardados simultáneos) y volumen.

Usa la misma infraestructura que test_flujo_completo.py (SQLite temporal o TEST_DATABASE_URL).
"""
import io
import random
import sys
import threading
import time
from pathlib import Path

import openpyxl
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import referencia_oficial as ref  # noqa: E402
import test_flujo_completo as tf  # noqa: E402
from test_flujo_completo import engine, client  # noqa: E402,F401  (fixtures)

from app.calculations import intralaboral as intra  # noqa: E402
from app.calculations import extralaboral as extra  # noqa: E402
from app.calculations import estres  # noqa: E402
from app.calculations.risk_levels import classify_risk  # noqa: E402
from app.calculations.rounding import round1  # noqa: E402

API = tf.API


@pytest.fixture(scope="module", autouse=True)
def _limpiar_cache_estructuras():
    tf._estructuras.clear()  # los ids de BD cambian entre módulos
    yield
    tf._estructuras.clear()


def _todo(n, valor="2"):
    return {i: valor for i in range(1, n + 1)}


# =========================================================================== 1. Reglas de invalidación (motor)
class TestItemsFaltantes:
    def test_dimension_que_tolera_un_faltante_se_calcula_con_los_respondidos(self):
        ans = _todo(123)
        ans[90106] = ans[90115] = "Si"
        del ans[63]  # Características del liderazgo admite 1 faltante
        d = intra.calculate_intralaboral(ans, "A")["dimensiones"]["Características del liderazgo"]
        assert d["puntaje_bruto"] == 12 * 2  # 12 ítems respondidos con "Algunas veces" = 2
        assert d["puntaje_transformado"] == round1(24 / 52 * 100)

    def test_dos_faltantes_invalidan_dimension_dominio_y_total(self):
        ans = _todo(123)
        ans[90106] = ans[90115] = "Si"
        del ans[63], ans[64]
        r = intra.calculate_intralaboral(ans, "A")
        assert r["dimensiones"]["Características del liderazgo"]["puntaje_transformado"] is None
        assert r["dimensiones"]["Características del liderazgo"]["nivel_riesgo"] is None
        assert r["dominios"]["Liderazgo y relaciones sociales en el trabajo"]["puntaje_transformado"] is None
        assert r["dominios"]["Control sobre el trabajo"]["puntaje_transformado"] is not None  # otros dominios siguen
        assert r["total"]["puntaje_bruto"] is None

    def test_dimension_que_no_tolera_faltantes(self):
        ans = _todo(123)
        ans[90106] = ans[90115] = "Si"
        del ans[90]  # Retroalimentación del desempeño: todos obligatorios
        r = intra.calculate_intralaboral(ans, "A")
        assert r["dimensiones"]["Retroalimentación del desempeño"]["puntaje_transformado"] is None

    def test_valor_no_valido_cuenta_como_faltante(self):
        ans = _todo(97)
        ans[90089] = "Si"
        ans[41] = "7"
        assert intra.calculate_intralaboral(ans, "B")["dimensiones"]["Claridad de rol"]["nivel_riesgo"] is None

    def test_filtro_no_da_cero_aunque_no_haya_items(self):
        ans = {i: v for i, v in _todo(123).items() if not 106 <= i <= 123}
        ans[90106] = ans[90115] = "No"
        r = intra.calculate_intralaboral(ans, "A")
        assert r["dimensiones"]["Demandas emocionales"]["puntaje_transformado"] == 0.0
        assert r["dimensiones"]["Relación con los colaboradores"]["puntaje_transformado"] == 0.0
        assert r["total"]["puntaje_transformado"] is not None

    def test_filtro_sin_responder_y_sin_items_no_es_cero(self):
        ans = {i: v for i, v in _todo(123).items() if not 106 <= i <= 114}
        r = intra.calculate_intralaboral(ans, "A")
        assert r["dimensiones"]["Demandas emocionales"]["puntaje_transformado"] is None

    def test_extralaboral_vivienda_tolera_uno(self):
        ans = _todo(31)
        del ans[5]
        r = extra.calculate_extralaboral(ans, 1)
        assert r["dimensiones"]["Características de la vivienda y de su entorno"]["puntaje_bruto"] is not None
        del ans[6]
        r = extra.calculate_extralaboral(ans, 1)
        assert r["dimensiones"]["Características de la vivienda y de su entorno"]["puntaje_bruto"] is None
        assert r["total"]["puntaje_bruto"] is None

    def test_estres_exige_los_31(self):
        ans = _todo(31, "1")
        assert estres.calculate_estres(ans)["total"]["puntaje_transformado"] is not None
        del ans[31]
        assert estres.calculate_estres(ans)["total"]["puntaje_transformado"] is None

    def test_estres_rechaza_casi_nunca(self):
        ans = _todo(31, "1")
        ans[5] = "Casi nunca"  # no es opción del cuestionario de estrés
        assert estres.calculate_estres(ans)["total"]["nivel_riesgo"] is None

    def test_classify_risk_fuera_de_rango_es_error(self):
        tabla = intra.BAREMOS_TOTAL_FORMA_A
        assert classify_risk(None, tabla) is None
        with pytest.raises(ValueError):
            classify_risk(100.2, tabla)
        with pytest.raises(ValueError):
            classify_risk(-0.5, tabla)

    @pytest.mark.parametrize("valor,esperado", [(6.25, 6.3), (31.25, 31.3), (56.25, 56.3), (18.75, 18.8),
                                                 (2.675, 2.7), (0.05, 0.1), (99.95, 100.0), (60.71428, 60.7)])
    def test_redondeo_half_up(self, valor, esperado):
        assert round1(valor) == esperado == ref.round1(valor)


# =========================================================================== 2. Validación de entrada (API)
def _qid(client, forma, numero):
    st = tf.estructura(client, forma)
    preguntas = [q for s in st.get("secciones", []) for q in s["preguntas"]] + st.get("preguntas", [])
    return next(q["db_id"] for q in preguntas if q["id"] == numero)


def _filtro_id(client, forma, palabra):
    st = tf.estructura(client, forma)
    return next(s["condicional"]["id_filtro"] for s in st["secciones"]
                if "condicional" in s and palabra in s["condicional"]["pregunta_filtro"].lower())


def _post(client, pid, answers, estado=None):
    body = {"participant_id": pid, "answers": [{"question_id": k, "value": v} for k, v in answers.items()]}
    if estado:
        body["estado_evaluacion"] = estado
    return client.post(f"{API}/answers/batch", json=body)


@pytest.fixture()
def participante(client):
    emp, ev = tf.crear_empresa_y_evaluacion(client)
    pid, _ = tf.crear_participante(client, emp, ev, "A")
    return pid


class TestValidacion:
    @pytest.mark.parametrize("forma,numero,valor,ok", [
        ("A", 1, "4", True), ("A", 1, "Casi nunca", True), ("A", 1, "casi siempre", True), ("A", 1, "5", False),
        ("A", 1, "si", False), ("extralaboral", 1, "0", True), ("extralaboral", 1, "-1", False),
        ("estres", 1, "3", True), ("estres", 1, "A veces", True), ("estres", 1, "4", False), ("estres", 1, "Casi nunca", False),
        ("datos_generales", 3, "1985", True), ("datos_generales", 3, "35", False), ("datos_generales", 3, "abc", False),
        ("datos_generales", 18, "8", True), ("datos_generales", 18, "30", False), ("datos_generales", 10, "-2", False),
        ("datos_generales", 2, "Femenino", True), ("datos_generales", 2, "F", False),
        ("datos_generales", 1, "Ana María Núñez", True),
    ])
    def test_valores(self, client, participante, forma, numero, valor, ok):
        r = _post(client, participante, {_qid(client, forma, numero): valor})
        assert (r.status_code == 200) == ok, (forma, numero, valor, r.status_code, r.text)

    def test_lote_con_un_error_no_guarda_nada(self, client, participante):
        r = _post(client, participante, {_qid(client, "A", 1): "4", _qid(client, "A", 2): "9"})
        assert r.status_code == 422 and "pregunta 2" in r.json()["detail"]
        assert client.get(f"{API}/answers/participant/{participante}").json() == []

    def test_normaliza_opciones_de_la_ficha(self, client, participante):
        q4 = _qid(client, "datos_generales", 4)
        assert _post(client, participante, {q4: "  soltero (A) "}).status_code == 200
        assert client.get(f"{API}/participants/{participante}").json()["estado_civil"] == "Soltero (a)"

    def test_filtro_acepta_si_con_tilde(self, client, participante):
        fid = _filtro_id(client, "A", "clientes")
        assert _post(client, participante, {fid: "Sí"}).status_code == 200
        guardada = {a["question_id"]: a["value"] for a in client.get(f"{API}/answers/participant/{participante}").json()}
        assert guardada[fid] == "Si"

    def test_valor_vacio_borra_la_respuesta(self, client, participante):
        q = _qid(client, "A", 5)
        _post(client, participante, {q: "3"})
        assert len(client.get(f"{API}/answers/participant/{participante}").json()) == 1
        assert _post(client, participante, {q: ""}).status_code == 200
        assert client.get(f"{API}/answers/participant/{participante}").json() == []

    def test_estado_no_valido(self, client, participante):
        r = client.post(f"{API}/answers/batch", json={"participant_id": participante, "answers": [], "estado_evaluacion": "terminado"})
        assert r.status_code == 422

    def test_participante_inexistente(self, client):
        assert _post(client, 999999, {}).status_code == 404


# =========================================================================== 3. Completitud y estados
class TestCompletitud:
    def test_completado_rechazado_pero_respuestas_guardadas(self, client, participante):
        q = _qid(client, "A", 1)
        r = _post(client, participante, {q: "4"}, estado="completado")
        assert r.status_code == 422 and r.json()["detail"].startswith("Las respuestas se guardaron")
        assert len(client.get(f"{API}/answers/participant/{participante}").json()) == 1
        assert client.get(f"{API}/participants/{participante}").json()["estado_evaluacion"] == "en_progreso"

    def test_endpoint_completitud(self, client, participante):
        c = client.get(f"{API}/participants/{participante}/completitud").json()
        assert c["completo"] is False
        req = {s["clave"]: s["requeridas"] for s in c["secciones"]}
        assert req == {"datos_generales": 19, "intralaboral": 125, "extralaboral": 31, "estres": 31}

    def test_filtro_no_reduce_preguntas_requeridas(self, client, participante):
        _post(client, participante, {_filtro_id(client, "A", "clientes"): "No", _filtro_id(client, "A", "jefe"): "No"})
        c = client.get(f"{API}/participants/{participante}/completitud").json()
        intra_req = next(s for s in c["secciones"] if s["clave"] == "intralaboral")["requeridas"]
        assert intra_req == 125 - 9 - 9

    def test_completo_y_luego_borrar_una_respuesta_lo_saca_de_completado(self, client, participante):
        resp = tf.digitar(client, participante, "A", seed=21)
        assert client.get(f"{API}/participants/{participante}").json()["estado_evaluacion"] == "completado"
        q = _qid(client, "extralaboral", 1)  # Desplazamiento: no tolera faltantes (el 7 sí tolera 1)
        assert _post(client, participante, {q: ""}).status_code == 200
        assert client.get(f"{API}/participants/{participante}").json()["estado_evaluacion"] == "en_progreso"
        res = tf.resultados_api(client, participante)
        total_extra = next(r for r in res if r["nombre_target"] == "extralaboral")
        assert total_extra["puntaje_transformado"] is None
        assert next(r for r in res if r["nombre_target"] == "total_general")["nivel_riesgo"] is None
        assert resp  # usado

    def test_advertencia_forma_vs_tipo_de_cargo(self, client, participante):
        q14 = _qid(client, "datos_generales", 14)
        _post(client, participante, {q14: "Operario, operador, ayudante, servicios generales"})
        adv = client.get(f"{API}/participants/{participante}/completitud").json()["advertencias"]
        assert adv and "Forma B" in adv[0]

    def test_put_no_permite_forzar_completado(self, client, participante):
        r = client.put(f"{API}/participants/{participante}", json={"estado_evaluacion": "completado"})
        assert r.status_code == 422

    def test_no_se_crea_participante_completado(self, client):
        emp, ev = tf.crear_empresa_y_evaluacion(client)
        r = client.post(f"{API}/participants/", json={"empresa_id": emp, "evaluacion_id": ev, "cedula": "55",
                                                       "nombres": "a", "apellidos": "b", "estado_evaluacion": "completado"})
        assert r.status_code == 422


# =========================================================================== 4. Reglas de negocio y errores claros
class TestNegocio:
    def test_participante_con_evaluacion_de_otra_empresa(self, client):
        emp1, _ev1 = tf.crear_empresa_y_evaluacion(client)
        _emp2, ev2 = tf.crear_empresa_y_evaluacion(client)
        r = client.post(f"{API}/participants/", json={"empresa_id": emp1, "evaluacion_id": ev2, "cedula": "77",
                                                       "nombres": "a", "apellidos": "b"})
        assert r.status_code == 422

    def test_campos_vacios_rechazados(self, client):
        emp, ev = tf.crear_empresa_y_evaluacion(client)
        r = client.post(f"{API}/participants/", json={"empresa_id": emp, "evaluacion_id": ev, "cedula": "   ",
                                                       "nombres": "a", "apellidos": "b"})
        assert r.status_code == 422

    def test_estado_empresa_alias_y_valores(self, client):
        r = client.post(f"{API}/companies/", json={"nombre": "X", "NIT": tf.nuevo_nit(), "estado": "Inactiva"})
        assert r.status_code == 201 and r.json()["estado"] == "inactivo"
        r = client.post(f"{API}/companies/", json={"nombre": "X", "NIT": tf.nuevo_nit(), "estado": "borrada"})
        assert r.status_code == 422

    def test_nit_duplicado_al_editar(self, client):
        a = client.post(f"{API}/companies/", json={"nombre": "A", "NIT": tf.nuevo_nit()}).json()
        b = client.post(f"{API}/companies/", json={"nombre": "B", "NIT": tf.nuevo_nit()}).json()
        assert client.put(f"{API}/companies/{b['id']}", json={"NIT": a["NIT"]}).status_code == 400

    def test_email_vacio_permitido(self, client):
        assert client.post(f"{API}/companies/", json={"nombre": "E", "NIT": tf.nuevo_nit(), "email": ""}).status_code == 201

    def test_fechas_de_evaluacion(self, client):
        emp, ev = tf.crear_empresa_y_evaluacion(client)
        r = client.post(f"{API}/evaluations/", json={"empresa_id": emp, "nombre": "x",
                                                      "fecha_inicio": "2026-05-01", "fecha_fin": "2026-01-01"})
        assert r.status_code == 422
        client.put(f"{API}/evaluations/{ev}", json={"fecha_inicio": "2026-05-01"})
        assert client.put(f"{API}/evaluations/{ev}", json={"fecha_fin": "2026-01-01"}).status_code == 422

    def test_borrar_empresa_sin_evaluaciones(self, client):
        c = client.post(f"{API}/companies/", json={"nombre": "Sola", "NIT": tf.nuevo_nit()}).json()
        assert client.delete(f"{API}/companies/{c['id']}").status_code == 204

    def test_conteo_de_participantes(self, client):
        emp, ev = tf.crear_empresa_y_evaluacion(client)
        for _ in range(3):
            tf.crear_participante(client, emp, ev, "B")
        c = client.get(f"{API}/participants/count", params={"evaluacion_id": ev}).json()
        assert c["total"] == 3 and c["completados"] == 0

    def test_404_en_recursos_inexistentes(self, client):
        for url in ["/results/evaluation/999999/dashboard-stats", "/results/export/evaluation/999999/excel",
                    "/results/evaluation/999999/baremos-por-departamento", "/results/participant/999999",
                    "/participants/999999/completitud", "/evaluations/999999", "/companies/999999"]:
            assert client.get(API + url).status_code == 404, url
        assert client.post(f"{API}/results/calculate-evaluation/999999").status_code == 404

    def test_estructura_forma_invalida(self, client):
        assert client.get(f"{API}/questions/structure/Z").status_code == 400


# =========================================================================== 5. Reportes con resultados no calculables
def test_dashboard_y_excel_con_participante_no_calculable(client, engine):
    from sqlalchemy.orm import sessionmaker
    from app.models.participant import Participant

    emp, ev = tf.crear_empresa_y_evaluacion(client)
    p_ok, _ = tf.crear_participante(client, emp, ev, "A", "Ventas")
    tf.digitar(client, p_ok, "A", "Ventas", seed=31)
    # Participante "completado" con datos antiguos incompletos (como los de la base demo)
    p_bad, ced_bad = tf.crear_participante(client, emp, ev, "A", "Ventas")
    tf.digitar(client, p_bad, "A", "Ventas", seed=32)
    _post(client, p_bad, {_qid(client, "estres", 3): ""})  # borrar una respuesta de estrés
    db = sessionmaker(bind=engine)()
    db.query(Participant).filter(Participant.id == p_bad).update({"estado_evaluacion": "completado"})
    db.commit()
    db.close()
    client.post(f"{API}/results/calculate-evaluation/{ev}")

    d = client.get(f"{API}/results/evaluation/{ev}/dashboard-stats").json()["intralaboral"]
    est = d["estresA"]["consolidadoEstres"]
    assert est["total"] == 1, "el estrés no calculable no debe contarse (antes caía en 'sin riesgo')"
    assert d["consolidado_A"]["total"] == 2

    r = client.get(f"{API}/results/export/evaluation/{ev}/excel")
    ws = openpyxl.load_workbook(io.BytesIO(r.content)).active
    header, *filas = [list(x) for x in ws.iter_rows(values_only=True)]
    fila = next(f for f in filas if f[header.index("Número de identificación")] == ced_bad)
    assert fila[header.index("PUNTAJE TOTAL Estrés (nivel de riesgo)")] == "No calculable"
    assert fila[header.index("PUNTAJE TOTAL Estrés (puntaje transformado)")] is None

    s = client.get(f"{API}/results/evaluation/{ev}/summary").json()
    assert sum(s["distribucion_estres"].values()) == 1
    assert sum(s["distribucion_intralaboral"].values()) == 2


def test_excel_separa_ciudad_y_departamento(client):
    emp, ev = tf.crear_empresa_y_evaluacion(client)
    pid, ced = tf.crear_participante(client, emp, ev, "B")
    tf.digitar(client, pid, "B", seed=33, ficha_overrides={7: "Medellín, Antioquia", 11: "Envigado"})
    ws = openpyxl.load_workbook(io.BytesIO(client.get(f"{API}/results/export/evaluation/{ev}/excel").content)).active
    header, fila = [list(x) for x in ws.iter_rows(values_only=True)]
    assert fila[header.index("Lugar residencia - Ciudad")] == "Medellín"
    assert fila[header.index("Lugar residencia - Depto")] == "Antioquia"
    assert fila[header.index("Lugar trabajo - Ciudad")] == "Envigado"
    assert fila[header.index("Tipo de cargo (nivel)")] == "Operario, operador, ayudante, servicios generales"
    assert fila[header.index("Año de nacimiento")] == 1985


def test_resultados_no_se_duplican_y_get_no_escribe(client, engine):
    from sqlalchemy.orm import sessionmaker
    from app.models.result import Result

    emp, ev = tf.crear_empresa_y_evaluacion(client)
    pid, _ = tf.crear_participante(client, emp, ev, "A")
    tf.digitar(client, pid, "A", seed=34)
    db = sessionmaker(bind=engine)()
    ids_antes = sorted(i for (i,) in db.query(Result.id).filter(Result.participant_id == pid))
    for _ in range(3):
        tf.resultados_api(client, pid)
    db.expire_all()
    ids_despues = sorted(i for (i,) in db.query(Result.id).filter(Result.participant_id == pid))
    db.close()
    assert ids_antes == ids_despues, "un GET no debe recalcular ni reescribir resultados"
    assert len(ids_antes) == 19 + 4 + 1 + 7 + 1 + 1 + 1


# =========================================================================== 6. Concurrencia y volumen
def test_guardados_simultaneos_del_mismo_participante(client, engine):
    """Dos pestañas guardando a la vez: nunca debe haber error 500 ni respuestas duplicadas."""
    emp, ev = tf.crear_empresa_y_evaluacion(client)
    pid, _ = tf.crear_participante(client, emp, ev, "B")
    st = tf.estructura(client, "B")
    answers = {q["db_id"]: "2" for s in st["secciones"] for q in s["preguntas"]}
    codigos = []

    def guardar():
        codigos.append(_post(client, pid, answers).status_code)

    hilos = [threading.Thread(target=guardar) for _ in range(4)]  # 4 pestañas a la vez
    for h in hilos:
        h.start()
    for h in hilos:
        h.join()
    if str(engine.url).startswith("sqlite"):
        # SQLite no soporta SELECT ... FOR UPDATE: puede haber conflicto, pero debe ser un 409 claro, nunca un 500
        assert all(c in (200, 409) for c in codigos) and 200 in codigos, codigos
    else:
        # PostgreSQL (la base real): con el bloqueo por participante todas terminan bien (antes: 409 y 500)
        assert codigos == [200] * 4, codigos
    guardadas = client.get(f"{API}/answers/participant/{pid}").json()
    assert len(guardadas) == len(answers)


def test_volumen_150_participantes(client):
    """Una evaluación de 150 trabajadores: listados completos y reportes en tiempo razonable."""
    emp, ev = tf.crear_empresa_y_evaluacion(client)
    t0 = time.time()
    for n in range(150):
        forma = "A" if n % 3 else "B"
        pid, _ = tf.crear_participante(client, emp, ev, forma, ["Planta", "Oficina", "Ventas"][n % 3])
        tf.digitar(client, pid, forma, seed=1000 + n)
    t_digitar = time.time() - t0

    assert len(client.get(f"{API}/participants/", params={"evaluacion_id": ev}).json()) == 150
    assert client.get(f"{API}/participants/count", params={"evaluacion_id": ev}).json()["completados"] == 150

    tiempos = {}
    for nombre, url in [("dashboard", f"/results/evaluation/{ev}/dashboard-stats"),
                        ("baremos", f"/results/evaluation/{ev}/baremos-por-departamento"),
                        ("excel", f"/results/export/evaluation/{ev}/excel")]:
        t = time.time()
        assert client.get(API + url).status_code == 200
        tiempos[nombre] = time.time() - t
    d = client.get(f"{API}/results/evaluation/{ev}/dashboard-stats").json()
    assert d["demographics"]["totalEmployees"] == 150
    assert d["intralaboral"]["totalFormaA"] + d["intralaboral"]["totalFormaB"] == 150
    print(f"\n  digitar 150: {t_digitar:.1f}s  " + "  ".join(f"{k}: {v:.2f}s" for k, v in tiempos.items()))
    assert max(tiempos.values()) < 15


def test_nombres_con_tildes_y_enes(client, engine):
    emp, ev = tf.crear_empresa_y_evaluacion(client)
    r = client.post(f"{API}/participants/", json={"empresa_id": emp, "evaluacion_id": ev, "cedula": "ñ-1",
                                                   "nombres": "José Ñúñez", "apellidos": "Ávila Peña"})
    pid = r.json()["id"]
    assert client.get(f"{API}/participants/", params={"search": "Ñúñ"}).json()[0]["id"] == pid
    if not str(engine.url).startswith("sqlite"):  # SQLite solo ignora mayúsculas en ASCII; PostgreSQL en todo
        assert client.get(f"{API}/participants/", params={"search": "ñúñ"}).json()[0]["id"] == pid
    assert client.get(f"{API}/participants/{pid}").json()["apellidos"] == "Ávila Peña"


def test_reemplazo_aleatorio_de_respuestas_coincide_con_referencia(client):
    """Digitar, luego cambiar respuestas al azar varias veces: siempre debe coincidir con la referencia."""
    emp, ev = tf.crear_empresa_y_evaluacion(client)
    for forma in "AB":
        pid, _ = tf.crear_participante(client, emp, ev, forma)
        for ronda in range(3):
            resp = tf.digitar(client, pid, forma, seed=500 + ronda, atiende_clientes=bool(ronda % 2),
                              es_jefe=ronda != 1)
            tf.verificar_contra_referencia(client, pid, resp, forma)


# =========================================================================== 7. Respuestas visibles en el digitador
def test_respuesta_en_texto_se_guarda_como_numero_de_la_escala(client):
    """El digitador marca la opción comparando con el número de la escala; el texto no se mostraba."""
    emp, ev = tf.crear_empresa_y_evaluacion(client)
    pid, _ = tf.crear_participante(client, emp, ev, "A")
    qa = tf.estructura(client, "A")["secciones"][0]["preguntas"][0]["db_id"]
    qe = tf.estructura(client, "estres")["preguntas"][0]["db_id"]
    assert _post(client, pid, {qa: "Siempre", qe: "a veces"}).status_code == 200
    guardadas = {a["question_id"]: a["value"] for a in client.get(f"{API}/answers/participant/{pid}").json()}
    assert guardadas == {qa: "4", qe: "1"}
    assert _post(client, pid, {qe: "Casi nunca"}).status_code == 422  # no es opción del estrés


def test_dashboard_informa_participantes_con_estres_no_calculable(client, engine):
    """Datos antiguos: participante 'completado' con "Casi nunca" en estrés (como los datos demo)."""
    from sqlalchemy import text
    emp, ev = tf.crear_empresa_y_evaluacion(client)
    p1, _ = tf.crear_participante(client, emp, ev, "A")
    tf.digitar(client, p1, "A", seed=1)
    p2, _ = tf.crear_participante(client, emp, ev, "A")
    tf.digitar(client, p2, "A", seed=2)
    qe = tf.estructura(client, "estres")["preguntas"][0]["db_id"]
    with engine.begin() as c:  # valor que ya no se puede guardar por la API
        c.execute(text("UPDATE answers SET value = 'Casi nunca' WHERE participant_id = :p AND question_id = :q"),
                  {"p": p2, "q": qe})
    assert client.post(f"{API}/results/calculate-evaluation/{ev}").status_code == 200
    est = client.get(f"{API}/results/evaluation/{ev}/dashboard-stats").json()["intralaboral"]["estresA"]
    assert est["total"] == 1
    assert est["noCalculable"] == 1


def test_baremos_oficiales_expuestos_coinciden_con_el_motor(client):
    """Base Externa clasifica con estos baremos: deben ser exactamente los del motor (documento oficial)."""
    b = client.get(f"{API}/results/baremos-oficiales").json()
    total = "PUNTAJE TOTAL del cuestionario de factores de riesgo psicosocial intralaboral"
    assert b["A"][total] == [list(t) for t in intra.BAREMOS_TOTAL_FORMA_A]
    assert b["B"][total] == [list(t) for t in intra.BAREMOS_TOTAL_FORMA_B]
    assert b["A"]["Retroalimentación del desempeño"][0] == [0.0, 10.0, "Sin riesgo o riesgo despreciable"]
    assert set(intra.BAREMOS_DIMENSIONES_FORMA_B) <= set(b["B"])


def test_redondeo_ignora_ruido_de_coma_flotante():
    """Promedio por departamento (21.4 + 39.3) / 2 = 30.35 exacto -> 30.4 (en float da 30.3499999...)."""
    assert (21.4 + 39.3) / 2 != 30.35
    assert round1((21.4 + 39.3) / 2) == 30.4
    assert round1((33.3 + 20.8) / 2) == 27.1
    assert round1(6.25) == 6.3 and round1(6.24) == 6.2 and round1(30.349) == 30.3
