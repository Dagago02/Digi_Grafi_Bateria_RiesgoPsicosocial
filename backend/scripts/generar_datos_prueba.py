"""
Genera datos de PRUEBA realistas a través de la API (igual que si se digitaran en el Digitador).

Todo pasa por las mismas validaciones y cálculos que la digitación real:
  - Ficha de datos generales válida y coherente (tipo de cargo de acuerdo con la forma A/B).
  - Preguntas filtro respondidas Si/No y las secciones condicionales según la respuesta.
  - Cada trabajador tiene su propio "nivel de carga", para que las gráficas muestren todos los
    niveles de riesgo (de sin riesgo a muy alto) y no un resultado plano.

Uso (con la app corriendo):
    docker exec bateria_backend python -m scripts.generar_datos_prueba
    docker exec bateria_backend python -m scripts.generar_datos_prueba --empresas "Empresa X:10,Empresa Y:30"
"""
import argparse
import json
import random
import sys
import urllib.error
import urllib.request

from app.calculations.extralaboral import INVERSE_ITEMS_EXTRALABORAL
from app.calculations.intralaboral import INVERSE_ITEMS_FORMA_A, INVERSE_ITEMS_FORMA_B

API = "http://localhost:8000/api/v1"

EMPRESAS_POR_DEFECTO = [
    # nombre, NIT, ciudad, n empleados, carga media de la empresa (calibrada con los baremos oficiales:
    # 0.22 = mayoría sin riesgo/bajo, 0.26 = repartido, 0.30 = mayoría medio/alto)
    ("Panadería La Espiga S.A.S.", "901.100.001-1", "Bogotá, Cundinamarca", 10, 0.22),
    ("Logística Andina Ltda.", "901.200.002-2", "Medellín, Antioquia", 30, 0.26),
    ("Manufacturas del Valle S.A.", "901.300.003-3", "Cali, Valle del Cauca", 100, 0.30),
]

AREAS = {
    "A": ["Administración", "Recursos Humanos", "Contabilidad", "Comercial", "Calidad", "Sistemas"],
    "B": ["Producción", "Bodega", "Mantenimiento", "Despachos", "Servicios Generales"],
}
CARGOS = {
    "Jefatura - tiene personal a cargo": ["Jefe de Producción", "Coordinador Comercial", "Jefe de Bodega", "Gerente Administrativo"],
    "Profesional, analista, técnico, tecnólogo": ["Analista Contable", "Ingeniero de Calidad", "Técnico de Sistemas", "Profesional de Talento Humano"],
    "Auxiliar, asistente administrativo, asistente técnico": ["Auxiliar Administrativo", "Asistente Contable", "Auxiliar de Bodega", "Recepcionista"],
    "Operario, operador, ayudante, servicios generales": ["Operario de Producción", "Montacarguista", "Ayudante de Despachos", "Auxiliar de Aseo"],
}
CIUDADES = ["Bogotá, Cundinamarca", "Soacha, Cundinamarca", "Medellín, Antioquia", "Envigado, Antioquia",
            "Cali, Valle del Cauca", "Palmira, Valle del Cauca"]
NOMBRES_M = ["Carlos", "Andrés", "Luis", "Felipe", "Pedro", "Jorge", "Mateo", "Santiago", "Diego", "Esteban", "Julián", "Camilo"]
NOMBRES_F = ["Camila", "Sofía", "Natalia", "Valentina", "Andrea", "Paula", "Lucía", "Gabriela", "Mariana", "Daniela", "Laura", "Juliana"]
APELLIDOS = ["Rodríguez", "Gómez", "Martínez", "López", "Díaz", "Castro", "Hernández", "Ruiz", "Morales", "Torres",
             "Peña", "Muñoz", "Vargas", "Rojas", "Suárez", "Ortiz"]


