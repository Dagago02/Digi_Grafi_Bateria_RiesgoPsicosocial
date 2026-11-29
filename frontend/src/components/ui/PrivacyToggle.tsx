import React from 'react';
import { Eye, EyeOff } from 'lucide-react';

interface PrivacyToggleProps {
  /** true = datos personales ocultos (***). */
  privacyMode: boolean;
  onToggle: () => void;
  compact?: boolean;
}

/**
 * Botón único de "Mostrar / Ocultar datos" personales (nombre y cédula).
 * Se usa en la página de Participantes y en el modal de Resultados Individuales
 * con el mismo estado, para que ambos se comporten igual.
 */
export const PrivacyToggle: React.FC<PrivacyToggleProps> = ({ privacyMode, onToggle, compact }) => (
  <button
    type="button"
    className={`btn ${privacyMode ? 'btn-primary' : 'btn-secondary'}`}
    style={compact ? { padding: '4px 10px', fontSize: '0.8rem' } : undefined}
    onClick={onToggle}
    title="Modo Privacidad"
  >
    {privacyMode ? <EyeOff size={compact ? 14 : 18} /> : <Eye size={compact ? 14 : 18} />}
    {privacyMode ? ' Ocultar Datos' : ' Mostrar Datos'}
  </button>
);

const CLAVE_PRIVACIDAD = 'participantes.privacidad';

/** Estado de privacidad compartido y recordado entre visitas. */
export const usePrivacyMode = (): [boolean, () => void] => {
  const [privacyMode, setPrivacyMode] = React.useState<boolean>(() => {
    try {
      return localStorage.getItem(CLAVE_PRIVACIDAD) === '1';
    } catch {
      return false;
    }
  });

  const toggle = React.useCallback(() => {
    setPrivacyMode((prev) => {
      const next = !prev;
      try {
        localStorage.setItem(CLAVE_PRIVACIDAD, next ? '1' : '0');
      } catch {
        /* almacenamiento no disponible */
      }
      return next;
    });
  }, []);

  return [privacyMode, toggle];
};
