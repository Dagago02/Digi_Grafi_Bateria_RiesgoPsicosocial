import * as XLSX from 'xlsx';
import { ChartData, DashboardDemographics as DashboardStats } from '../../types/dashboard';

export interface EmployeeData {
  fechaAplicacion: string;
  anoAplicacion: number;
  id: number;
  nombreCompleto: string;
  sexo: string;
  anoNacimiento: number;
  estadoCivil: string;
  escolaridad: string;
  ocupacion: string;
  ciudadResidencia: string;
  departamentoResidencia: string;
  estrato: number | string;
  tipoVivienda: string;
  personasACargo: number;
  ciudadTrabajo: string;
  departamentoTrabajo: string;
  antiguedadEmpresa: string;
  nombreCargo: string;
  tipoCargo: string;
  antiguedadCargo: string;
  departamentoEmpresa: string;
  tipoContrato: string;
  horasDiarias: number;
  tipoSalario: string;
}

const CURRENT_YEAR = new Date().getFullYear();

// Mismos rangos que el dashboard de la app (backend/app/calculations/dashboard_stats.py)
const SIN_DATO = 'No especificado';

const parseAntiguedad = (value: string | number): string => {
  const str = String(value ?? '').trim().toLowerCase();
  if (!str) return SIN_DATO; // antes un dato vacío se contaba como "Menos de un año"
  if (str.includes('menos')) return 'Menos de un año';
  const years = Number(str.replace(',', '.'));
  if (isNaN(years)) return String(value);
  if (years < 1) return 'Menos de un año';
  if (years <= 5) return '1 a 5 años';
  if (years <= 10) return '6 a 10 años';
  if (years <= 20) return '11 a 20 años';
  return '21 o más';
};

const calculateAgeRange = (birthYear: number): string => {
  if (!birthYear) return SIN_DATO; // antes un año vacío daba "31 o Más"
  const age = CURRENT_YEAR - birthYear;
  if (age <= 25) return '18-25 años'; // antes los de 25 años caían en "26 A 30"
  if (age <= 35) return '26-35 años';
  if (age <= 45) return '36-45 años';
  if (age <= 55) return '46-55 años';
  return 'Más de 55 años';
};

const countByField = (data: EmployeeData[], field: keyof EmployeeData): ChartData[] => {
  const counts: Record<string, number> = {};
  data.forEach(item => {
    const value = String(item[field] || 'No especificado');
    counts[value] = (counts[value] || 0) + 1;
  });
  
  const total = data.length;
  return Object.entries(counts)
    .map(([name, value]) => ({
      name,
      value,
      percentage: Math.round((value / total) * 1000) / 10
    }))
    .sort((a, b) => b.value - a.value);
};

const contarCategorias = (valores: string[], orden?: string[]): ChartData[] => {
  const counts: Record<string, number> = {};
  valores.forEach(v => { counts[v] = (counts[v] || 0) + 1; });
  const total = valores.length || 1;
  const nombres = Object.keys(counts).sort((a, b) => {
    if (!orden) return counts[b] - counts[a];
    const ia = orden.indexOf(a), ib = orden.indexOf(b);
    return (ia < 0 ? 999 : ia) - (ib < 0 ? 999 : ib);
  });
  return nombres.map(name => ({ name, value: counts[name], percentage: Math.round((counts[name] / total) * 1000) / 10 }));
};

const ORDEN_ANTIGUEDAD = ['Menos de un año', '1 a 5 años', '6 a 10 años', '11 a 20 años', '21 o más', SIN_DATO];
const ORDEN_EDAD = ['18-25 años', '26-35 años', '36-45 años', '46-55 años', 'Más de 55 años', SIN_DATO];

const countAntiguedad = (data: EmployeeData[], field: 'antiguedadEmpresa' | 'antiguedadCargo'): ChartData[] =>
  contarCategorias(data.map(item => parseAntiguedad(item[field])), ORDEN_ANTIGUEDAD);

