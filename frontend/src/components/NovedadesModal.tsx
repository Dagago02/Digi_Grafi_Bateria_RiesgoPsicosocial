import React, { useEffect, useState } from 'react';
import { X } from 'lucide-react';
import api from '../services/api';
import { VERSIONES } from '../version';

const formatoFecha = (iso: string) => iso.split('-').reverse().join('/');

export const NovedadesModal: React.FC<{ onClose: () => void }> = ({ onClose }) => {
  const [motor, setMotor] = useState('…');

  useEffect(() => {
    api.get('/health')
      .then((res) => setMotor(res.data.algorithm_version))
      .catch(() => setMotor('sin conexión con el servidor'));
  }, []);

  return (
    <div className="modal-overlay" onClick={onClose}>
      <div
        className="modal-content"
        role="dialog"
        aria-label="Novedades"
        style={{ maxHeight: '85vh', overflowY: 'auto' }}
        onClick={(e) => e.stopPropagation()}
      >
        <div className="modal-header">
          <h2 className="modal-title">Novedades</h2>
          <button className="modal-close" onClick={onClose} aria-label="Cerrar">
            <X size={20} />
          </button>
        </div>

        {VERSIONES.map((v, i) => (
          <section key={v.numero} style={{ marginBottom: '20px' }}>
            <h3 style={{ fontSize: '1rem', fontWeight: 600, marginBottom: '8px' }}>
              Versión {v.numero}
              <span style={{ fontWeight: 400, fontSize: '0.85rem', color: 'var(--text-secondary)' }}>
                {' '}· {formatoFecha(v.fecha)}{i === 0 ? ' · instalada' : ''}
              </span>
            </h3>
            <ul style={{ paddingLeft: '20px', display: 'grid', gap: '6px', color: 'var(--text-secondary)', fontSize: '0.9rem' }}>
              {v.cambios.map((c) => <li key={c}>{c}</li>)}
            </ul>
          </section>
        ))}

        <p style={{ fontSize: '0.8rem', color: 'var(--text-secondary)', borderTop: '1px solid var(--border-color)', paddingTop: '12px' }}>
          Motor de cálculo (fórmulas y baremos): {motor}
        </p>
      </div>
    </div>
  );
};
