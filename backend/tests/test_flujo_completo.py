"""
Prueba de punta a punta del proceso completo, igual que lo hace el frontend:

  empresa -> evaluación -> participante -> estructura de cuestionarios -> digitación
  (POST /answers/batch con los mismos valores que envía Digitador.tsx) -> resultados
  -> dashboard -> baremos por departamento -> exportación Excel.

Cada resultado se compara contra la implementación de referencia (tests/referencia_oficial.py),
construida a partir del documento oficial.

Base de datos:
  - Por defecto SQLite temporal (con llaves foráneas ACTIVADAS, como en PostgreSQL).
  - Para correr contra PostgreSQL real:  TEST_DATABASE_URL=postgresql://user:pass@host:port/db pytest
    (¡usar una base de pruebas! el test borra y recrea todas las tablas).

Los tests test_bugXX reproducen los bugs encontrados en AUDITORIA.md y verifican su corrección
(ver Solv.auditoria.md). Si alguno vuelve a fallar, el bug regresó.
"""
import io
import os
import random
import sys
from pathlib import Path

import openpyxl
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

sys.path.insert(0, str(Path(__file__).resolve().parent))
import referencia_oficial as ref  # noqa: E402

from app.main import app  # noqa: E402
from app.db.session import Base, get_db  # noqa: E402

API = "/api/v1"


# =========================================================================== fixtures
@pytest.fixture(scope="module")
def engine(tmp_path_factory):
    url = os.environ.get("TEST_DATABASE_URL") or f"sqlite:///{tmp_path_factory.mktemp('db') / 'e2e.db'}"
    is_sqlite = url.startswith("sqlite")
    eng = create_engine(url, connect_args={"check_same_thread": False} if is_sqlite else {})
    if is_sqlite:
        @event.listens_for(eng, "connect")
        def _fk_on(dbapi_conn, _):
            dbapi_conn.execute("PRAGMA foreign_keys=ON")
    Base.metadata.drop_all(eng)
    Base.metadata.create_all(eng)
    yield eng
    Base.metadata.drop_all(eng)
    eng.dispose()


@pytest.fixture(scope="module")
def client(engine):
    Session = sessionmaker(bind=engine, autocommit=False, autoflush=False)

    def override_get_db():
        db = Session()  # una sesión por petición, como en producción
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app, raise_server_exceptions=False) as c:
        yield c
    app.dependency_overrides.clear()


_contador = {"nit": 0, "cedula": 0}


def nuevo_nit():
    _contador["nit"] += 1
    return f"900{_contador['nit']:06d}-1"


def nueva_cedula():
    _contador["cedula"] += 1
    return f"10{_contador['cedula']:08d}"


def crear_empresa_y_evaluacion(client, estado_empresa="activo"):
    r = client.post(f"{API}/companies/", json={"nombre": "Empresa", "NIT": nuevo_nit(), "estado": estado_empresa})
    assert r.status_code == 201, r.text
    emp = r.json()["id"]
    r = client.post(f"{API}/evaluations/", json={"empresa_id": emp, "nombre": "Evaluación 2026"})
    assert r.status_code == 201, r.text
    return emp, r.json()["id"]


def crear_participante(client, emp, ev, forma, area="Producción"):
    r = client.post(f"{API}/participants/", json={
        "empresa_id": emp, "evaluacion_id": ev, "cedula": nueva_cedula(),
        "nombres": "Nombre", "apellidos": "Apellido", "tipo_forma": forma, "area": area,
    })
    assert r.status_code == 201, r.text
    return r.json()["id"], r.json()["cedula"]


_estructuras = {}


def estructura(client, forma):
    if forma not in _estructuras:
        r = client.get(f"{API}/questions/structure/{forma}")
        assert r.status_code == 200, r.text
        _estructuras[forma] = r.json()
    return _estructuras[forma]