def llamar(metodo, ruta, cuerpo=None):
    datos = json.dumps(cuerpo).encode() if cuerpo is not None else None
    req = urllib.request.Request(API + ruta, data=datos, method=metodo, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return json.loads(r.read() or "null")
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"{metodo} {ruta} -> {e.code}: {e.read().decode()[:400]}") from None


def puntaje_a_respuesta(rng, carga, inverso, maximo=4, dispersion=0.6):
    """Elige la respuesta (número de la escala) para que el puntaje de riesgo ronde la carga del trabajador."""
    riesgo = min(maximo, max(0, round(rng.gauss(carga * maximo, dispersion))))
    return str(riesgo if inverso else maximo - riesgo)


def ficha(rng, forma, tipo_cargo, ciudad_empresa, nombre_completo, sexo):
    anio = rng.randint(1962, 2004)
    antiguedad = rng.choice([0, 1, 1, 2, 3, 4, 5, 6, 8, 10, 12, 15, 20])
    return {
        1: nombre_completo,
        2: sexo,
        3: str(anio),
        4: rng.choice(["Soltero (a)", "Casado (a)", "Unión libre", "Separado (a)", "Divorciado (a)", "Viudo (a)"]),
        5: rng.choice(["Profesional completo", "Técnico / tecnológico completo", "Post-grado completo", "Profesional incompleto"]
                      if forma == "A" else
                      ["Primaria completa", "Bachillerato incompleto", "Bachillerato completo", "Técnico / tecnológico incompleto"]),
        6: rng.choice(CARGOS[tipo_cargo]),
        7: rng.choice(CIUDADES),
        8: rng.choice(["2", "3", "3", "4", "5"] if forma == "A" else ["1", "2", "2", "3"]),
        9: rng.choice(["Propia", "En arriendo", "Familiar"]),
        10: str(rng.randint(0, 5)),
        11: ciudad_empresa,
        12: str(antiguedad),
        13: rng.choice(CARGOS[tipo_cargo]),
        14: tipo_cargo,
        15: str(rng.randint(0, antiguedad)),
        16: rng.choice(AREAS[forma]),
        17: rng.choice(["Término indefinido", "Término indefinido", "Temporal de 1 año o más",
                        "Temporal de menos de 1 año", "Prestación de servicios"]),
        18: rng.choice(["8", "8", "8", "9", "10"]),
        19: rng.choice(["Fijo (diario, semanal, quincenal o mensual)", "Fijo (diario, semanal, quincenal o mensual)",
                        "Una parte fija y otra variable", "Todo variable (a destajo, por producción, por comisión)"]),
    }


def digitar(rng, pid, forma, tipo_cargo, ciudad_empresa, nombre, sexo, carga, est):
    respuestas = {}
    # Ficha de datos generales
    datos = ficha(rng, forma, tipo_cargo, ciudad_empresa, nombre, sexo)
    for q in est["datos_generales"]["preguntas"]:
        respuestas[q["db_id"]] = datos[q["id"]]

    # Intralaboral (con filtros)
    inversos = INVERSE_ITEMS_FORMA_A if forma == "A" else INVERSE_ITEMS_FORMA_B
    atiende_clientes = rng.random() < 0.6
    es_jefe = tipo_cargo.startswith("Jefatura")
    for sec in est[forma]["secciones"]:
        aplica = True
        if "condicional" in sec:
            texto = sec["condicional"]["pregunta_filtro"].lower()
            aplica = atiende_clientes if "clientes" in texto else es_jefe
            respuestas[sec["condicional"]["id_filtro"]] = "Si" if aplica else "No"
        if aplica:
            for q in sec["preguntas"]:
                respuestas[q["db_id"]] = puntaje_a_respuesta(rng, carga, q["id"] in inversos)

    # Extralaboral (carga parecida, con algo de variación propia)
    carga_extra = min(1, max(0, carga * 0.7 + rng.uniform(-0.1, 0.1)))
    for sec in est["extralaboral"]["secciones"]:
        for q in sec["preguntas"]:
            respuestas[q["db_id"]] = puntaje_a_respuesta(rng, carga_extra, q["id"] in INVERSE_ITEMS_EXTRALABORAL)

    # Estrés (escala 0-3: Siempre=3 ... Nunca=0; más alto = más síntomas)
    carga_estres = min(1, max(0, carga * 0.5 + rng.uniform(-0.08, 0.08)))
    for q in est["estres"]["preguntas"]:
        respuestas[q["db_id"]] = puntaje_a_respuesta(rng, carga_estres, True, maximo=3, dispersion=0.48)

    llamar("POST", "/answers/batch", {
        "participant_id": pid,
        "answers": [{"question_id": k, "value": v} for k, v in respuestas.items()],
        "estado_evaluacion": "completado",
    })


