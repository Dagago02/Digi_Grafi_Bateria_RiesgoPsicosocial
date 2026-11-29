"""
Compara el motor de cálculo (app/calculations) contra las tablas de
official_data/baremos_y_formulas_transformacion.md, leídas por tests/referencia_oficial.py.

Si alguien cambia un baremo, un ítem, un factor o una fórmula en el código (o en el .md),
estos tests lo detectan.
"""
import random
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import referencia_oficial as ref  # noqa: E402

from app.calculations import intralaboral as intra  # noqa: E402
from app.calculations import extralaboral as extra  # noqa: E402
from app.calculations import estres  # noqa: E402
from app.calculations import calculator  # noqa: E402
from app.calculations.risk_levels import classify_risk  # noqa: E402

REF = ref.REF

# Valores que guarda el Digitador (valor de "escala_respuesta" de los JSON oficiales)
VALOR_5 = {"Siempre": "4", "Casi siempre": "3", "Algunas veces": "2", "Casi nunca": "1", "Nunca": "0"}
VALOR_ESTRES = {"Siempre": "3", "Casi siempre": "2", "A veces": "1", "Nunca": "0"}


# =========================================================================== 1. Transcripción de tablas
@pytest.mark.parametrize("forma", ["A", "B"])
def test_direccion_de_items_intralaboral(forma):
    code_inv = intra.INVERSE_ITEMS_FORMA_A if forma == "A" else intra.INVERSE_ITEMS_FORMA_B
    md_inv = {i for i, v in REF[forma]["direcciones"].items() if v == [4, 3, 2, 1, 0]}
    md_dir = {i for i, v in REF[forma]["direcciones"].items() if v == [0, 1, 2, 3, 4]}
    assert code_inv == md_inv
    n = 123 if forma == "A" else 97
    assert md_inv | md_dir == set(range(1, n + 1)), "todos los ítems deben tener dirección"


def test_direccion_de_items_extralaboral():
    md_inv = {i for i, v in REF["extralaboral"]["direcciones"].items() if v == [4, 3, 2, 1, 0]}
    assert extra.INVERSE_ITEMS_EXTRALABORAL == md_inv
    assert set(REF["extralaboral"]["direcciones"]) == set(range(1, 32))


@pytest.mark.parametrize("forma", ["A", "B"])
def test_items_y_factores_por_dimension_intralaboral(forma):
    code_dims = {d["name"]: d for d in (intra.DIMENSIONS_FORMA_A if forma == "A" else intra.DIMENSIONS_FORMA_B)}
    md = REF[forma]
    assert len(code_dims) == len(md["items"])
    for _dominio, dim_md, items_md, _ in md["items"]:
        code_name = ref.match_name(dim_md, list(code_dims))
        assert sorted(code_dims[code_name]["items"]) == sorted(items_md), dim_md
        factor_md = md["factores_dim"][ref.match_name(dim_md, list(md["factores_dim"]))]
        assert code_dims[code_name]["factor"] == factor_md, dim_md
        # El factor debe ser exactamente 4 × número de ítems (máximo puntaje posible)
        assert factor_md == 4 * len(items_md), dim_md


@pytest.mark.parametrize("forma", ["A", "B"])
def test_dominios_y_factores_intralaboral(forma):
    code_doms = {d["name"]: d for d in (intra.DOMAINS_FORMA_A if forma == "A" else intra.DOMAINS_FORMA_B)}
    md = REF[forma]
    for dominio_md, factor_md in md["factores_dom"].items():
        code = code_doms[ref.match_name(dominio_md, list(code_doms))]
        assert code["factor"] == factor_md
        dims_md = [d for dom, d, _, _ in md["items"] if dom == dominio_md]
        assert sorted(code["dimensions"]) == sorted(ref.match_name(d, code["dimensions"]) for d in dims_md)
    total_factor = 492 if forma == "A" else 388
    assert md["factor_total"] == total_factor == sum(md["factores_dom"].values())


def test_extralaboral_items_y_factores():
    code = {d["name"]: d for d in extra.DIMENSIONS_EXTRALABORAL}
    for nombre, items, factor, _ in REF["extralaboral"]["dimensiones"]:
        c = code[ref.match_name(nombre, list(code))]
        assert sorted(c["items"]) == sorted(items), nombre
        assert c["factor"] == factor, nombre
    assert REF["extralaboral"]["factor_total"] == 124


def _comparar_baremos(code_table: dict, md_table: dict):
    assert len(code_table) == len(md_table)
    for nombre_md, rangos_md in md_table.items():
        code_name = ref.match_name(nombre_md, list(code_table))
        assert [tuple(x) for x in code_table[code_name]] == rangos_md, nombre_md


