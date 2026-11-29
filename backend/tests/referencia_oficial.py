"""
Implementación de REFERENCIA, independiente del motor de cálculo de la app.

Lee las tablas directamente desde official_data/baremos_y_formulas_transformacion.md
(la fuente de verdad del proyecto, Regla 1) y calcula puntajes a partir de ellas.
Los tests comparan esta referencia contra app/calculations/* para detectar:
  - errores de transcripción de baremos, ítems, direcciones o factores,
  - errores de fórmula o de redondeo.

No importa nada de `app`, a propósito.
"""
from __future__ import annotations

import re
import unicodedata
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

_MD_NAME = "baremos_y_formulas_transformacion.md"
_here = Path(__file__).resolve()
# Local: <repo>/official_data ; Docker: /app/official_data (montado en docker-compose)
MD_PATH = next(
    (p / "official_data" / _MD_NAME for p in (_here.parents[2], _here.parents[1])
     if (p / "official_data" / _MD_NAME).exists()),
    _here.parents[2] / "official_data" / _MD_NAME,
)

NIVELES_RIESGO = [
    "Sin riesgo o riesgo despreciable",
    "Riesgo bajo",
    "Riesgo medio",
    "Riesgo alto",
    "Riesgo muy alto",
]
NIVELES_ESTRES = ["Muy bajo", "Bajo", "Medio", "Alto", "Muy alto"]

ETIQUETAS_5 = ["Siempre", "Casi siempre", "Algunas veces", "Casi nunca", "Nunca"]
ETIQUETAS_ESTRES = ["Siempre", "Casi siempre", "A veces", "Nunca"]

_STOP = {"de", "del", "la", "el", "los", "las", "y", "a", "en", "que", "se", "sobre", "para"}


# --------------------------------------------------------------------------- utilidades
def fold(text: str) -> str:
    t = unicodedata.normalize("NFD", str(text).replace("*", "").strip().lower())
    return "".join(ch for ch in t if unicodedata.category(ch) != "Mn")


def tokens(name: str) -> set[str]:
    name = re.sub(r"\(.*?\)", " ", fold(name))
    return {w for w in re.split(r"[^a-z0-9]+", name) if w and w not in _STOP}


def match_name(md_name: str, candidates: list[str]) -> str:
    """Empareja un nombre del .md con uno del código (los nombres no son idénticos)."""
    t = tokens(md_name)
    scored = []
    for c in candidates:
        ct = tokens(c)
        if t <= ct or ct <= t:
            scored.append((len(t & ct) / len(t | ct), c))
    if not scored:
        raise KeyError(f"Sin coincidencia para '{md_name}' en {candidates}")
    scored.sort(reverse=True)
    if len(scored) > 1 and scored[0][0] == scored[1][0]:
        raise KeyError(f"Coincidencia ambigua para '{md_name}': {scored[:2]}")
    return scored[0][1]


def round1(x: float) -> float:
    """Redondeo estándar (half-up) a 1 decimal, como exige el manual (sección 0, paso 3)."""
    return float(Decimal(repr(x)).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))


def _read_md() -> list[str]:
    return MD_PATH.read_text(encoding="utf-8").splitlines()


def _block(lines: list[str], heading_regex: str) -> list[str]:
    """Líneas bajo el primer encabezado que coincida, hasta el siguiente encabezado."""
    start = None
    for i, line in enumerate(lines):
        if line.startswith("#") and re.search(heading_regex, line):
            start = i + 1
            break
    if start is None:
        raise ValueError(f"No se encontró el encabezado {heading_regex!r} en {MD_PATH.name}")
    out = []
    for line in lines[start:]:
        if line.startswith("#"):
            break
        out.append(line)
    return out


def _rows(block: list[str]) -> list[list[str]]:
    rows = []
    for line in block:
        s = line.strip()
        if not s.startswith("|") or re.match(r"^\|[\s\-|:]+\|$", s):
            continue
        rows.append([c.strip() for c in s.strip("|").split("|")])
    return rows[1:]  # sin encabezado


def _range(cell: str) -> tuple[float, float]:
    a, b = re.split(r"\s*[–-]\s*", cell.replace("*", "").strip())
    return float(a.replace(",", ".")), float(b.replace(",", "."))