# =========================================================================== digitación (igual que Digitador.tsx)
def respuestas_ficha(client, forma, area, rng, overrides=None):
    st = estructura(client, "datos_generales")
    cargo = "Profesional, analista, técnico, tecnólogo" if forma == "A" else "Operario, operador, ayudante, servicios generales"
    fijos = {1: "Nombre Apellido", 3: "1985", 10: "2", 12: "3", 14: cargo, 15: "2", 16: area, 18: "8"}
    fijos.update(overrides or {})
    out = {}
    for q in st["preguntas"]:
        if q["id"] in fijos:
            v = fijos[q["id"]]
        elif q.get("opciones"):
            v = rng.choice(q["opciones"])
        else:
            v = "Bogotá"
        out[q["db_id"]] = v
    return out


def digitar(client, pid, forma, area="Producción", seed=0, atiende_clientes=True, es_jefe=True,
            estado="completado", etiquetas=None, ficha_overrides=None):
    """Llena las 4 secciones como lo haría el digitador y guarda. Devuelve las respuestas en etiquetas."""
    rng = random.Random(seed)
    etiquetas = etiquetas or ref.ETIQUETAS_5
    answers = respuestas_ficha(client, forma, area, rng, ficha_overrides)

    resp = {"intra": {}, "extra": {}, "estres": {}, "cliente": atiende_clientes, "jefe": es_jefe}

    st = estructura(client, forma)
    valor = {e["etiqueta"]: str(e["valor"]) for e in st["escala_respuesta"]}
    for sec in st["secciones"]:
        aplica = True
        if "condicional" in sec:
            texto = sec["condicional"]["pregunta_filtro"].lower()
            aplica = atiende_clientes if "clientes" in texto else es_jefe
            answers[sec["condicional"]["id_filtro"]] = "Si" if aplica else "No"
        if aplica:
            for q in sec["preguntas"]:
                et = rng.choice(etiquetas)
                resp["intra"][q["id"]] = et
                answers[q["db_id"]] = valor[et]

    st = estructura(client, "extralaboral")
    valor = {e["etiqueta"]: str(e["valor"]) for e in st["escala_respuesta"]}
    for sec in st["secciones"]:
        for q in sec["preguntas"]:
            et = rng.choice(ref.ETIQUETAS_5)
            resp["extra"][q["id"]] = et
            answers[q["db_id"]] = valor[et]

    st = estructura(client, "estres")
    valor = {e["etiqueta"]: str(e["valor"]) for e in st["escala_respuesta"]}
    for q in st["preguntas"]:
        et = rng.choice(ref.ETIQUETAS_ESTRES)
        resp["estres"][q["id"]] = et
        answers[q["db_id"]] = valor[et]

    r = client.post(f"{API}/answers/batch", json={
        "participant_id": pid,
        "answers": [{"question_id": k, "value": v} for k, v in answers.items()],
        "estado_evaluacion": estado,
    })
    assert r.status_code == 200, r.text
    resp["answers_db"] = answers
    return resp


def referencia_participante(resp, forma):
    """Resultados esperados según el documento oficial."""
    for i in range(1, (124 if forma == "A" else 98)):
        resp["intra"].setdefault(i, "Nunca")  # ítems de secciones que no aplican (se califican en 0 de todas formas)
    grupo = 1 if forma == "A" else 2
    ri = ref.ref_intralaboral(resp["intra"], forma, resp["cliente"], resp["jefe"])
    re_ = ref.ref_extralaboral(resp["extra"], grupo)
    rs = ref.ref_estres(resp["estres"], grupo)
    rg = ref.ref_total_general(ri["total"][0], re_["total"][0], forma)
    return ri, re_, rs, rg


def resultados_api(client, pid):
    r = client.get(f"{API}/results/participant/{pid}")
    assert r.status_code == 200, r.text
    return r.json()["results"]


def _buscar(results, tipo, componente, nombre):
    cands = [x for x in results if x["tipo_resultado"] == tipo and x["componente"] == componente]
    nombre_code = ref.match_name(nombre, [x["nombre_target"] for x in cands]) if tipo != "general" else nombre
    hits = [x for x in cands if x["nombre_target"] == nombre_code]
    assert len(hits) == 1, f"{tipo}/{componente}/{nombre}: {len(hits)} resultados"
    return hits[0]


