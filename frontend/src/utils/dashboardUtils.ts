import { RiskLevelData } from '../types/dashboard';

/** Forma que se abre primero: la A, salvo que solo haya datos de la B. */
export const formaConDatos = (registrosA: number, registrosB: number): 'A' | 'B' =>
  registrosA === 0 && registrosB > 0 ? 'B' : 'A';

export const riskDataToPercentages = (data: RiskLevelData): {
  muyAlto: number;
  alto: number;
  medio: number;
  bajo: number;
  sinRiesgo: number;
} => {
  // Método del mayor residuo: los porcentajes enteros siempre suman 100 cuando hay datos
  // (antes 1/3 + 1/3 + 1/3 se mostraba como 33 + 33 + 33 = 99).
  const keys = ['muyAlto', 'alto', 'medio', 'bajo', 'sinRiesgo'] as const;
  const total = keys.reduce((s, k) => s + (data[k] || 0), 0);
  const out = { muyAlto: 0, alto: 0, medio: 0, bajo: 0, sinRiesgo: 0 };
  if (total <= 0) return out;
  const exactos = keys.map((k) => ((data[k] || 0) / total) * 100);
  keys.forEach((k, i) => { out[k] = Math.floor(exactos[i]); });
  let resto = 100 - keys.reduce((s, k) => s + out[k], 0);
  const orden = keys.map((k, i) => ({ k, r: exactos[i] - Math.floor(exactos[i]) })).sort((a, b) => b.r - a.r);
  for (const { k } of orden) {
    if (resto <= 0) break;
    out[k] += 1;
    resto -= 1;
  }
  return out;
};
export const addRiskData = (a: RiskLevelData, b: RiskLevelData): RiskLevelData => {
  return {
    name: a.name,
    muyAlto: (a.muyAlto || 0) + (b.muyAlto || 0),
    alto: (a.alto || 0) + (b.alto || 0),
    medio: (a.medio || 0) + (b.medio || 0),
    bajo: (a.bajo || 0) + (b.bajo || 0),
    sinRiesgo: (a.sinRiesgo || 0) + (b.sinRiesgo || 0),
    total: (a.total || 0) + (b.total || 0),
  };
};
