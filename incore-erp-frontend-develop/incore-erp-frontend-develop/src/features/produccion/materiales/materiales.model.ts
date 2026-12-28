import { fmt, normalizar, num } from "../programacion/programacion.model";
import type { MateriaPrima, OrdenPreparada, PoliticaCosto } from "./materiales.types";

export const CAPACIDAD_KG = 250;

export const VISTAS = ["hoy", "materias", "recetas", "tintas"] as const;
export type Vista = (typeof VISTAS)[number];

/** Direcciones de antes, cuando eran siete pestañas: hay enlaces y favoritos que las usan. */
const VISTAS_ANTERIORES: Record<string, Vista> = { mezclas: "recetas", ordenes: "hoy", ejecucion: "hoy", distribucion: "hoy", kardex: "hoy" };

export const leerVista = (texto: string | null): Vista => VISTAS.find(v => v === texto) ?? VISTAS_ANTERIORES[texto ?? ""] ?? "hoy";

export const ESTADO_ORDEN: Record<OrdenPreparada["estado"], { label: string; tono: string }> = {
  programada: { label: "Por empezar", tono: "pendiente" },
  parcial: { label: "Preparando", tono: "en_curso" },
  ejecutada: { label: "Terminada", tono: "finalizado" },
  anulada: { label: "Anulada", tono: "neutral" },
};

export const POLITICAS: Array<{ id: PoliticaCosto; label: string }> = [
  { id: "promedio", label: "Promedio" },
  { id: "maximo", label: "El más alto" },
  { id: "minimo", label: "El más bajo" },
  { id: "ultimo", label: "La última carga" },
];

export const redondear = (n: number) => Math.round(n * 1000) / 1000;

/** Número con coma o punto decimal y hasta `decimales`; null si no es válido o es negativo. */
export function leerNumero(texto: string, decimales = 3): number | null {
  const t = texto.trim().replace(",", ".");
  if (!new RegExp(`^\\d+(\\.\\d{1,${decimales}})?$`).test(t)) return null;
  return Number(t);
}

/** Kg como se leen en pantalla: «1.250», «98,41». Sin ceros de más. */
export const kilos = (n: string | number) => fmt(n, 3).replace(/,?0+$/, "");

/**
 * Kg escritos a mano; null si no es un número. Los miles van con punto, como se muestran: «1.250» son mil doscientos cincuenta.
 * «0.125» o «12.5» son decimales.
 */
export function leerKilos(texto: string): number | null {
  const t = texto.trim();
  return leerNumero(/^[1-9]\d{0,2}(\.\d{3})+(,\d+)?$/.test(t) ? t.replace(/\./g, "") : t);
}

/** 600 → [250, 250, 100]. Igual que el backend. */
export function dividirEnCargas(kg: number): number[] {
  const cargas: number[] = [];
  for (let resto = redondear(kg); resto > 0; resto = redondear(resto - CAPACIDAD_KG)) cargas.push(Math.min(resto, CAPACIDAD_KG));
  return cargas;
}

/** Kg por material; el último absorbe el redondeo. Igual que el backend. */
export function repartir(kg: number, porcentajes: number[]): number[] {
  const partes = porcentajes.map(p => redondear((kg * p) / 100));
  if (partes.length) {
    const suma = partes.slice(0, -1).reduce((s, p) => s + p, 0);
    partes[partes.length - 1] = redondear(kg - suma);
  }
  return partes;
}

/** «2 cargas de 250 kg y una de 100 kg» */
export function describirCargas(cargas: number[]): string {
  const llenas = cargas.filter(c => c === CAPACIDAD_KG).length;
  const resto = cargas.find(c => c !== CAPACIDAD_KG);
  return [llenas && `${llenas} ${llenas === 1 ? "carga" : "cargas"} de ${CAPACIDAD_KG} kg`, resto && `una de ${kilos(resto)} kg`].filter(Boolean).join(" y ");
}

export function sumaPorcentajes(porcentajes: string[]): number {
  return redondear(porcentajes.reduce((s, p) => s + (leerNumero(p) ?? 0), 0));
}

/** Sufijo provisional mientras se edita la fórmula. */
export function sufijo(filas: Array<{ materia: MateriaPrima | undefined; porcentaje: string }>): string {
  const total = (tipo: "R" | "MB") =>
    redondear(filas.filter(f => f.materia?.tipo === tipo).reduce((s, f) => s + (leerNumero(f.porcentaje) ?? 0), 0));
  return `R${total("R")}MB${total("MB")}`;
}

/** Costo por kg de la mezcla; null si falta el costo de algún material. */
export function costoMezcla(partes: Array<{ porcentaje: string; costo_kg: string | null }>): number | null {
  if (!partes.length || partes.some(p => p.costo_kg === null)) return null;
  return partes.reduce((s, p) => s + (num(p.porcentaje) * num(p.costo_kg)) / 100, 0);
}

/** Lo que queda libre después de las preparadas pendientes; null si nunca se contó. */
export const disponible = (m: MateriaPrima): number | null =>
  m.saldo_kg === null ? null : redondear(num(m.saldo_kg) - num(m.comprometido_kg));

export function estadoStock(m: MateriaPrima): { label: string; tono: string; reponer: boolean } {
  if (!m.activo) return { label: "Inactiva", tono: "neutral", reponer: false };
  const libre = disponible(m);
  if (libre === null) return { label: "Sin contar", tono: "neutral", reponer: false };
  if (libre < 0) return { label: "No alcanza", tono: "rechazado", reponer: true };
  if (libre < num(m.inventario_minimo)) return { label: "Queda poco", tono: "pendiente", reponer: true };
  return { label: "Hay suficiente", tono: "finalizado", reponer: false };
}

export const coincide = (busqueda: string, ...textos: Array<string | null | undefined>) =>
  normalizar(textos.filter(Boolean).join(" ")).includes(normalizar(busqueda.trim()));

export function fechaHora(iso: string): string {
  return new Date(iso).toLocaleString("es-BO", { timeZone: "America/La_Paz", dateStyle: "short", timeStyle: "short" });
}

/** AAAA-MM-DD → DD/MM/AAAA */
export const fechaCorta = (iso: string) => iso.slice(0, 10).split("-").reverse().join("/");