@pytest.mark.parametrize("forma", ["A", "B"])
def test_baremos_intralaboral(forma):
    md = REF[forma]
    if forma == "A":
        _comparar_baremos(intra.BAREMOS_DIMENSIONES_FORMA_A, md["baremos_dim"])
        _comparar_baremos(intra.BAREMOS_DOMINIOS_FORMA_A, md["baremos_dom"])
        assert intra.BAREMOS_TOTAL_FORMA_A == md["baremo_total"]
    else:
        _comparar_baremos(intra.BAREMOS_DIMENSIONES_FORMA_B, md["baremos_dim"])
        _comparar_baremos(intra.BAREMOS_DOMINIOS_FORMA_B, md["baremos_dom"])
        assert intra.BAREMOS_TOTAL_FORMA_B == md["baremo_total"]


def test_baremos_extralaboral():
    for grupo, code in ((1, extra.BAREMOS_GRUPO1), (2, extra.BAREMOS_GRUPO2)):
        _comparar_baremos(code, REF["extralaboral"]["baremos"][grupo])


def test_baremos_estres_y_total_general():
    assert estres.BAREMOS_ESTRES_GRUPO1 == REF["estres"]["baremos"][1]
    assert estres.BAREMOS_ESTRES_GRUPO2 == REF["estres"]["baremos"][2]
    assert calculator.BAREMOS_TOTAL_GENERAL_FORMA_A == REF["general"]["A"]
    assert calculator.BAREMOS_TOTAL_GENERAL_FORMA_B == REF["general"]["B"]


def test_pesos_items_estres():
    md = REF["estres"]["pesos"]
    assert set(md) == set(range(1, 32))
    for item, pesos in md.items():
        maximo = pesos[0]
        grupo_code = 9 if item in estres.GROUP_A_ITEMS else 6 if item in estres.GROUP_B_ITEMS else 3
        assert grupo_code == maximo, f"ítem {item}"


def _todas_las_tablas():
    for forma in "AB":
        yield from REF[forma]["baremos_dim"].items()
        yield from REF[forma]["baremos_dom"].items()
        yield f"total {forma}", REF[forma]["baremo_total"]
        yield f"general {forma}", REF["general"][forma]
    for g in (1, 2):
        yield from ((f"extra G{g} {k}", v) for k, v in REF["extralaboral"]["baremos"][g].items())
        yield f"estres G{g}", REF["estres"]["baremos"][g]


@pytest.mark.parametrize("nombre,tabla", list(_todas_las_tablas()))
def test_baremos_sin_huecos_ni_solapes(nombre, tabla):
    """Cada tabla debe cubrir 0,0–100 sin huecos (con paso de 0,1) ni solapes."""
    assert tabla[0][0] == 0.0 and tabla[-1][1] == 100.0, nombre
    for (lo1, hi1, _), (lo2, hi2, _) in zip(tabla, tabla[1:]):
        assert lo1 <= hi1 < lo2 <= hi2, nombre
        assert round(lo2 - hi1, 1) == 0.1, f"{nombre}: hueco/solape entre {hi1} y {lo2}"


# =========================================================================== 2. Ejemplos oficiales y clasificación
def test_ejemplos_oficiales_del_manual():
    assert ref.round1(34 / 56 * 100) == 60.7   # Relaciones sociales Forma A
    assert ref.round1(7 / 24 * 100) == 29.2    # Jornada de trabajo Forma B
    assert ref.round1(4 / 12 * 100) == 33.3    # Situación económica


@pytest.mark.parametrize("nombre,tabla", list(_todas_las_tablas()))
def test_classify_risk_en_todos_los_limites(nombre, tabla):
    """El código debe clasificar igual que la tabla en cada límite y a 0,1 de cada límite."""
    for lo, hi, nivel in tabla:
        for v in (lo, hi, round((lo + hi) / 2, 1)):
            assert classify_risk(v, tabla) == nivel, f"{nombre} valor {v}"


# =========================================================================== 3. Fórmulas (respuestas aleatorias)
SEMILLAS = range(300)


def _respuestas(rng, n, etiquetas):
    return {i: rng.choice(etiquetas) for i in range(1, n + 1)}