def _igual(api_row, esperado, contexto):
    _raw, t, nivel = esperado
    assert api_row["nivel_riesgo"] == nivel, (contexto, api_row, esperado)
    assert api_row["puntaje_transformado"] == t, (contexto, api_row, esperado)


def verificar_contra_referencia(client, pid, resp, forma):
    ri, re_, rs, rg = referencia_participante(resp, forma)
    res = resultados_api(client, pid)
    comp = f"intralaboral_{forma}"
    for dim, esp in ri["dimensiones"].items():
        _igual(_buscar(res, "dimension", comp, dim), esp, dim)
    for dom, esp in ri["dominios"].items():
        _igual(_buscar(res, "dominio", comp, dom), esp, dom)
    _igual(_buscar(res, "general", comp, "intralaboral"), ri["total"], "total intralaboral")
    for dim, esp in re_["dimensiones"].items():
        _igual(_buscar(res, "dimension", "extralaboral", dim), esp, dim)
    _igual(_buscar(res, "general", "extralaboral", "extralaboral"), re_["total"], "total extralaboral")
    _igual(_buscar(res, "general", "estres", "estres"), rs, "estrés")
    _igual(_buscar(res, "general", "general", "total_general"), rg, "total general")
    return ri, re_, rs, rg


# =========================================================================== flujo principal
@pytest.fixture(scope="module")
def evaluacion_poblada(client):
    """4 participantes Forma A + 4 Forma B en 2 áreas, completados, y 1 participante incompleto."""
    emp, ev = crear_empresa_y_evaluacion(client)
    participantes = []
    for n, (forma, area) in enumerate([("A", "Producción"), ("A", "Administración"), ("A", "Producción"),
                                       ("A", "Administración"), ("B", "Producción"), ("B", "Producción"),
                                       ("B", "Administración"), ("B", "Administración")]):
        pid, cedula = crear_participante(client, emp, ev, forma, area)
        resp = digitar(client, pid, forma, area, seed=n, atiende_clientes=(n % 3 != 0), es_jefe=(n % 2 == 0))
        participantes.append({"pid": pid, "cedula": cedula, "forma": forma, "area": area, "resp": resp})

    pid_inc, ced_inc = crear_participante(client, emp, ev, "A", "Producción")
    rng = random.Random(99)
    r = client.post(f"{API}/answers/batch", json={
        "participant_id": pid_inc,
        "answers": [{"question_id": k, "value": v} for k, v in respuestas_ficha(client, "A", "Producción", rng).items()],
        "estado_evaluacion": "en_progreso",
    })
    assert r.status_code == 200
    return {"emp": emp, "ev": ev, "participantes": participantes, "incompleto": (pid_inc, ced_inc)}


def test_semilla_de_preguntas_cargada(client):
    # Ejecutar la carga dos veces: debe ser idempotente (no duplicar preguntas)
    assert client.post(f"{API}/questions/seed").status_code == 200
    assert client.post(f"{API}/questions/seed").status_code == 200
    preguntas = client.get(f"{API}/questions/", params={"limit": 1000}).json()
    por_forma = {}
    for q in preguntas:
        por_forma[q["forma"]] = por_forma.get(q["forma"], 0) + 1
    # 123 + 2 filtros, 97 + 1 filtro, 31, 31, 19
    assert por_forma == {"A": 125, "B": 98, "extralaboral": 31, "estres": 31, "datos_generales": 19}


def test_estructuras_tienen_ids_de_bd(client):
    for forma in ("A", "B", "extralaboral", "estres", "datos_generales"):
        st = estructura(client, forma)
        preguntas = [q for s in st.get("secciones", []) for q in s["preguntas"]] + st.get("preguntas", [])
        assert preguntas and all(isinstance(q["db_id"], int) for q in preguntas), forma
        for s in st.get("secciones", []):
            if "condicional" in s:
                assert s["condicional"]["id_filtro"] < 90000, "id_filtro debe ser el id real en BD"


