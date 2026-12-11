/**
 * Comprueba que "Base de Datos Externa" muestra lo mismo que el dashboard normal.
 *
 * Por cada evaluación con participantes completados: exporta el Excel, lo lee con el mismo código
 * de la pantalla y compara los conteos con los que calcula el servidor. Solo lee, no modifica datos.
 *
 * Uso (con el programa encendido):  docker exec bateria_frontend npm test
 */
import test from 'node:test';
import assert from 'node:assert/strict';
import { calculateDepartmentAverages, parseIntralaboralData } from '../src/utils/external-parsers/intralaboralParser';
import { formaConDatos } from '../src/utils/dashboardUtils';
import { RISK_LEVELS, getRiskChartColor } from '../src/utils/riskColors';

const API = process.env.API_URL || 'http://backend:8000/api/v1';

// El navegador trae FileReader; Node no.
(globalThis as any).FileReader = class {
  onload: any;
  onerror: any;
  readAsArrayBuffer(file: Blob) {
    file.arrayBuffer().then((b) => this.onload({ target: { result: b } }), () => this.onerror());
  }
};

const getJson = async (ruta: string) => {
  const r = await fetch(API + ruta);
  assert.ok(r.ok, `${ruta} respondió ${r.status}`);
  return r.json();
};

const conteos = (d: any) => d && {
  muyAlto: d.muyAlto, alto: d.alto, medio: d.medio, bajo: d.bajo, sinRiesgo: d.sinRiesgo, total: d.total,
};

/** { nombre: conteos } sin las entradas vacías (el servidor no envía las de una forma sin participantes). */
const porClave = (dic: Record<string, any>) =>
  Object.fromEntries(Object.entries(dic).filter(([, d]) => d?.total > 0).map(([k, d]) => [k, conteos(d)]));

/** Semáforo como lista de "fila | sección | forma | puntaje | nivel", solo con las celdas que tienen puntaje. */
const celdas = (filas: any[]) => filas.flatMap((f) =>
  Object.entries({ ...f.values, TOTAL: f.total }).flatMap(([seccion, v]: [string, any]) =>
    ['formaA', 'formaB'].filter((k) => v[k].score !== null)
      .map((k) => [f.dimension, seccion, k, v[k].score, v[k].riskLevel].join(' | '))));

test('el Excel exportado da los mismos dashboards que el servidor', async () => {
  const evaluaciones = await getJson('/evaluations/');
  const oficiales = await getJson('/results/baremos-oficiales');
  let comparadas = 0;

  for (const { id } of evaluaciones) {
    const r = await fetch(`${API}/results/evaluation/${id}/dashboard-stats`);
    if (r.status === 404) continue;
    const servidor = (await r.json()).intralaboral;
    if (servidor.totalFormaA + servidor.totalFormaB === 0) continue;

    const excel = await fetch(`${API}/results/export/evaluation/${id}/excel`);
    const archivo = (await excel.blob()) as File;
    const externo: any = await parseIntralaboralData(archivo);

    const semaforos: any = await getJson(`/results/evaluation/${id}/baremos-por-departamento`);
    const semaforosExt: any = await calculateDepartmentAverages(archivo, oficiales);
    for (const tabla of ['rows', 'extralaboral', 'estres']) {
      assert.ok(celdas(semaforos[tabla]).length > 0, `semáforo ${tabla} vacío: evaluación ${id}`);
      assert.deepEqual(celdas(semaforosExt[tabla]), celdas(semaforos[tabla]), `semáforo ${tabla}: evaluación ${id}`);
    }

    for (const f of ['A', 'B']) {
      const en = `evaluación ${id}, forma ${f}`;
      for (const grupo of ['dimensiones', 'dominios']) {
        assert.deepEqual(porClave(externo[`${grupo}_${f}`]), porClave(servidor[`${grupo}_${f}`]), `${grupo}: ${en}`);
      }
      assert.deepEqual(conteos(externo[`consolidado_${f}`]), conteos(servidor[`consolidado_${f}`]), `consolidado: ${en}`);
      assert.deepEqual(porClave(externo[`extralaboral${f}`]), porClave(servidor[`extralaboral${f}`]), `extralaboral: ${en}`);
      assert.deepEqual(conteos(externo[`estres${f}`].consolidadoEstres), conteos(servidor[`estres${f}`].consolidadoEstres), `estrés: ${en}`);
    }
    comparadas++;
  }
  assert.ok(comparadas > 0, 'No hay evaluaciones con participantes completados para comparar');
  console.log(`Evaluaciones comparadas: ${comparadas}`);
});

test('cada nivel de riesgo tiene su color, también los de estrés', () => {
  const color = { 'Muy bajo': 'sinRiesgo', Bajo: 'bajo', Medio: 'medio', Alto: 'alto', 'Muy alto': 'muyAlto', 'Riesgo bajo': 'bajo', 'Sin riesgo o riesgo despreciable': 'sinRiesgo' } as const;
  for (const [nivel, clave] of Object.entries(color)) assert.equal(getRiskChartColor(nivel), RISK_LEVELS[clave].chartColor, nivel);
});

test('se abre la forma que tiene datos', () => {
  assert.equal(formaConDatos(3, 5), 'A');
  assert.equal(formaConDatos(0, 5), 'B');
  assert.equal(formaConDatos(0, 0), 'A');
});