const countRangosEdad = (data: EmployeeData[]): ChartData[] =>
  contarCategorias(data.map(item => calculateAgeRange(item.anoNacimiento)), ORDEN_EDAD);

const countEstrato = (data: EmployeeData[]): ChartData[] =>
  contarCategorias(data.map(item => String(item.estrato ?? '').trim() || SIN_DATO),
    ['1', '2', '3', '4', '5', '6', 'Finca', 'No sé', SIN_DATO]);

// Antes solo contaba de 0 a 9 personas: 10 o más desaparecían y los porcentajes no sumaban 100 %
const countPersonasACargo = (data: EmployeeData[]): ChartData[] =>
  contarCategorias(data.map(item => String(item.personasACargo)),
    Array.from({ length: 31 }, (_, i) => String(i)));

export const parseExcelFile = async (file: File): Promise<EmployeeData[]> => {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = (e) => {
      try {
        const data = new Uint8Array(e.target?.result as ArrayBuffer);
        const workbook = XLSX.read(data, { type: 'array' });
        const sheetName = workbook.SheetNames[0];
        const worksheet = workbook.Sheets[sheetName];
        const jsonData = XLSX.utils.sheet_to_json(worksheet, { header: 1 }) as any[][];

        if (jsonData.length < 2) {
          reject(new Error('El archivo no contiene datos suficientes'));
          return;
        }

        const employees: EmployeeData[] = [];
        
        for (let i = 1; i < jsonData.length; i++) {
          const row = jsonData[i];
          if (!row || row.length < 24) continue;
          
          employees.push({
            fechaAplicacion: String(row[0] || ''),
            anoAplicacion: Number(row[1]) || 0,
            id: Number(row[2]) || 0,
            nombreCompleto: String(row[3] || ''),
            sexo: String(row[4] || ''),
            anoNacimiento: Number(row[5]) || 0,
            estadoCivil: String(row[6] || ''),
            escolaridad: String(row[7] || ''),
            ocupacion: String(row[8] || ''),
            ciudadResidencia: String(row[9] || ''),
            departamentoResidencia: String(row[10] || ''),
            estrato: row[11],
            tipoVivienda: String(row[12] || ''),
            personasACargo: Number(row[13]) || 0,
            ciudadTrabajo: String(row[14] || ''),
            departamentoTrabajo: String(row[15] || ''),
            antiguedadEmpresa: String(row[16] || ''),
            nombreCargo: String(row[17] || ''),
            tipoCargo: String(row[18] || ''),
            antiguedadCargo: String(row[19] || ''),
            departamentoEmpresa: String(row[20] || ''),
            tipoContrato: String(row[21] || ''),
            horasDiarias: Number(row[22]) || 0,
            tipoSalario: String(row[23] || ''),
          });
        }

        resolve(employees);
      } catch (error) {
        reject(error);
      }
    };
    reader.onerror = () => reject(new Error('Error al leer el archivo'));
    reader.readAsArrayBuffer(file);
  });
};

export const calculateStats = (data: EmployeeData[]): DashboardStats => {
  return {
    totalEmployees: data.length,
    sexo: countByField(data, 'sexo'),
    estadoCivil: countByField(data, 'estadoCivil'),
    escolaridad: countByField(data, 'escolaridad'),
    estrato: countEstrato(data),
    tipoVivienda: countByField(data, 'tipoVivienda'),
    personasACargo: countPersonasACargo(data),
    antiguedadEmpresa: countAntiguedad(data, 'antiguedadEmpresa'),
    tipoCargo: countByField(data, 'tipoCargo'),
    antiguedadCargo: countAntiguedad(data, 'antiguedadCargo'),
    tipoContrato: countByField(data, 'tipoContrato'),
    tipoSalario: countByField(data, 'tipoSalario'),
    rangosEdad: countRangosEdad(data),
  };
};