@pytest.mark.parametrize("forma", ["A", "B"])
def test_intralaboral_igual_a_referencia(forma):
    n = 123 if forma == "A" else 97
    for seed in SEMILLAS:
        rng = random.Random(seed)
        etiquetas = rng.choice([ref.ETIQUETAS_5, ["Siempre", "Nunca"], ["Casi siempre", "Algunas veces"]])
        resp = _respuestas(rng, n, etiquetas)
        cliente, jefe = rng.random() > 0.3, rng.random() > 0.3
        esperado = ref.ref_intralaboral(resp, forma, atiende_clientes=cliente, es_jefe=jefe)

        answers = {i: VALOR_5[v] for i, v in resp.items()}
        answers[90106 if forma == "A" else 90089] = "Si" if cliente else "No"
        if forma == "A":
            answers[90115] = "Si" if jefe else "No"
        got = intra.calculate_intralaboral(answers, forma)

        for dim, (raw, t, nivel) in esperado["dimensiones"].items():
            g = got["dimensiones"][ref.match_name(dim, list(got["dimensiones"]))]
            assert g["puntaje_bruto"] == raw, (seed, dim)
            assert g["puntaje_transformado"] == t, (seed, dim)
            assert g["nivel_riesgo"] == nivel, (seed, dim, g, t)
        for dom, (raw, t, nivel) in esperado["dominios"].items():
            g = got["dominios"][ref.match_name(dom, list(got["dominios"]))]
            assert (g["puntaje_bruto"], g["nivel_riesgo"]) == (raw, nivel), (seed, dom)
        assert got["total"]["puntaje_bruto"] == esperado["total"][0]
        assert got["total"]["nivel_riesgo"] == esperado["total"][2]


@pytest.mark.parametrize("grupo", [1, 2])
def test_extralaboral_igual_a_referencia(grupo):
    for seed in SEMILLAS:
        rng = random.Random(seed)
        resp = _respuestas(rng, 31, ref.ETIQUETAS_5)
        esperado = ref.ref_extralaboral(resp, grupo)
        got = extra.calculate_extralaboral({i: VALOR_5[v] for i, v in resp.items()}, grupo)
        for dim, (raw, t, nivel) in esperado["dimensiones"].items():
            g = got["dimensiones"][ref.match_name(dim, list(got["dimensiones"]))]
            assert (g["puntaje_bruto"], g["nivel_riesgo"]) == (raw, nivel), (seed, dim)
        assert got["total"]["puntaje_bruto"] == esperado["total"][0]
        assert got["total"]["nivel_riesgo"] == esperado["total"][2]


@pytest.mark.parametrize("grupo", [1, 2])
def test_estres_igual_a_referencia(grupo):
    for seed in SEMILLAS:
        rng = random.Random(seed)
        resp = _respuestas(rng, 31, ref.ETIQUETAS_ESTRES)
        raw, t, nivel = ref.ref_estres(resp, grupo)
        got = estres.calculate_estres({i: VALOR_ESTRES[v] for i, v in resp.items()}, grupo)["total"]
        assert got["puntaje_bruto"] == pytest.approx(raw, abs=0.01), seed
        assert got["puntaje_transformado"] == t, seed
        assert got["nivel_riesgo"] == nivel, seed


def test_estres_etiquetas_y_valores_numericos_son_equivalentes():
    for etiqueta, valor in VALOR_ESTRES.items():
        for item in (1, 4, 7):
            assert estres.score_item_estres(item, etiqueta) == estres.score_item_estres(item, valor)


def test_extremos_dan_0_y_100():
    # Todo en la respuesta de menor riesgo -> 0; todo en la de mayor riesgo -> 100
    for forma, n in (("A", 123), ("B", 97)):
        inv = intra.INVERSE_ITEMS_FORMA_A if forma == "A" else intra.INVERSE_ITEMS_FORMA_B
        bajo = {i: ("0" if i in inv else "4") for i in range(1, n + 1)}
        alto = {i: ("4" if i in inv else "0") for i in range(1, n + 1)}
        assert intra.calculate_intralaboral(bajo, forma)["total"]["puntaje_transformado"] == 0.0
        assert intra.calculate_intralaboral(alto, forma)["total"]["puntaje_transformado"] == 100.0
    est_max = estres.calculate_estres({i: "3" for i in range(1, 32)})["total"]
    assert est_max["puntaje_transformado"] == 100.0


# =========================================================================== 4. Desviaciones conocidas (documentadas en AUDITORIA.md)
# BUG-09 (corregido): round() de Python redondea 6.25 a 6.2; el manual exige half-up (6.3)
def test_redondeo_half_up_como_dice_el_manual():
    # 1 punto bruto sobre factor 16 = 6.25 -> el manual dice 6.3
    answers = {i: "0" for i in range(1, 32)}  # Nunca
    # Tiempo fuera del trabajo = ítems 14-17 (directos): Nunca=4 -> forzamos bruto 1 con "Casi siempre" (=1) en uno
    for i in (14, 15, 16, 17):
        answers[i] = "4"   # Siempre = 0
    answers[14] = "3"      # Casi siempre = 1
    res = extra.calculate_extralaboral(answers, 1)["dimensiones"]["Tiempo fuera del trabajo"]
    assert res["puntaje_bruto"] == 1
    assert res["puntaje_transformado"] == 6.3