def test_resultados_individuales_igual_a_referencia(client, evaluacion_poblada):
    for p in evaluacion_poblada["participantes"]:
        p["ref"] = verificar_contra_referencia(client, p["pid"], p["resp"], p["forma"])


def test_datos_de_la_ficha_se_sincronizan_al_participante(client, evaluacion_poblada):
    p = evaluacion_poblada["participantes"][0]
    data = client.get(f"{API}/participants/{p['pid']}").json()
    assert data["area"] == p["area"]
    assert data["tiempo_empresa"] == "1 a 5 años"     # ficha P12 = 3
    assert data["sexo"] in ("Masculino", "Femenino")   # ficha P2
    assert data["estado_evaluacion"] == "completado"


def test_guardar_dos_veces_no_duplica_resultados(client, evaluacion_poblada):
    p = evaluacion_poblada["participantes"][0]
    antes = resultados_api(client, p["pid"])
    r = client.post(f"{API}/answers/batch", json={
        "participant_id": p["pid"],
        "answers": [{"question_id": k, "value": v} for k, v in p["resp"]["answers_db"].items()],
        "estado_evaluacion": "completado",
    })
    assert r.status_code == 200
    despues = resultados_api(client, p["pid"])
    assert len(antes) == len(despues)
    assert len(client.get(f"{API}/answers/participant/{p['pid']}").json()) == len(p["resp"]["answers_db"])


def test_dashboard_solo_cuenta_completados_y_cuadra_con_referencia(client, evaluacion_poblada):
    ev = evaluacion_poblada["ev"]
    r = client.get(f"{API}/results/evaluation/{ev}/dashboard-stats")
    assert r.status_code == 200, r.text
    d = r.json()
    ps = evaluacion_poblada["participantes"]
    assert d["demographics"]["totalEmployees"] == len(ps)  # el incompleto NO cuenta
    intra = d["intralaboral"]
    assert intra["totalFormaA"] == 4 and intra["totalFormaB"] == 4

    clave = {"Sin riesgo o riesgo despreciable": "sinRiesgo", "Riesgo bajo": "bajo", "Riesgo medio": "medio",
             "Riesgo alto": "alto", "Riesgo muy alto": "muyAlto"}
    for forma in "AB":
        esperado = {k: 0 for k in clave.values()}
        for p in ps:
            if p["forma"] == forma:
                esperado[clave[p["ref"][0]["total"][2]]] += 1
        got = intra[f"consolidado_{forma}"]
        assert {k: got[k] for k in esperado} == esperado, forma
        assert intra[f"extralaboral{forma}"]["total"] == 4
        assert intra[f"estres{forma}"]["consolidadoEstres"]["total"] == 4


def test_baremos_por_departamento(client, evaluacion_poblada):
    ev = evaluacion_poblada["ev"]
    d = client.get(f"{API}/results/evaluation/{ev}/baremos-por-departamento").json()
    assert d["departments"] == ["Administración", "Producción"]
    fila_total = next(r for r in d["rows"] if r["dimension"].startswith("PUNTAJE TOTAL"))
    for area in d["departments"]:
        for forma in "AB":
            ts = [p["ref"][0]["total"][1] for p in evaluacion_poblada["participantes"]
                  if p["area"] == area and p["forma"] == forma]
            celda = fila_total["values"][area][f"forma{forma}"]
            prom = sum(ts) / len(ts)
            assert celda["score"] == pytest.approx(prom, abs=0.1)
            assert celda["riskLevel"] == ref.clasificar(ref.round1(celda["score"]), ref.REF[forma]["baremo_total"])