def _ints(cell: str) -> list[int]:
    cell = cell.replace("*", "")
    m = re.fullmatch(r"\s*(\d+)\s*[–-]\s*(\d+)\s*", cell)
    if m:
        return list(range(int(m.group(1)), int(m.group(2)) + 1))
    return [int(x) for x in re.findall(r"\d+", cell)]


def _first_int(cell: str) -> int:
    return int(re.search(r"\d+", cell.replace("*", "")).group())


# --------------------------------------------------------------------------- parseo del .md
def _parse_direcciones(lines, heading) -> dict[int, list[int]]:
    """item -> lista de puntajes en el orden de las columnas de etiquetas."""
    out = {}
    for row in _rows(_block(lines, heading)):
        valores = [int(v) for v in row[2:]]
        for item in _ints(row[1]):
            out[item] = valores
    return out


def _parse_items_dimensiones(lines, heading):
    """[(dominio, dimension, [items], tolera_1_faltante)] para intralaboral."""
    out, dominio = [], None
    for row in _rows(_block(lines, heading)):
        if row[0].strip():
            dominio = row[0].replace("*", "").strip()
        if row[2].strip() in ("—", "-", ""):
            continue  # dimensión que no aplica a esta forma
        dim = re.sub(r"\(.*?\)", "", row[1]).replace("*", "").strip()
        out.append((dominio, dim, _ints(row[2]), "puede faltar 1" in row[3]))
    return out


def _parse_factores(lines, heading):
    dims, doms, total, general = {}, {}, None, None
    for nivel, nombre, factor in _rows(_block(lines, heading)):
        nivel = fold(nivel)
        f = _first_int(factor)
        if nivel == "dimension":
            dims[nombre.strip()] = f
        elif nivel == "dominio":
            doms[nombre.replace("*", "").strip()] = f
        elif nivel.startswith("total cuestionario"):
            total = f
        elif nivel.startswith("total general"):
            general = f
    return dims, doms, total, general


def _parse_baremos(lines, heading) -> dict[str, list[tuple[float, float, str]]]:
    out = {}
    for row in _rows(_block(lines, heading)):
        nombre = row[0].replace("*", "").strip()
        out[nombre] = [(*_range(c), NIVELES_RIESGO[i]) for i, c in enumerate(row[1:6])]
    return out


def _parse_baremo_unico(lines, heading):
    row = _rows(_block(lines, heading))[0]
    return [(*_range(c), NIVELES_RIESGO[i]) for i, c in enumerate(row[:5])]


def cargar_referencia() -> dict:
    L = _read_md()
    ref: dict = {}

    for forma, sec in (("A", "1"), ("B", "2")):
        dims, doms, total, general = _parse_factores(L, rf"### {sec}\.3 ")
        ref[forma] = {
            "direcciones": _parse_direcciones(L, rf"### {sec}\.1 "),
            "items": _parse_items_dimensiones(L, rf"### {sec}\.2 "),
            "factores_dim": dims,
            "factores_dom": doms,
            "factor_total": total,
            "factor_general": general,
            "baremos_dim": _parse_baremos(L, rf"### {sec}\.4 "),
            "baremos_dom": _parse_baremos(L, rf"### {sec}\.5 "),
            "baremo_total": _parse_baremo_unico(L, rf"### {sec}\.6 "),
        }

    # Extralaboral
    extra_dims, factor_total_extra = [], None
    for row in _rows(_block(L, r"### 3\.2 ")):
        nombre = row[0].replace("*", "").strip()
        if fold(nombre).startswith("total del cuestionario"):
            factor_total_extra = _first_int(row[2])
        elif fold(nombre).startswith("total general"):
            continue
        else:
            extra_dims.append((nombre, _ints(row[1]), _first_int(row[2]), "puede faltar" in row[2]))
    baremos_extra = {}
    for grupo, tabla in ((1, "Tabla 17"), (2, "Tabla 18")):
        b = _parse_baremos(L, tabla)
        baremos_extra[grupo] = b
    ref["extralaboral"] = {
        "direcciones": _parse_direcciones(L, r"### 3\.1 "),
        "dimensiones": extra_dims,
        "factor_total": factor_total_extra,
        "baremos": baremos_extra,
    }

    # Estrés
    pesos = {}
    for row in _rows(_block(L, r"### 4\.1 ")):
        valores = [int(v) for v in row[2:6]]
        for item in _ints(row[1]):
            pesos[item] = valores
    baremo_estres = {1: [], 2: []}
    for row in _rows(_block(L, r"### 4\.4 ")):
        nivel = row[0].replace("*", "").strip()
        baremo_estres[1].append((*_range(row[1]), nivel))
        baremo_estres[2].append((*_range(row[2]), nivel))
    ref["estres"] = {"pesos": pesos, "baremos": baremo_estres}

    # Total general
    gen = {}
    for row in _rows(_block(L, r"Baremos — Total general")):
        forma = "A" if "Forma A" in row[0] else "B"
        gen[forma] = [(*_range(c), NIVELES_RIESGO[i]) for i, c in enumerate(row[1:6])]
    ref["general"] = gen
    return ref


