import React, { useEffect, useState } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import { ArrowLeft, Save, CheckCircle2, AlertCircle, AlertTriangle, ChevronRight, ChevronLeft } from 'lucide-react';
import api, { mensajeError } from '../services/api';

interface Participant {
  id: number;
  empresa_id: number;
  evaluacion_id: number;
  cedula: string;
  nombres: string;
  apellidos: string;
  tipo_forma: string;
  estado_evaluacion: string;
  empresa_nombre?: string;
  evaluacion_nombre?: string;
}

interface Question {
  id: number;
  texto: string;
  db_id?: number | null;
  opciones?: any[];
  tipo?: string;
  ayuda?: string;
}

interface Condicional {
  pregunta_filtro: string;
  id_filtro: number;
  tipo_filtro: string;
  aplica_si: string;
}

interface Section {
  nombre: string;
  condicional?: Condicional;
  preguntas: Question[];
}

interface ScaleOption {
  valor: number;
  etiqueta: string;
}

interface QuestionnaireStructure {
  cuestionario_id: string;
  nombre: string;
  instrucciones?: string;
  escala_respuesta?: ScaleOption[];
  secciones?: Section[];
  preguntas?: Question[];
}

type QuestionnaireType = 'datos_generales' | 'intralaboral' | 'extralaboral' | 'estres';

const ORDEN_TABS: QuestionnaireType[] = ['datos_generales', 'intralaboral', 'extralaboral', 'estres'];
const NOMBRE_TAB: Record<QuestionnaireType, string> = {
  datos_generales: 'Datos Generales',
  intralaboral: 'Intralaboral',
  extralaboral: 'Extralaboral',
  estres: 'Estrés',
};

function questionDbId(q: Question): number | undefined {
  return q.db_id ?? undefined;
}