def test_exportacion_excel(client, evaluacion_poblada):
    ev = evaluacion_poblada["ev"]
    r = client.get(f"{API}/results/export/evaluation/{ev}/excel")
    assert r.status_code == 200
    ws = openpyxl.load_workbook(io.BytesIO(r.content)).active
    filas = list(ws.iter_rows(values_only=True))
    header, datos = filas[0], filas[1:]
    ps = {p["cedula"]: p for p in evaluacion_poblada["participantes"]}
    assert len(datos) == len(ps)
    assert evaluacion_poblada["incompleto"][1] not in {f[header.index("Número de identificación")] for f in datos}

    col_t = header.index("PUNTAJE TOTAL GENERAL (puntaje transformado)")
    col_n = header.index("PUNTAJE TOTAL GENERAL (nivel de riesgo)")
    col_a = header.index("PUNTAJE TOTAL Intralaboral - Forma A (puntaje transformado)")
    col_b = header.index("PUNTAJE TOTAL Intralaboral - Forma B (puntaje transformado)")
    for f in datos:
        p = ps[f[header.index("Número de identificación")]]
        _raw, t, nivel = p["ref"][3]
        assert f[col_t] == pytest.approx(t, abs=0.1) and f[col_n] == nivel
        if p["forma"] == "A":
            assert f[col_a] is not None and f[col_b] is None
        else:
            assert f[col_b] is not None and f[col_a] is None


def test_recalcular_evaluacion(client, evaluacion_poblada):
    ev = evaluacion_poblada["ev"]
    r = client.post(f"{API}/results/calculate-evaluation/{ev}")
    assert r.status_code == 200
    assert r.json()["procesados"] == len(evaluacion_poblada["participantes"]) + 1
    p = evaluacion_poblada["participantes"][3]
    verificar_contra_referencia(client, p["pid"], p["resp"], p["forma"])  # sigue igual tras recalcular


# =========================================================================== preguntas filtro
@pytest.mark.parametrize("forma", ["A", "B"])
def test_filtro_no_pone_dimension_en_cero(client, forma):
    emp, ev = crear_empresa_y_evaluacion(client)
    pid, _ = crear_participante(client, emp, ev, forma)
    # Primero responde "Sí" con lo peor posible, luego se corrige a "No": debe quedar en 0
    digitar(client, pid, forma, seed=1, etiquetas=["Siempre"], atiende_clientes=True, es_jefe=True)
    resp = digitar(client, pid, forma, seed=1, etiquetas=["Siempre"], atiende_clientes=False, es_jefe=False)
    res = resultados_api(client, pid)
    emo = _buscar(res, "dimension", f"intralaboral_{forma}", "Demandas emocionales")
    assert emo["puntaje_transformado"] == 0.0 and emo["nivel_riesgo"] == "Sin riesgo o riesgo despreciable"
    if forma == "A":
        col = _buscar(res, "dimension", "intralaboral_A", "Relación con los colaboradores")
        assert col["puntaje_transformado"] == 0.0
    verificar_contra_referencia(client, pid, resp, forma)


# =========================================================================== reglas de negocio
def test_reglas_de_negocio(client):
    emp, ev = crear_empresa_y_evaluacion(client)
    pid, cedula = crear_participante(client, emp, ev, "A")
    base = {"empresa_id": emp, "evaluacion_id": ev, "nombres": "X", "apellidos": "Y"}
    assert client.post(f"{API}/participants/", json={**base, "cedula": cedula}).status_code == 400
    assert client.post(f"{API}/participants/", json={**base, "cedula": "1", "tipo_forma": "C"}).status_code == 422
    client.put(f"{API}/evaluations/{ev}", json={"estado": "completada"})
    assert client.post(f"{API}/participants/", json={**base, "cedula": "2"}).status_code == 409


def test_borrar_participante_borra_respuestas_y_resultados(client):
    emp, ev = crear_empresa_y_evaluacion(client)
    pid, _ = crear_participante(client, emp, ev, "B")
    digitar(client, pid, "B", seed=5)
    assert client.delete(f"{API}/participants/{pid}").status_code == 204
    assert client.get(f"{API}/answers/participant/{pid}").status_code == 404


