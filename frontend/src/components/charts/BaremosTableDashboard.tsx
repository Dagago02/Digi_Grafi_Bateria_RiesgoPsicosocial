import React, { useState, useEffect, useRef } from 'react';
import { Eye, Hash, Download, Printer, Filter } from 'lucide-react';
import { getRiskChartColor } from '../../utils/riskColors';
import { BaremosCell, BaremosRow, DepartmentBaremosData } from '../../types/dashboard';
import * as XLSX from 'xlsx';

interface BaremosTableDashboardProps {
    data: DepartmentBaremosData | null;
}

const LEYENDA_RIESGO = ['Sin riesgo', 'Riesgo bajo', 'Riesgo medio', 'Riesgo alto', 'Riesgo muy alto'];
const LEYENDA_ESTRES = ['Muy bajo', 'Bajo', 'Medio', 'Alto', 'Muy alto'];

const getSemaforos = (data: DepartmentBaremosData) => [
    { titulo: 'Intralaboral', filas: data.rows, leyenda: LEYENDA_RIESGO },
    { titulo: 'Extralaboral', filas: data.extralaboral, leyenda: LEYENDA_RIESGO },
    { titulo: 'Estrés', filas: data.estres, leyenda: LEYENDA_ESTRES },
];

const borde = '1px solid var(--border-color)';
// La columna TOTAL se separa de las secciones con una línea más gruesa
const bordeTotal = '3px solid var(--border-focus)';

// TOTAL queda fijo a la derecha: con muchas secciones se ve sin desplazarse
const ANCHO_TOTAL = 76;
const fijoDerecha = (right: number): React.CSSProperties => ({
    position: 'sticky', right, zIndex: 10, backgroundColor: 'var(--bg-tertiary)',
    width: `${ANCHO_TOTAL}px`, minWidth: `${ANCHO_TOTAL}px`, maxWidth: `${ANCHO_TOTAL}px`,
});

// Al imprimir, la tabla se reduce para que quepa a lo ancho en una hoja horizontal (aprox. 1000 px)
const escalaImpresion = (secciones: number) => Math.min(0.85, 1000 / (330 + 140 * secciones + 2 * ANCHO_TOTAL));

const Circulo = ({ nivel, title }: { nivel: string; title?: string }) => (
    <div
        style={{ width: '16px', height: '16px', borderRadius: '50%', backgroundColor: getRiskChartColor(nivel), border: '1px solid var(--overlay-3)', flexShrink: 0, WebkitPrintColorAdjust: 'exact', printColorAdjust: 'exact' }}
        title={title}
    />
);

const Celda = ({ celda, showNumbers, esTotal = false, primera = false }: {
    celda: BaremosCell; showNumbers: boolean; esTotal?: boolean; primera?: boolean;
}) => (
    <td className={esTotal ? 'sticky' : undefined} style={{
        border: borde, padding: '8px', textAlign: 'center',
        ...(esTotal && fijoDerecha(primera ? ANCHO_TOTAL : 0)),
        ...(esTotal && primera && { borderLeft: bordeTotal }),
    }}>
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', gap: '8px' }}>
            {celda.score === null ? (
                <span style={{ fontSize: '0.75rem', fontWeight: 500, color: 'var(--text-secondary)' }}>N/A</span>
            ) : (
                <>
                    <Circulo nivel={celda.riskLevel} title={`${celda.riskLevel}: ${celda.score.toFixed(1)}`} />
                    {showNumbers && (
                        <span style={{ fontSize: '0.75rem', fontWeight: esTotal ? 700 : 500 }}>{celda.score.toFixed(1)}</span>
                    )}
                </>
            )}
        </div>
    </td>
);

