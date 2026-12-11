"""
Semáforos por sección (intralaboral, extralaboral y estrés) y su columna TOTAL.

Los valores esperados salen de la implementación de referencia (documento oficial) y la regla del TOTAL,
de official_data/Graficador.py: promedio de los promedios de cada sección, no promedio de personas.
"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import referencia_oficial as ref  # noqa: E402
import test_flujo_completo as tf  # noqa: E402
from test_flujo_completo import engine, client  # noqa: E402,F401  (fixtures)

from app.calculations import extralaboral, intralaboral  # noqa: E402
from app.calculations.rounding import round1  # noqa: E402  (quita el ruido de coma flotante; tiene su propia prueba)

API = tf.API


@pytest.fixture(scope="module")
def semaforos(client):
    tf._estructuras.clear()
    emp, ev = tf.crear_empresa_y_evaluacion(client)
    # Secciones de distinto tamaño: ahí se nota la diferencia entre promediar secciones o personas
    plan = [("A", "Ventas"), ("A", "Ventas"), ("A", "Ventas"), ("A", "Bodega"), ("B", "Bodega"), ("B", "Bodega"), ("B", "Aseo")]
    personas = []
    for n, (forma, area) in enumerate(plan):
        pid, _ = tf.crear_participante(client, emp, ev, forma, area)
        resp = tf.digitar(client, pid, forma, area, seed=50 + n)
        intra, extra, estres, _ = tf.referencia_participante(resp, forma)
        # El documento oficial escribe algunos nombres distinto a la app: se emparejan por grupo
        grupos = [(intra["dimensiones"], [d["name"] for d in getattr(intralaboral, f"DIMENSIONS_FORMA_{forma}")]),
                  (intra["dominios"], [d["name"] for d in getattr(intralaboral, f"DOMAINS_FORMA_{forma}")]),
                  (extra["dimensiones"], [d["name"] for d in extralaboral.DIMENSIONS_EXTRALABORAL])]
        puntajes = {ref.match_name(k, nombres): v[1] for grupo, nombres in grupos for k, v in grupo.items()}
        puntajes |= {"intralaboral": intra["total"][1], "extralaboral": extra["total"][1], "estrés": estres[1]}
        personas.append((forma, area, puntajes))
    yield client.get(f"{API}/results/evaluation/{ev}/baremos-por-departamento").json(), personas
    tf._estructuras.clear()


def _promedios(personas, forma, clave):
    """{sección: promedio sin redondear}"""
    por_seccion = {}
    for f, area, puntajes in personas:
        if f == forma:
            por_seccion.setdefault(area, []).append(puntajes[clave])
    return {a: sum(v) / len(v) for a, v in por_seccion.items()}


def test_hay_tres_semaforos(semaforos):
    d, _ = semaforos
    assert d["departments"] == ["Aseo", "Bodega", "Ventas"]
    assert d["rows"][-1]["dimension"].endswith("intralaboral")
    assert len(d["extralaboral"]) == 8 and d["extralaboral"][-1]["dimension"].endswith("extralaboral")
    assert [f["dimension"] for f in d["estres"]] == ["PUNTAJE TOTAL de la evaluación de estrés"]


@pytest.mark.parametrize("tabla,clave,baremo", [
    ("rows", "intralaboral", lambda f: ref.REF[f]["baremo_total"]),
    ("extralaboral", "extralaboral", lambda f: next(
        v for k, v in ref.REF["extralaboral"]["baremos"][1 if f == "A" else 2].items() if ref.fold(k).startswith("total"))),
    ("estres", "estrés", lambda f: ref.REF["estres"]["baremos"][1 if f == "A" else 2]),
])
def test_puntajes_totales_por_seccion_y_de_la_empresa(semaforos, tabla, clave, baremo):
    d, personas = semaforos
    fila = d[tabla][-1]
    for forma in "AB":
        esperados = _promedios(personas, forma, clave)
        for area in d["departments"]:
            celda = fila["values"][area][f"forma{forma}"]
            if area not in esperados:
                assert celda == {"score": None, "riskLevel": ""}
                continue
            assert celda["score"] == round1(esperados[area])
            assert celda["riskLevel"] == ref.clasificar(celda["score"], baremo(forma))
        total = fila["total"][f"forma{forma}"]
        assert total["score"] == round1(sum(esperados.values()) / len(esperados))
        assert total["riskLevel"] == ref.clasificar(total["score"], baremo(forma))


def test_total_de_cada_dimension_promedia_secciones(semaforos):
    d, personas = semaforos
    distintas = 0
    for fila in [f for f in d["rows"] + d["extralaboral"] if not f["dimension"].startswith("PUNTAJE")]:
        for forma in "AB":
            total = fila["total"][f"forma{forma}"]
            valores = [p[fila["dimension"]] for f, _, p in personas if f == forma and fila["dimension"] in p]
            if not valores:
                assert (forma, total["score"]) == ("B", None), fila["dimension"]  # dimensiones que solo existen en la Forma A
                continue
            secciones = _promedios(personas, forma, fila["dimension"])
            assert total["score"] == round1(sum(secciones.values()) / len(secciones)), fila["dimension"]
            distintas += total["score"] != round1(sum(valores) / len(valores))
    assert distintas > 0  # la prueba sí distingue entre promediar secciones y personas