def test_borrar_evaluacion_con_participantes(client):
    emp, ev = crear_empresa_y_evaluacion(client)
    pid, _ = crear_participante(client, emp, ev, "A")
    digitar(client, pid, "A", seed=6)
    assert client.delete(f"{API}/evaluations/{ev}").status_code == 204
    assert client.get(f"{API}/participants/{pid}").status_code == 404


# =========================================================================== BUGS documentados (AUDITORIA.md)
# BUG-01 (corregido): preguntas sin responder se califican como 'Nunca' (puntaje inventado)
def test_bug01_respuestas_faltantes_no_deben_generar_puntaje(client):
    emp, ev = crear_empresa_y_evaluacion(client)
    pid, _ = crear_participante(client, emp, ev, "A")
    # Solo se digitó la ficha; ninguna pregunta del intralaboral
    client.post(f"{API}/answers/batch", json={
        "participant_id": pid,
        "answers": [{"question_id": k, "value": v}
                    for k, v in respuestas_ficha(client, "A", "X", random.Random(1)).items()],
        "estado_evaluacion": "en_progreso",
    })
    res = resultados_api(client, pid)
    total = [x for x in res if x["nombre_target"] == "intralaboral"]
    # Según el manual, sin respuestas no hay puntaje válido. Hoy sale "Riesgo muy alto".
    assert not total or total[0]["puntaje_transformado"] is None, total


# BUG-02 (corregido): el backend acepta cualquier texto como respuesta y lo califica como 0
def test_bug02_valor_de_respuesta_invalido_es_rechazado(client):
    emp, ev = crear_empresa_y_evaluacion(client)
    pid, _ = crear_participante(client, emp, ev, "A")
    qid = estructura(client, "A")["secciones"][0]["preguntas"][0]["db_id"]
    r = client.post(f"{API}/answers/batch", json={"participant_id": pid, "answers": [{"question_id": qid, "value": "7"}]})
    assert r.status_code == 422


# BUG-03 (corregido): question_id inexistente produce error 500 en vez de 4xx
def test_bug03_pregunta_inexistente_da_error_claro(client):
    emp, ev = crear_empresa_y_evaluacion(client)
    pid, _ = crear_participante(client, emp, ev, "A")
    r = client.post(f"{API}/answers/batch", json={"participant_id": pid, "answers": [{"question_id": 999999, "value": "1"}]})
    assert 400 <= r.status_code < 500, r.status_code


# BUG-04 (corregido): /results/evaluation/{id}/summary busca tipos 'total:*' que nunca se guardan
def test_bug04_resumen_de_evaluacion(client, evaluacion_poblada):
    d = client.get(f"{API}/results/evaluation/{evaluacion_poblada['ev']}/summary").json()
    assert sum(d["distribucion_general"].values()) == len(evaluacion_poblada["participantes"])


# BUG-05 (corregido): se compara con 'inactiva' pero el estado real es 'inactivo'
def test_bug05_empresa_inactiva_no_permite_evaluaciones(client):
    r = client.post(f"{API}/companies/", json={"nombre": "Inactiva", "NIT": nuevo_nit(), "estado": "inactivo"})
    emp = r.json()["id"]
    assert client.post(f"{API}/evaluations/", json={"empresa_id": emp, "nombre": "X"}).status_code == 409


# BUG-06 (corregido): borrar una empresa con evaluaciones da error 500
def test_bug06_borrar_empresa_con_evaluaciones(client):
    emp, _ev = crear_empresa_y_evaluacion(client)
    r = client.delete(f"{API}/companies/{emp}")
    assert r.status_code in (204, 400, 409), r.status_code


# BUG-07 (corregido): los listados devuelven máximo 100 registros y el frontend no pagina
def test_bug07_listado_de_participantes_mas_de_100(client):
    emp, ev = crear_empresa_y_evaluacion(client)
    for _ in range(105):
        crear_participante(client, emp, ev, "B")
    # Así llama Participants.tsx (sin limit)
    assert len(client.get(f"{API}/participants/", params={"evaluacion_id": ev}).json()) == 105