export const Digitador: React.FC = () => {
  const { participantId } = useParams<{ participantId: string }>();
  const navigate = useNavigate();

  const [participant, setParticipant] = useState<Participant | null>(null);
  const [activeTab, setActiveTab] = useState<QuestionnaireType>('datos_generales');

  // Questionnaires Data
  const [structDG, setStructDG] = useState<QuestionnaireStructure | null>(null);
  const [structIntra, setStructIntra] = useState<QuestionnaireStructure | null>(null);
  const [structExtra, setStructExtra] = useState<QuestionnaireStructure | null>(null);
  const [structEstres, setStructEstres] = useState<QuestionnaireStructure | null>(null);

  // Map of question_id -> value
  const [answers, setAnswers] = useState<Record<number, string>>({});
  // Hay cambios sin guardar (para avisar antes de salir)
  const [dirty, setDirty] = useState<boolean>(false);
  // Advertencias del backend (p. ej. la forma no coincide con la pregunta 14 de la ficha)
  const [advertencias, setAdvertencias] = useState<string[]>([]);

  const [loading, setLoading] = useState<boolean>(true);
  const [saving, setSaving] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  useEffect(() => {
    if (participantId) {
      loadData(Number(participantId));
    }
  }, [participantId]);

  // Aviso del navegador si se cierra o recarga la pestaña con cambios sin guardar
  useEffect(() => {
    if (!dirty) return;
    const handler = (e: BeforeUnloadEvent) => {
      e.preventDefault();
      e.returnValue = '';
    };
    window.addEventListener('beforeunload', handler);
    return () => window.removeEventListener('beforeunload', handler);
  }, [dirty]);

  const loadCompletitud = async (id: number) => {
    try {
      const res = await api.get(`/participants/${id}/completitud`);
      setAdvertencias(res.data.advertencias || []);
    } catch {
      setAdvertencias([]);
    }
  };

  const loadData = async (id: number) => {
    setLoading(true);
    setError(null);
    try {
      const partRes = await api.get(`/participants/${id}`);
      const part: Participant = partRes.data;
      setParticipant(part);

      const formaIntra = part.tipo_forma || 'A';

      const [resDG, resIntra, resExtra, resEstres, resAnswers] = await Promise.all([
        api.get('/questions/structure/datos_generales'),
        api.get(`/questions/structure/${formaIntra}`),
        api.get('/questions/structure/extralaboral'),
        api.get('/questions/structure/estres'),
        api.get(`/answers/participant/${id}`),
      ]);

      setStructDG(resDG.data);
      setStructIntra(resIntra.data);
      setStructExtra(resExtra.data);
      setStructEstres(resEstres.data);

      const existingAnswersMap: Record<number, string> = {};
      resAnswers.data.forEach((ans: any) => {
        existingAnswersMap[ans.question_id] = ans.value;
      });
      setAnswers(existingAnswersMap);
      setDirty(false);
      loadCompletitud(id);
    } catch (err: any) {
      setError(mensajeError(err, 'Error al cargar información del participante o cuestionarios.'));
    } finally {
      setLoading(false);
    }
  };

  const handleAnswerChange = (questionId: number, value: string) => {
    setAnswers((prev) => ({
      ...prev,
      [questionId]: value,
    }));
    setDirty(true);
  };

  /** Guarda en el backend. Devuelve true si se guardó. */
  const saveAnswers = async (newStatus?: string): Promise<boolean> => {
    if (!participant) return false;
    setSaving(true);
    setError(null);
    setSuccess(null);

    const answersList = Object.entries(answers).map(([qId, val]) => ({
      question_id: Number(qId),
      value: val ?? '',
    }));

    let ok = false;
    try {
      await api.post('/answers/batch', {
        participant_id: participant.id,
        answers: answersList,
        estado_evaluacion: newStatus || (participant.estado_evaluacion === 'completado' ? 'completado' : 'en_progreso'),
      });
      setSuccess(newStatus === 'completado' ? 'Encuesta marcada como completada.' : 'Respuestas guardadas exitosamente.');
      setDirty(false);
      ok = true;
    } catch (err: any) {
      // Si el backend guardó las respuestas pero rechazó "completado", el mensaje lo indica
      const msg = mensajeError(err, 'Error al guardar las respuestas.');
      setError(msg);
      if (msg.startsWith('Las respuestas se guardaron')) setDirty(false);
    } finally {
      setSaving(false);
    }
    // Releer el estado real del participante (el backend decide si queda "completado")
    try {
      const partRes = await api.get(`/participants/${participant.id}`);
      setParticipant(partRes.data);
    } catch {
      /* sin conexión: se conserva el estado mostrado */
    }
    loadCompletitud(participant.id);
    return ok;
  };

  const structPorTab: Record<QuestionnaireType, QuestionnaireStructure | null> = {
    datos_generales: structDG,
    intralaboral: structIntra,
    extralaboral: structExtra,
    estres: structEstres,
  };
  const currentStruct = structPorTab[activeTab];

  // Preguntas que aplican (las secciones con filtro "No" no aplican)
  const getApplicableQuestions = (struct: QuestionnaireStructure | null): Question[] => {
    if (!struct) return [];
    if (struct.secciones) {
      let applicable: Question[] = [];
      struct.secciones.forEach((sec) => {
        const hasFilter = !!sec.condicional;
        const filterValue = hasFilter ? answers[sec.condicional!.id_filtro] || '' : '';
        const showQuestions = !hasFilter || filterValue === sec.condicional!.aplica_si;
        if (hasFilter) {
          applicable.push({
            id: 0,
            db_id: sec.condicional!.id_filtro,
            texto: sec.condicional!.pregunta_filtro,
            tipo: sec.condicional!.tipo_filtro,
          });
        }
        if (showQuestions) {
          applicable = [...applicable, ...sec.preguntas];
        }
      });
      return applicable;
    }
    return struct.preguntas || [];
  };

  const estaRespondida = (q: Question) => {
    const qid = questionDbId(q);
    return qid !== undefined && answers[qid] !== undefined && String(answers[qid]).trim() !== '';
  };

  const activeQuestions = getApplicableQuestions(currentStruct);
  const answeredActiveCount = activeQuestions.filter(estaRespondida).length;
  const activeProgressPercent = activeQuestions.length > 0 ? Math.round((answeredActiveCount / activeQuestions.length) * 100) : 0;

  // Resumen de faltantes por sección (para que el digitador sepa qué le falta)
  const faltantesPorSeccion = ORDEN_TABS.map((tab) => {
    const pendientes = getApplicableQuestions(structPorTab[tab]).filter((q) => !estaRespondida(q));
    return { tab, cantidad: pendientes.length, ejemplos: pendientes.slice(0, 8).map((q) => (q.id ? String(q.id) : 'filtro')) };
  });
  const isFullyCompleted = (): boolean =>
    ORDEN_TABS.every((t) => structPorTab[t] !== null) && faltantesPorSeccion.every((f) => f.cantidad === 0);

  const volver = () => {
    if (dirty && !window.confirm('Hay cambios sin guardar. ¿Desea salir sin guardar?')) return;
    navigate('/participants');
  };

  const irASiguiente = async () => {
    const idx = ORDEN_TABS.indexOf(activeTab);
    const ok = await saveAnswers();
    if (ok && idx < ORDEN_TABS.length - 1) {
      setActiveTab(ORDEN_TABS[idx + 1]);
      window.scrollTo({ top: 0, behavior: 'smooth' });
    }
  };

  return (
    <div style={{ maxWidth: '1100px', margin: '0 auto' }}>
      {/* Top Header Bar */}
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '20px' }}>
        <button className="btn btn-secondary" onClick={volver}>
          <ArrowLeft size={18} />
          Volver a Participantes
        </button>

        <div style={{ display: 'flex', gap: '12px' }}>
          <button className="btn btn-secondary" onClick={() => saveAnswers('en_progreso')} disabled={saving}>
            <Save size={18} />
            {saving ? 'Guardando...' : 'Guardar Borrador'}
          </button>
          <button 
            className="btn btn-primary" 
            onClick={() => saveAnswers('completado')} 
            disabled={saving || !isFullyCompleted()}
            title={!isFullyCompleted() ? "Debe responder todas las preguntas obligatorias de las 4 secciones" : ""}
          >
            <CheckCircle2 size={18} />
            Marcar como Completado
          </button>
        </div>
      </div>

      {error && (
        <div className="alert alert-error">
          <AlertCircle size={20} />
          <span>{error}</span>
        </div>
      )}

      {advertencias.map((a, i) => (
        <div key={i} className="alert alert-error" style={{ backgroundColor: 'rgba(245, 158, 11, 0.12)', borderColor: 'rgba(245, 158, 11, 0.4)', color: '#fbbf24' }}>
          <AlertTriangle size={20} />
          <span>{a}</span>
        </div>
      ))}

      {!loading && !isFullyCompleted() && (
        <div style={{ marginBottom: '16px', padding: '12px 16px', borderRadius: '8px', backgroundColor: 'rgba(59, 130, 246, 0.08)', color: '#94a3b8', fontSize: '0.88rem' }}>
          <strong style={{ color: '#cbd5e1' }}>Falta por responder: </strong>
          {faltantesPorSeccion.filter((f) => f.cantidad > 0).map((f) => (
            <span key={f.tab} style={{ marginRight: '16px' }}>
              <button
                type="button"
                onClick={() => setActiveTab(f.tab)}
                style={{ background: 'none', border: 'none', color: '#60a5fa', cursor: 'pointer', padding: 0, textDecoration: 'underline' }}
              >
                {NOMBRE_TAB[f.tab]}
              </button>
              : {f.cantidad} (preg. {f.ejemplos.join(', ')}{f.cantidad > f.ejemplos.length ? '…' : ''})
            </span>
          ))}
        </div>
      )}

      {success && (
        <div className="alert alert-success">
          <CheckCircle2 size={20} />
          <span>{success}</span>
        </div>
      )}

      {/* Participant Info Banner */}
      {participant && (
        <div className="card" style={{ marginBottom: '20px', padding: '20px 24px', background: 'linear-gradient(135deg, rgba(30,41,59,0.9), rgba(15,23,42,0.95))', border: '1px solid rgba(255,255,255,0.1)' }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '16px' }}>
            <div>
              <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
                <h2 style={{ fontSize: '1.25rem', fontWeight: 700, margin: 0, color: '#f8fafc' }}>
                  {participant.nombres} {participant.apellidos}
                </h2>
                <span className="badge" style={{ backgroundColor: 'rgba(59, 130, 246, 0.2)', color: '#60a5fa', fontWeight: 700 }}>
                  Cédula: {participant.cedula}
                </span>
                <span
                  className="badge"
                  style={{
                    backgroundColor: participant.tipo_forma === 'A' ? 'rgba(168, 85, 247, 0.2)' : 'rgba(236, 72, 153, 0.2)',
                    color: participant.tipo_forma === 'A' ? '#c084fc' : '#f472b6',
                    fontWeight: 700,
                  }}
                >
                  Forma {participant.tipo_forma || 'A'}
                </span>
              </div>
              <div style={{ color: '#94a3b8', fontSize: '0.9rem', marginTop: '6px' }}>
                Empresa: <strong style={{ color: '#e2e8f0' }}>{participant.empresa_nombre}</strong> | Evaluación: <strong style={{ color: '#e2e8f0' }}>{participant.evaluacion_nombre}</strong>
              </div>
            </div>

            <div>
              <span
                className={`badge ${
                  participant.estado_evaluacion === 'completado'
                    ? 'badge-success'
                    : participant.estado_evaluacion === 'en_progreso'
                    ? 'badge-active'
                    : 'badge-inactive'
                }`}
                style={{ fontSize: '0.9rem', padding: '6px 14px' }}
              >
                Estado: {participant.estado_evaluacion}
              </span>
            </div>
          </div>
        </div>
      )}

      {/* Tabs Navigation */}
      <div style={{ display: 'flex', gap: '8px', marginBottom: '20px', borderBottom: '1px solid var(--border-color)', paddingBottom: '2px', overflowX: 'auto' }}>
        <button
          className={`btn ${activeTab === 'datos_generales' ? 'btn-primary' : 'btn-secondary'}`}
          onClick={() => setActiveTab('datos_generales')}
          style={{ borderRadius: '8px 8px 0 0' }}
        >
          1. Datos Generales
        </button>

        <button
          className={`btn ${activeTab === 'intralaboral' ? 'btn-primary' : 'btn-secondary'}`}
          onClick={() => setActiveTab('intralaboral')}
          style={{ borderRadius: '8px 8px 0 0' }}
        >
          2. Intralaboral (Forma {participant?.tipo_forma || 'A'})
        </button>

        <button
          className={`btn ${activeTab === 'extralaboral' ? 'btn-primary' : 'btn-secondary'}`}
          onClick={() => setActiveTab('extralaboral')}
          style={{ borderRadius: '8px 8px 0 0' }}
        >
          3. Extralaboral
        </button>

        <button
          className={`btn ${activeTab === 'estres' ? 'btn-primary' : 'btn-secondary'}`}
          onClick={() => setActiveTab('estres')}
          style={{ borderRadius: '8px 8px 0 0' }}
        >
          4. Estrés
        </button>
      </div>

      {/* Active Questionnaire Container */}
      {loading ? (
        <div className="card" style={{ padding: '60px', textAlign: 'center', color: 'var(--text-secondary)' }}>
          Cargando cuestionario oficial...
        </div>
      ) : currentStruct ? (
        <div className="card">
          <div style={{ marginBottom: '24px', borderBottom: '1px solid var(--border-color)', paddingBottom: '16px' }}>
            <h3 style={{ fontSize: '1.2rem', fontWeight: 700, marginBottom: '8px' }}>{currentStruct.nombre}</h3>
            {currentStruct.instrucciones && (
              <p style={{ color: 'var(--text-secondary)', fontSize: '0.92rem', lineHeight: 1.5 }}>
                {currentStruct.instrucciones}
              </p>
            )}

            {/* Progress bar */}
            <div style={{ marginTop: '16px' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.85rem', marginBottom: '6px', color: 'var(--text-secondary)' }}>
                <span>Progreso en esta sección</span>
                <span>
                  {answeredActiveCount} de {activeQuestions.length} respondidas ({activeProgressPercent}%)
                </span>
              </div>
              <div style={{ height: '8px', width: '100%', backgroundColor: 'rgba(255,255,255,0.08)', borderRadius: '4px', overflow: 'hidden' }}>
                <div
                  style={{
                    height: '100%',
                    width: `${activeProgressPercent}%`,
                    backgroundColor: activeProgressPercent === 100 ? '#10b981' : '#3b82f6',
                    transition: 'width 0.3s ease',
                  }}
                />
              </div>
            </div>
          </div>

          {/* Render Sections or Flat Questions */}
          {currentStruct.secciones ? (
            currentStruct.secciones.map((sec, secIdx) => {
              const hasFilter = !!sec.condicional;
              const filterValue = hasFilter ? answers[sec.condicional!.id_filtro] || '' : '';
              const showQuestions = !hasFilter || filterValue === sec.condicional!.aplica_si;

              return (
                <div key={secIdx} style={{ marginBottom: '32px' }}>
                  <h4
                    style={{
                      fontSize: '1.05rem',
                      fontWeight: 600,
                      color: '#60a5fa',
                      backgroundColor: 'rgba(59, 130, 246, 0.08)',
                      padding: '10px 16px',
                      borderRadius: '6px',
                      marginBottom: '16px',
                    }}
                  >
                    {sec.nombre}
                  </h4>

                  {hasFilter && (
                    <div style={{ marginBottom: '16px', padding: '16px', backgroundColor: 'rgba(236, 72, 153, 0.1)', borderRadius: '8px', border: '1px solid rgba(236, 72, 153, 0.2)' }}>
                      <p style={{ fontWeight: 600, marginBottom: '12px', color: '#f472b6' }}>
                        Pregunta Filtro: {sec.condicional!.pregunta_filtro}
                      </p>
                      <div style={{ display: 'flex', gap: '16px' }}>
                        <label style={{ display: 'flex', alignItems: 'center', gap: '6px', cursor: 'pointer', color: '#e2e8f0' }}>
                          <input 
                            type="radio" 
                            name={`filtro_${sec.condicional!.id_filtro}`} 
                            value="Si" 
                            checked={filterValue === 'Si'} 
                            onChange={() => handleAnswerChange(sec.condicional!.id_filtro, 'Si')} 
                            style={{ cursor: 'pointer' }}
                          /> 
                          Sí
                        </label>
                        <label style={{ display: 'flex', alignItems: 'center', gap: '6px', cursor: 'pointer', color: '#e2e8f0' }}>
                          <input 
                            type="radio" 
                            name={`filtro_${sec.condicional!.id_filtro}`} 
                            value="No" 
                            checked={filterValue === 'No'} 
                            onChange={() => handleAnswerChange(sec.condicional!.id_filtro, 'No')} 
                            style={{ cursor: 'pointer' }}
                          /> 
                          No
                        </label>
                      </div>
                    </div>
                  )}

                  {showQuestions && (
                    <div style={{ display: 'flex', flexDirection: 'column', gap: '16px' }}>
                      {sec.preguntas.map((q) => (
                        <QuestionRow
                          key={q.id}
                          question={q}
                          scale={currentStruct.escala_respuesta}
                          currentValue={questionDbId(q) ? answers[questionDbId(q)!] || '' : ''}
                          onChange={(val) => questionDbId(q) && handleAnswerChange(questionDbId(q)!, val)}
                        />
                      ))}
                    </div>
                  )}
                  {!showQuestions && hasFilter && filterValue !== '' && filterValue !== sec.condicional!.aplica_si && (
                    <div style={{ padding: '16px', backgroundColor: 'rgba(255,255,255,0.05)', borderRadius: '8px', color: 'var(--text-secondary)', textAlign: 'center', fontStyle: 'italic' }}>
                      Esta sección no aplica según su respuesta anterior.
                    </div>
                  )}
                </div>
              );
            })
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column', gap: '16px' }}>
              {currentStruct.preguntas?.map((q) => (
                <QuestionRow
                  key={q.id}
                  question={q}
                  scale={currentStruct.escala_respuesta}
                  currentValue={questionDbId(q) ? answers[questionDbId(q)!] || '' : ''}
                  onChange={(val) => questionDbId(q) && handleAnswerChange(questionDbId(q)!, val)}
                />
              ))}
            </div>
          )}

          {/* Navigation Controls bottom */}
          <div style={{ display: 'flex', justifyContent: 'space-between', marginTop: '32px', paddingTop: '20px', borderTop: '1px solid var(--border-color)' }}>
            <button
              className="btn btn-secondary"
              onClick={() => {
                if (activeTab === 'intralaboral') setActiveTab('datos_generales');
                else if (activeTab === 'extralaboral') setActiveTab('intralaboral');
                else if (activeTab === 'estres') setActiveTab('extralaboral');
              }}
              disabled={activeTab === 'datos_generales'}
            >
              <ChevronLeft size={18} />
              Sección Anterior
            </button>

            <button
              className="btn btn-primary"
              onClick={irASiguiente}
              disabled={saving}
            >
              Guardar y Siguiente
              <ChevronRight size={18} />
            </button>
          </div>
        </div>
      ) : null}
    </div>
  );
};