const TablaSemaforo = ({ titulo, filas, leyenda, secciones, showNumbers }: {
    titulo: string; filas: BaremosRow[]; leyenda: string[]; secciones: string[]; showNumbers: boolean;
}) => {
    const estiloForma: React.CSSProperties = { border: borde, padding: '6px', textAlign: 'center', fontSize: '0.75rem', fontWeight: 500, width: '64px', minWidth: '64px' };
    return (
        <section className="semaforo" style={{ marginBottom: '40px', '--escala-impresion': escalaImpresion(secciones.length) } as React.CSSProperties}>
            <h3 style={{ fontSize: '1.05rem', fontWeight: 700, textAlign: 'center', margin: '0 0 12px' }}>{titulo}</h3>
            <div className="semaforo-tabla" style={{ overflowX: 'auto', paddingBottom: '16px' }}>
                {/* Ancho según contenido y centrada: con pocas secciones la tabla no se estira; si no cabe, se desplaza en horizontal */}
                <table style={{ width: 'auto', margin: '0 auto', borderCollapse: 'collapse', fontSize: '0.85rem' }}>
                    <thead>
                        <tr style={{ backgroundColor: 'var(--overlay-2)' }}>
                            <th className="sticky" style={{ position: 'sticky', left: 0, zIndex: 10, backgroundColor: 'var(--bg-primary)', border: borde, padding: '8px', textAlign: 'left', fontWeight: 600, width: '300px', minWidth: '300px', maxWidth: '300px' }}>
                                Factor {titulo.toLowerCase()}
                            </th>
                            {secciones.map(dept => (
                                <th key={dept} colSpan={2} style={{ border: borde, padding: '8px', textAlign: 'center', fontWeight: 600 }}>{dept}</th>
                            ))}
                            <th className="sticky" colSpan={2} style={{ border: borde, borderLeft: bordeTotal, padding: '8px', textAlign: 'center', fontWeight: 700, position: 'sticky', right: 0, zIndex: 10, backgroundColor: 'var(--bg-tertiary)' }} title="Toda la empresa: promedio de todas las secciones">
                                TOTAL
                            </th>
                        </tr>
                        <tr style={{ backgroundColor: 'var(--overlay-1)' }}>
                            <th className="sticky" style={{ position: 'sticky', left: 0, zIndex: 10, backgroundColor: 'var(--bg-primary)', border: borde, padding: '4px' }}></th>
                            {secciones.map(dept => (
                                <React.Fragment key={dept}>
                                    <th style={estiloForma}>Forma A</th>
                                    <th style={estiloForma}>Forma B</th>
                                </React.Fragment>
                            ))}
                            <th className="sticky" style={{ ...estiloForma, ...fijoDerecha(ANCHO_TOTAL), borderLeft: bordeTotal }}>Forma A</th>
                            <th className="sticky" style={{ ...estiloForma, ...fijoDerecha(0) }}>Forma B</th>
                        </tr>
                    </thead>
                    <tbody>
                        {filas.map(row => {
                            const esPuntajeTotal = row.dimension.startsWith('PUNTAJE TOTAL');
                            return (
                                <tr key={row.dimension} style={{ backgroundColor: row.isDomain ? 'rgba(245, 158, 11, 0.1)' : 'transparent' }}>
                                    <td className="sticky" style={{
                                        position: 'sticky', left: 0, zIndex: 10,
                                        backgroundColor: row.isDomain ? 'var(--bg-secondary)' : 'var(--bg-primary)',
                                        border: borde,
                                        padding: '8px',
                                        width: '300px', minWidth: '300px', maxWidth: '300px',
                                        fontWeight: row.isDomain || esPuntajeTotal ? 700 : 400,
                                        textTransform: row.isDomain ? 'uppercase' : 'none',
                                        paddingLeft: row.isDomain || esPuntajeTotal ? '8px' : '24px'
                                    }}>
                                        {row.dimension}
                                    </td>
                                    {secciones.map(dept => (
                                        <React.Fragment key={dept}>
                                            <Celda celda={row.values[dept].formaA} showNumbers={showNumbers} />
                                            <Celda celda={row.values[dept].formaB} showNumbers={showNumbers} />
                                        </React.Fragment>
                                    ))}
                                    <Celda celda={row.total.formaA} showNumbers={showNumbers} esTotal primera />
                                    <Celda celda={row.total.formaB} showNumbers={showNumbers} esTotal />
                                </tr>
                            );
                        })}
                    </tbody>
                </table>
            </div>
            <div style={{ marginTop: '8px', display: 'flex', flexWrap: 'wrap', gap: '16px', justifyContent: 'center', fontSize: '0.75rem' }}>
                {leyenda.map(nivel => (
                    <div key={nivel} style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                        <Circulo nivel={nivel} />
                        <span>{nivel}</span>
                    </div>
                ))}
            </div>
        </section>
    );
};