# BUG-08 (corregido): al cambiar la forma A<->B se mezclan respuestas y quedan resultados viejos
def test_bug08_cambiar_de_forma_no_mezcla_resultados(client):
    emp, ev = crear_empresa_y_evaluacion(client)
    pid, _ = crear_participante(client, emp, ev, "A")
    resp_a = digitar(client, pid, "A", seed=11)
    client.put(f"{API}/participants/{pid}", json={"tipo_forma": "B"})
    resp_b = digitar(client, pid, "B", seed=12)

    # (a) El dashboard de Forma B no debe mostrar dimensiones que solo existen en Forma A
    dims_b = client.get(f"{API}/results/evaluation/{ev}/dashboard-stats").json()["intralaboral"]["dimensiones_B"]
    solo_a = {"Exigencias de responsabilidad del cargo", "Consistencia del rol", "Relación con los colaboradores"}
    problema_a = solo_a & set(dims_b)

    # (b) Volver a Forma A y guardar (el Digitador reenvía TODAS las respuestas cargadas)
    client.put(f"{API}/participants/{pid}", json={"tipo_forma": "A"})
    todas = {a["question_id"]: a["value"] for a in client.get(f"{API}/answers/participant/{pid}").json()}
    client.post(f"{API}/answers/batch", json={
        "participant_id": pid, "estado_evaluacion": "completado",
        "answers": [{"question_id": k, "value": v} for k, v in todas.items()],
    })
    assert not problema_a, f"dimensiones de Forma A en el dashboard de B: {problema_a}"
    # El extralaboral y el estrés son comunes: valen las últimas respuestas (las digitadas con la Forma B)
    resp_a.update(extra=resp_b["extra"], estres=resp_b["estres"])
    verificar_contra_referencia(client, pid, resp_a, "A")


# BUG-10 (corregido): el Excel escribe valores fijos (Bogotá, estrato 3, 8 horas...) en vez de la ficha
def test_bug10_excel_usa_datos_reales_de_la_ficha(client):
    emp, ev = crear_empresa_y_evaluacion(client)
    pid, cedula = crear_participante(client, emp, ev, "A")
    digitar(client, pid, "A", seed=3, ficha_overrides={8: "5", 18: "10", 7: "Cali"})
    r = client.get(f"{API}/results/export/evaluation/{ev}/excel")
    ws = openpyxl.load_workbook(io.BytesIO(r.content)).active
    header, fila = [list(x) for x in ws.iter_rows(values_only=True)]
    assert str(fila[header.index("Estrato")]) == "5"
    assert str(fila[header.index("Horas diarias")]) == "10"
    assert fila[header.index("Lugar residencia - Ciudad")] == "Cali"


# BUG-11 (corregido): si se digita la edad en vez del año de nacimiento, la edad queda en ~1990
def test_bug11_anio_de_nacimiento_invalido(client):
    emp, ev = crear_empresa_y_evaluacion(client)
    pid, _ = crear_participante(client, emp, ev, "A")
    qid = next(q["db_id"] for q in estructura(client, "datos_generales")["preguntas"] if q["id"] == 3)
    r = client.post(f"{API}/answers/batch", json={"participant_id": pid, "answers": [{"question_id": qid, "value": "35"}]})
    assert r.status_code == 422 and "año de nacimiento" in r.json()["detail"]
    assert client.get(f"{API}/participants/{pid}").json()["edad"] is None


# BUG-12 (corregido): el backend marca 'completado' aunque falten respuestas (solo valida el frontend)
def test_bug12_backend_valida_completado(client):
    emp, ev = crear_empresa_y_evaluacion(client)
    pid, _ = crear_participante(client, emp, ev, "A")
    r = client.post(f"{API}/answers/batch", json={"participant_id": pid, "answers": [], "estado_evaluacion": "completado"})
    assert 400 <= r.status_code < 500