def crear_empresa(rng, nombre, nit, ciudad, n, carga_media, est, cedula_base):
    emp = llamar("POST", "/companies/", {
        "nombre": nombre, "NIT": nit, "estado": "activo", "direccion": ciudad,
        "email": None, "telefono": f"60{rng.randint(10000000, 99999999)}",
    })
    ev = llamar("POST", "/evaluations/", {
        "empresa_id": emp["id"], "nombre": "Evaluación de Riesgo Psicosocial 2026",
        "fecha_inicio": "2026-10-01", "fecha_fin": "2026-11-30",
    })
    for i in range(n):
        # ~35 % forma A (jefes y profesionales), ~65 % forma B (auxiliares y operarios)
        if rng.random() < 0.35:
            forma = "A"
            tipo_cargo = rng.choice(["Jefatura - tiene personal a cargo"] + ["Profesional, analista, técnico, tecnólogo"] * 3)
        else:
            forma = "B"
            tipo_cargo = rng.choice(["Auxiliar, asistente administrativo, asistente técnico"] + ["Operario, operador, ayudante, servicios generales"] * 2)
        sexo = rng.choice(["Masculino", "Femenino"])
        nombres = rng.choice(NOMBRES_M if sexo == "Masculino" else NOMBRES_F)
        apellidos = f"{rng.choice(APELLIDOS)} {rng.choice(APELLIDOS)}"
        p = llamar("POST", "/participants/", {
            "empresa_id": emp["id"], "evaluacion_id": ev["id"], "cedula": str(cedula_base + i),
            "nombres": nombres, "apellidos": apellidos, "tipo_forma": forma,
        })
        carga = min(0.95, max(0.02, rng.gauss(carga_media, 0.08)))
        digitar(rng, p["id"], forma, tipo_cargo, ciudad, f"{nombres} {apellidos}", sexo, carga, est)
        if (i + 1) % 10 == 0 or i + 1 == n:
            print(f"   {nombre}: {i + 1}/{n} digitados", flush=True)
    return emp, ev


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--empresas", help='Lista "Nombre:empleados,..." (por defecto: 3 empresas de 10, 30 y 100)')
    ap.add_argument("--semilla", type=int, default=2026, help="Semilla aleatoria (misma semilla = mismos datos)")
    args = ap.parse_args()

    rng = random.Random(args.semilla)
    if args.empresas:
        empresas = []
        for k, item in enumerate(args.empresas.split(",")):
            nombre, n = item.rsplit(":", 1)
            empresas.append((nombre.strip(), f"902.{k:03d}.{rng.randint(100, 999)}-{k}", CIUDADES[k % len(CIUDADES)], int(n), 0.26))
    else:
        empresas = EMPRESAS_POR_DEFECTO

    est = {f: llamar("GET", f"/questions/structure/{f}") for f in ("datos_generales", "A", "B", "extralaboral", "estres")}
    for k, (nombre, nit, ciudad, n, carga) in enumerate(empresas):
        print(f"-> {nombre} ({n} empleados)", flush=True)
        crear_empresa(rng, nombre, nit, ciudad, n, carga, est, cedula_base=1_000_000_000 + k * 100_000)
    print("Listo.")


if __name__ == "__main__":
    try:
        main()
    except RuntimeError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        sys.exit(1)
