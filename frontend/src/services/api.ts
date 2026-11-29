import axios from 'axios';

// Get API URL from env, or default to localhost:8000/api/v1
const API_URL = (import.meta as any).env?.VITE_API_URL || 'http://localhost:8000/api/v1';

const api = axios.create({
  baseURL: API_URL,
  headers: {
    'Content-Type': 'application/json',
  },
});

/**
 * Convierte cualquier error de la API en un texto para mostrar.
 * FastAPI devuelve `detail` como texto (errores de negocio) o como lista de objetos
 * (errores de validación 422). Antes se pasaba la lista directo a React y la pantalla se rompía.
 */
export function mensajeError(err: any, porDefecto = 'Ocurrió un error inesperado.'): string {
  const detail = err?.response?.data?.detail;
  if (typeof detail === 'string') return detail;
  if (Array.isArray(detail)) {
    return detail
      .map((d: any) => {
        const campo = Array.isArray(d?.loc) ? d.loc.filter((x: any) => x !== 'body').join('.') : '';
        return campo ? `${campo}: ${d?.msg ?? ''}` : String(d?.msg ?? d);
      })
      .join('; ');
  }
  if (err?.code === 'ERR_NETWORK') return 'No hay conexión con el servidor (¿está encendido el backend?).';
  return porDefecto;
}

export default api;