REF = cargar_referencia()


# --------------------------------------------------------------------------- cálculo de referencia
def clasificar(score: float, tabla) -> str:
    for lo, hi, nivel in tabla:
        if lo <= score <= hi:
            return nivel
    raise ValueError(f"Puntaje {score} fuera de todos los rangos {tabla}")


def _baremo_por_nombre(tabla: dict, nombre: str):
    return tabla[match_name(nombre, list(tabla))]


def ref_intralaboral(respuestas: dict[int, str], forma: str, atiende_clientes=True, es_jefe=True) -> dict:
    """respuestas: {item: etiqueta}. Devuelve {'dimensiones', 'dominios', 'total'} con (bruto, transformado, nivel)."""
    R = REF[forma]
    dims, raw_dims = {}, {}
    for dominio, dim, items, _tol in R["items"]:
        factor = R["factores_dim"][match_name(dim, list(R["factores_dim"]))]
        baremo = _baremo_por_nombre(R["baremos_dim"], dim)
        es_emocional = "emocionales" in fold(dim)
        es_colab = "colaboradores" in fold(dim)
        if (es_emocional and not atiende_clientes) or (es_colab and not es_jefe):
            raw = 0
        else:
            raw = sum(R["direcciones"][i][ETIQUETAS_5.index(respuestas[i])] for i in items)
        raw_dims[(dominio, dim)] = raw
        t = round1(raw / factor * 100)
        dims[dim] = (raw, t, clasificar(t, baremo))

    doms = {}
    for dominio in dict.fromkeys(d for d, _ in raw_dims):
        raw = sum(v for (d, _), v in raw_dims.items() if d == dominio)
        factor = R["factores_dom"][match_name(dominio, list(R["factores_dom"]))]
        t = round1(raw / factor * 100)
        doms[dominio] = (raw, t, clasificar(t, _baremo_por_nombre(R["baremos_dom"], dominio)))

    raw_total = sum(raw_dims.values())
    t = round1(raw_total / R["factor_total"] * 100)
    return {"dimensiones": dims, "dominios": doms, "total": (raw_total, t, clasificar(t, R["baremo_total"]))}


def ref_extralaboral(respuestas: dict[int, str], grupo: int) -> dict:
    E = REF["extralaboral"]
    dims, raw_total = {}, 0
    for nombre, items, factor, _tol in E["dimensiones"]:
        raw = sum(E["direcciones"][i][ETIQUETAS_5.index(respuestas[i])] for i in items)
        raw_total += raw
        t = round1(raw / factor * 100)
        dims[nombre] = (raw, t, clasificar(t, _baremo_por_nombre(E["baremos"][grupo], nombre)))
    t = round1(raw_total / E["factor_total"] * 100)
    total_baremo = next(v for k, v in E["baremos"][grupo].items() if fold(k).startswith("total"))
    return {"dimensiones": dims, "total": (raw_total, t, clasificar(t, total_baremo))}


def ref_estres(respuestas: dict[int, str], grupo: int) -> tuple[float, float, str]:
    P = REF["estres"]["pesos"]
    s = {i: P[i][ETIQUETAS_ESTRES.index(respuestas[i])] for i in range(1, 32)}

    def prom(a, b):
        vals = [s[i] for i in range(a, b + 1)]
        return sum(vals) / len(vals)

    raw = prom(1, 8) * 4 + prom(9, 12) * 3 + prom(13, 22) * 2 + prom(23, 31) * 1
    t = round1(raw / 61.16 * 100)
    return raw, t, clasificar(t, REF["estres"]["baremos"][grupo])


def ref_total_general(raw_intra: float, raw_extra: float, forma: str) -> tuple[float, float, str]:
    raw = raw_intra + raw_extra
    t = round1(raw / REF[forma]["factor_general"] * 100)
    return raw, t, clasificar(t, REF["general"][forma])