export const BaremosTableDashboard = ({ data }: BaremosTableDashboardProps) => {
    const [showNumbers, setShowNumbers] = useState(false);
    const [selectedDepartments, setSelectedDepartments] = useState<string[]>([]);
    const [isFilterOpen, setIsFilterOpen] = useState(false);
    const dropdownRef = useRef<HTMLDivElement>(null);

    // Al cargar otra evaluación o archivo se muestran de nuevo todas sus secciones
    useEffect(() => {
        setSelectedDepartments(data?.departments ?? []);
    }, [data]);

    useEffect(() => {
        const handleClickOutside = (event: MouseEvent) => {
            if (dropdownRef.current && !dropdownRef.current.contains(event.target as Node)) {
                setIsFilterOpen(false);
            }
        };
        document.addEventListener('mousedown', handleClickOutside);
        return () => document.removeEventListener('mousedown', handleClickOutside);
    }, []);

    const toggleDepartment = (dept: string) => {
        setSelectedDepartments(prev =>
            prev.includes(dept)
                ? prev.filter(d => d !== dept)
                : [...prev, dept]
        );
    };

    const toggleAllDepartments = (checked: boolean) => {
        if (checked && data) {
            setSelectedDepartments(data.departments);
        } else {
            setSelectedDepartments([]);
        }
    };

    const displayedDepartments = (data?.departments ?? []).filter(d => selectedDepartments.includes(d));

    const exportToExcel = () => {
        if (!data) return;

        // Una hoja por semáforo, siempre con todas las secciones (el filtro solo afecta a la pantalla)
        const texto = (c: BaremosCell) => c.score !== null ? `${c.score.toFixed(1)} (${c.riskLevel})` : 'N/A';
        const columnas = [...data.departments, 'TOTAL'];
        const workbook = XLSX.utils.book_new();
        getSemaforos(data).forEach(({ titulo, filas }) => {
            const worksheet = XLSX.utils.aoa_to_sheet([
                [`Factor ${titulo.toLowerCase()}`, ...columnas.flatMap(c => [c, ''])],
                ['', ...columnas.flatMap(() => ['Forma A', 'Forma B'])],
                ...filas.map(row => [
                    row.dimension,
                    ...[...data.departments.map(d => row.values[d]), row.total].flatMap(v => [texto(v.formaA), texto(v.formaB)]),
                ]),
            ]);
            worksheet['!merges'] = columnas.map((_, i) => ({ s: { r: 0, c: 1 + i * 2 }, e: { r: 0, c: 2 + i * 2 } }));
            XLSX.utils.book_append_sheet(workbook, worksheet, titulo);
        });

        XLSX.writeFile(workbook, `Baremos_por_Departamento_${new Date().toISOString().slice(0, 10)}.xlsx`);
    };

    const handlePrint = () => {
        window.print();
    };

    if (!data || data.departments.length === 0) {
        return (
            <div className="card text-center py-12" style={{ color: 'var(--text-secondary)' }}>
                No hay datos disponibles para calcular Baremos por Departamento
            </div>
        );
    }

    return (
        <div className="space-y-6 animate-fade-in pb-12">
            <div className="card">
                <div className="card-header print:pb-2" style={{ borderBottom: '1px solid var(--border-color)', marginBottom: '16px', padding: '24px' }}>
                    <div style={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'space-between', gap: '16px' }}>
                        <div>
                            <h2 style={{ fontSize: '1.25rem', fontWeight: 700, margin: 0 }}>Baremos por Departamento</h2>
                            <p style={{ fontSize: '0.85rem', color: 'var(--text-secondary)', margin: '4px 0 0 0' }}>
                                Promedios de puntajes transformados clasificados por nivel de riesgo. TOTAL: toda la empresa (promedio de las secciones).
                            </p>
                        </div>
                        <div style={{ display: 'flex', flexWrap: 'wrap', gap: '8px' }} className="print:hidden">
                            <div className="relative" ref={dropdownRef}>
                                <button
                                    className="btn btn-outline"
                                    onClick={() => setIsFilterOpen(!isFilterOpen)}
                                    style={{ display: 'flex', alignItems: 'center', gap: '8px' }}
                                >
                                    <Filter size={16} />
                                    Filtrar
                                </button>
                                {isFilterOpen && (
                                    <div style={{
                                        position: 'absolute', top: '100%', right: 0, marginTop: '8px',
                                        backgroundColor: 'var(--bg-secondary)', border: '1px solid var(--border-color)',
                                        borderRadius: '8px', zIndex: 50, width: '250px', padding: '8px',
                                        boxShadow: '0 4px 6px rgba(0,0,0,0.3)', maxHeight: '300px', overflowY: 'auto'
                                    }}>
                                        <div style={{ fontWeight: 600, padding: '4px 8px', fontSize: '0.9rem' }}>Departamentos</div>
                                        <div style={{ height: '1px', backgroundColor: 'var(--border-color)', margin: '4px 0' }} />
                                        <label style={{ display: 'flex', alignItems: 'center', gap: '8px', padding: '4px 8px', cursor: 'pointer' }}>
                                            <input 
                                                type="checkbox" 
                                                checked={data.departments.length === selectedDepartments.length}
                                                onChange={(e) => toggleAllDepartments(e.target.checked)} 
                                            />
                                            <span style={{ fontSize: '0.9rem' }}>Seleccionar Todos</span>
                                        </label>
                                        <div style={{ height: '1px', backgroundColor: 'var(--border-color)', margin: '4px 0' }} />
                                        {data.departments.map((dept) => (
                                            <label key={dept} style={{ display: 'flex', alignItems: 'center', gap: '8px', padding: '4px 8px', cursor: 'pointer' }}>
                                                <input 
                                                    type="checkbox" 
                                                    checked={selectedDepartments.includes(dept)}
                                                    onChange={() => toggleDepartment(dept)} 
                                                />
                                                <span style={{ fontSize: '0.9rem', wordBreak: 'break-word' }}>{dept}</span>
                                            </label>
                                        ))}
                                    </div>
                                )}
                            </div>

                            <button className="btn btn-outline" onClick={exportToExcel} style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                                <Download size={16} /> Exportar Excel
                            </button>
                            <button className="btn btn-outline" onClick={handlePrint} style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                                <Printer size={16} /> Imprimir
                            </button>
                            <button className="btn btn-outline" onClick={() => setShowNumbers(!showNumbers)} style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                                {showNumbers ? <><Eye size={16} /> Mostrar Solo Colores</> : <><Hash size={16} /> Mostrar Números</>}
                            </button>
                        </div>
                    </div>
                    {/* Estilos específicos para impresión */}
                    <style dangerouslySetInnerHTML={{
                        __html: `
                        @media print {
                            body * { visibility: hidden; }
                            .print-container, .print-container * { visibility: visible; }
                            .print-container { position: absolute; left: 0; top: 0; width: 100%; }
                            @page { size: landscape; margin: 1cm; }
                            .semaforo + .semaforo { break-before: page; }
                            .semaforo-tabla { overflow: visible !important; }
                            .semaforo-tabla table { zoom: var(--escala-impresion); width: auto !important; }
                            table { font-size: 8pt !important; border-collapse: collapse !important; }
                            th, td { padding: 4px !important; border: 1px solid #475569 !important; }
                            .sticky { position: static !important; }
                            .rounded-full { print-color-adjust: exact; -webkit-print-color-adjust: exact; }
                            .card { border: none !important; box-shadow: none !important; }
                        }
                    `}} />
                </div>
                <div className="card-body print-container" style={{ padding: '0 24px 24px 24px' }}>
                    {displayedDepartments.length < data.departments.length && (
                        <p style={{ fontSize: '0.85rem', textAlign: 'center', color: 'var(--text-secondary)', margin: '0 0 20px' }}>
                            Mostrando {displayedDepartments.length} de {data.departments.length} secciones.
                            El <b>TOTAL</b> sigue siendo el de toda la empresa.
                        </p>
                    )}
                    {getSemaforos(data).map(semaforo => (
                        <TablaSemaforo key={semaforo.titulo} {...semaforo} secciones={displayedDepartments} showNumbers={showNumbers} />
                    ))}
                </div>
            </div>
        </div>
    );
};