// Component for a Single Question Row
interface QuestionRowProps {
  question: Question;
  scale?: { valor: number; etiqueta: string }[];
  currentValue: string;
  onChange: (val: string) => void;
}

// Compara textos sin mayúsculas, tildes ni espacios sobrantes
const plegar = (t: string) => t.normalize('NFD').replace(/[̀-ͯ]/g, '').trim().toLowerCase();
const SINONIMOS: Record<string, string> = { 'a veces': 'algunas veces', 'algunas veces': 'a veces' };

/** Respuestas guardadas como texto ("Siempre") se muestran marcadas en la opción con ese nombre. */
const valorDeOpcion = (raw: string, opciones: { valor: string; etiqueta: string }[]): string => {
  if (!raw || opciones.length === 0 || opciones.some((o) => o.valor === raw)) return raw;
  const r = plegar(raw);
  const op = opciones.find((o) => plegar(o.etiqueta) === r || plegar(o.etiqueta) === SINONIMOS[r]);
  return op ? op.valor : raw;
};

const QuestionRow: React.FC<QuestionRowProps> = ({ question, scale, currentValue: rawValue, onChange }) => {
  const hasQuestionOptions = Array.isArray(question.opciones) && question.opciones.length > 0;
  const optionsToRender = hasQuestionOptions
    ? question.opciones!.map((opt: any) =>
        typeof opt === 'string'
          ? { valor: opt, etiqueta: opt }
          : {
              valor: String(opt.valor ?? opt.value ?? opt.etiqueta ?? opt.label ?? ''),
              etiqueta: opt.etiqueta ?? opt.label ?? String(opt.valor ?? opt.value ?? ''),
            }
      )
    : scale && scale.length > 0
    ? scale.map((s) => ({ valor: String(s.valor), etiqueta: s.etiqueta }))
    : [];

  const currentValue = valorDeOpcion(rawValue, optionsToRender);
  const isAnswered = currentValue !== undefined && currentValue !== '';
  const esAnioNacimiento = question.tipo === 'numero' && /nacimiento/i.test(question.texto);

  return (
    <div
      style={{
        padding: '16px 20px',
        borderRadius: '8px',
        backgroundColor: isAnswered ? 'rgba(30, 41, 59, 0.4)' : 'rgba(15, 23, 42, 0.3)',
        borderLeft: isAnswered ? '4px solid #10b981' : '4px solid #475569',
        border: '1px solid rgba(255,255,255,0.05)',
      }}
    >
      <div style={{ fontSize: '0.95rem', fontWeight: 500, marginBottom: '8px', color: '#f1f5f9', lineHeight: 1.4 }}>
        <span style={{ fontWeight: 700, color: '#94a3b8', marginRight: '8px' }}>{question.id}.</span>
        {question.texto}
      </div>
      {question.ayuda && (
        <div style={{ fontSize: '0.85rem', color: '#94a3b8', marginBottom: '12px', fontStyle: 'italic' }}>
          💡 {question.ayuda}
        </div>
      )}
      {esAnioNacimiento && (
        <div style={{ fontSize: '0.85rem', color: '#94a3b8', marginBottom: '12px', fontStyle: 'italic' }}>
          💡 Escriba el AÑO de nacimiento (ej. 1985), no la edad.
        </div>
      )}

      {optionsToRender.length > 0 ? (
        <div style={{ display: 'flex', gap: '12px', flexWrap: 'wrap' }}>
          {optionsToRender.map((opt, idx) => (
            <label
              key={idx}
              style={{
                display: 'inline-flex',
                alignItems: 'center',
                gap: '6px',
                padding: '8px 14px',
                borderRadius: '6px',
                cursor: 'pointer',
                backgroundColor: currentValue === String(opt.valor) ? 'rgba(59, 130, 246, 0.25)' : 'rgba(255, 255, 255, 0.05)',
                border: currentValue === String(opt.valor) ? '1px solid #3b82f6' : '1px solid rgba(255, 255, 255, 0.1)',
                color: currentValue === String(opt.valor) ? '#60a5fa' : '#cbd5e1',
                fontSize: '0.88rem',
                fontWeight: currentValue === String(opt.valor) ? 600 : 400,
                transition: 'all 0.15s ease',
              }}
            >
              <input
                type="radio"
                name={`q_${question.id}`}
                value={String(opt.valor)}
                checked={currentValue === String(opt.valor)}
                onChange={() => onChange(String(opt.valor))}
                style={{ cursor: 'pointer' }}
              />
              {opt.etiqueta}
            </label>
          ))}
        </div>
      ) : (
        <div>
          <input
            type={question.tipo === 'numero' ? 'number' : 'text'}
            className="form-control"
            min={question.tipo === 'numero' ? (esAnioNacimiento ? 1930 : 0) : undefined}
            max={esAnioNacimiento ? new Date().getFullYear() - 14 : undefined}
            step={question.tipo === 'numero' ? 1 : undefined}
            value={currentValue}
            onChange={(e) => onChange(e.target.value)}
            placeholder="Ingrese la respuesta..."
            style={{ maxWidth: '400px' }}
          />
        </div>
      )}
    </div>
  );
};
