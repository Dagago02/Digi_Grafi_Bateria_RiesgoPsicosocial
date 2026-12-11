import React, { useEffect, useState } from 'react';
import { NavLink } from 'react-router-dom';
import { 
  Building2, 
  LayoutDashboard, 
  ClipboardList, 
  Users, 
  BarChart3, 
  Settings,
  Activity,
  FileSpreadsheet,
  Sun,
  Moon
} from 'lucide-react';
import { NovedadesModal } from './NovedadesModal';
import { VERSION_ACTUAL } from '../version';

interface LayoutProps {
  children: React.ReactNode;
}

type Tema = 'light' | 'dark';

const leerTema = (): Tema => {
  try {
    return localStorage.getItem('tema') === 'dark' ? 'dark' : 'light';
  } catch {
    return 'light';
  }
};

export const Layout: React.FC<LayoutProps> = ({ children }) => {
  // Modo día por defecto; la elección del usuario se recuerda en localStorage.
  const [tema, setTema] = useState<Tema>(leerTema);
  const [verNovedades, setVerNovedades] = useState(false);

  useEffect(() => {
    if (tema === 'dark') document.documentElement.setAttribute('data-theme', 'dark');
    else document.documentElement.removeAttribute('data-theme');
    try {
      localStorage.setItem('tema', tema);
    } catch {
      /* almacenamiento no disponible */
    }
  }, [tema]);

  return (
    <div className="app-container">
      <aside className="sidebar">
        <div className="sidebar-brand">
          <Activity size={24} />
          <span>Riesgo Psicosocial</span>
        </div>
        
        <nav className="sidebar-menu">
          <NavLink 
            to="/" 
            className={({ isActive }) => `sidebar-link ${isActive ? 'active' : ''}`}
          >
            <LayoutDashboard size={20} />
            <span>Dashboard</span>
          </NavLink>
          
          <NavLink 
            to="/companies" 
            className={({ isActive }) => `sidebar-link ${isActive ? 'active' : ''}`}
          >
            <Building2 size={20} />
            <span>Empresas</span>
          </NavLink>
          
          <NavLink 
            to="/evaluations" 
            className={({ isActive }) => `sidebar-link ${isActive ? 'active' : ''}`}
          >
            <ClipboardList size={20} />
            <span>Evaluaciones</span>
          </NavLink>
          
          <NavLink 
            to="/participants" 
            className={({ isActive }) => `sidebar-link ${isActive ? 'active' : ''}`}
          >
            <Users size={20} />
            <span>Participantes</span>
          </NavLink>
          
          <NavLink 
            to="/results" 
            className={({ isActive }) => `sidebar-link ${isActive ? 'active' : ''}`}
          >
            <BarChart3 size={20} />
            <span>Resultados</span>
          </NavLink>
          
          <NavLink 
            to="/external-db" 
            className={({ isActive }) => `sidebar-link ${isActive ? 'active' : ''}`}
          >
            <FileSpreadsheet size={20} />
            <span>Base Externa</span>
          </NavLink>
          
          {/* <NavLink 
            to="/reports" 
            className={({ isActive }) => `sidebar-link ${isActive ? 'active' : ''}`}
            onClick={(e) => e.preventDefault()} // Disabled/placeholder for now
            style={{ opacity: 0.5, cursor: 'not-allowed' }}
          >
            <FileText size={20} />
            <span>Reportes</span>
          </NavLink> */}
          
          <NavLink 
            to="/settings" 
            className={({ isActive }) => `sidebar-link ${isActive ? 'active' : ''}`}
            onClick={(e) => e.preventDefault()} // Disabled/placeholder for now
            style={{ opacity: 0.5, cursor: 'not-allowed' }}
          >
            <Settings size={20} />
            <span>Configuración</span>
          </NavLink>
        </nav>

        <button className="sidebar-version" onClick={() => setVerNovedades(true)} title="Ver novedades">
          Versión {VERSION_ACTUAL}
        </button>
      </aside>

      <main className="main-content">
        <header className="topbar">
          <div style={{ fontWeight: 500, fontSize: '0.95rem', color: 'var(--text-secondary)' }}>
            Consola de Administración
          </div>
          <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
            <button
              className="btn btn-secondary"
              style={{ padding: '6px 12px', fontSize: '0.85rem' }}
              onClick={() => setTema(tema === 'dark' ? 'light' : 'dark')}
              title={tema === 'dark' ? 'Cambiar a modo día' : 'Cambiar a modo noche'}
            >
              {tema === 'dark' ? <Sun size={16} /> : <Moon size={16} />}
              {tema === 'dark' ? 'Modo día' : 'Modo noche'}
            </button>
            <span style={{ fontSize: '0.85rem', color: 'var(--success)', backgroundColor: 'var(--success-bg)', padding: '4px 8px', borderRadius: '50px', fontWeight: 'bold' }}>
              Modo Local
            </span>
          </div>
        </header>
        
        <div className="page-container">
          {children}
        </div>
      </main>

      {verNovedades && <NovedadesModal onClose={() => setVerNovedades(false)} />}
    </div>
  );
};
