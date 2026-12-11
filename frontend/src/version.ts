/**
 * Versiones del programa: ÚNICO lugar donde se cambia el número y se anotan las novedades.
 * La primera de la lista es la versión actual (la que se ve en el menú lateral).
 *
 * Numeración:  1.0.X corrección pequeña · 1.X.0 función nueva · X.0.0 cambio muy grande.
 * Las novedades las lee el cliente: escribirlas en lenguaje sencillo.
 *
 * La versión del motor de cálculo es aparte (backend/app/calculations/version.py) y solo cambia
 * si cambian las fórmulas o los baremos.
 */
export interface Version {
  numero: string;
  fecha: string; // AAAA-MM-DD
  cambios: string[];
}

export const VERSIONES: Version[] = [
  {
    numero: '1.2.0',
    fecha: '2026-12-10',
    cambios: [
      'Baremos: ahora hay tres semáforos: intralaboral, extralaboral y estrés, en Resultados y en Base Externa.',
      'Baremos: nueva columna TOTAL con el resultado de toda la empresa. Es el promedio de las secciones y no cambia al filtrar.',
      'Baremos: el Excel que se exporta trae una hoja por cada semáforo, y al imprimir la tabla se ajusta al ancho de la hoja.',
    ],
  },
  {
    numero: '1.1.0',
    fecha: '2026-12-10',
    cambios: [
      'Base Externa: las gráficas de dimensiones intralaborales ya muestran los datos del Excel (antes salían en 0).',
      'Intralaboral, Extralaboral y Estrés abren directamente la Forma B cuando no hay datos de la Forma A.',
      'Excel exportado: corregido el título de la columna "Influencia del trabajo sobre el entorno extralaboral" de la Forma B.',
      'El programa muestra su número de versión y esta lista de novedades.',
    ],
  },
  {
    numero: '1.0.0',
    fecha: '2026-11-29',
    cambios: ['Primera versión instalada.'],
  },
];

export const VERSION_ACTUAL = VERSIONES[0].numero;
