/**
 * Lectura y validación de respuestas del Digitador (sin dependencias de React, para poder probarlas).
 * La validez replica la del backend (app/services/respuestas.py).
 */

/** Forma mínima de una pregunta de la estructura del cuestionario. */
export interface PreguntaBase {
  id: number;
  tipo?: string;
  opciones?: any[];
}

// Compara textos sin mayúsculas, tildes ni espacios sobrantes
export const plegar = (t: string) => t.normalize('NFD').replace(/[\u0300-\u036f]/g, '').trim().toLowerCase();
const SINONIMOS: Record<string, string> = { 'a veces': 'algunas veces', 'algunas veces': 'a veces' };

/** Respuestas guardadas como texto ("Siempre") se muestran marcadas en la opción con ese nombre. */
export const valorDeOpcion = (raw: string, opciones: { valor: string; etiqueta: string }[]): string => {
  if (!raw || opciones.length === 0 || opciones.some((o) => o.valor === raw)) return raw;
  const r = plegar(raw);
  const op = opciones.find((o) => plegar(o.etiqueta) === r || plegar(o.etiqueta) === SINONIMOS[r]);
  return op ? op.valor : raw;
};

export type Escala = { valor: number; etiqueta: string }[] | undefined;

/** Opciones que se muestran para una pregunta: las propias (ficha) o la escala del cuestionario. */
export const opcionesDe = (question: PreguntaBase, scale: Escala): { valor: string; etiqueta: string }[] => {
  if (Array.isArray(question.opciones) && question.opciones.length > 0) {
    return question.opciones.map((opt: any) =>
      typeof opt === 'string'
        ? { valor: opt, etiqueta: opt }
        : {
            valor: String(opt.valor ?? opt.value ?? opt.etiqueta ?? opt.label ?? ''),
            etiqueta: opt.etiqueta ?? opt.label ?? String(opt.valor ?? opt.value ?? ''),
          }
    );
  }
  return scale && scale.length > 0 ? scale.map((s) => ({ valor: String(s.valor), etiqueta: s.etiqueta })) : [];
};

/**
 * Una respuesta cuenta como respondida solo si es VÁLIDA (igual que en el backend): un valor guardado
 * que no corresponde a ninguna opción (p. ej. "A veces" en una pregunta filtro) cuenta como faltante.
 */
export const respuestaValida = (question: PreguntaBase, raw: string, scale: Escala): boolean => {
  const v = (raw ?? '').trim();
  if (!v) return false;
  if (question.id === 0) return v === 'Si' || v === 'No'; // pregunta filtro
  const opciones = opcionesDe(question, scale);
  if (opciones.length > 0) {
    const valor = valorDeOpcion(v, opciones);
    return opciones.some((o) => o.valor === valor);
  }
  if (question.tipo === 'numero') return /^\d+$/.test(v);
  return true;
};

