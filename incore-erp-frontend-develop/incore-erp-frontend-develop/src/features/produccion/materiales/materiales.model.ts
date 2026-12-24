import { normalizar, num } from "../programacion/programacion.model";
import type { MateriaPrima, OrdenPreparada, Permisos, PoliticaCosto, Preparada } from "./materiales.types";

export const CAPACIDAD_KG = 250;

export const VISTAS = [
  { id: "materias", label: "Materias primas" },
  { id: "mezclas", label: "Mezclas" },
  { id: "ordenes", label: "Órdenes de preparada" },
  { id: "ejecucion", label: "Ejecución de preparadas" },
  { id: "distribucion", label: "Distribución" },
  { id: "kardex", label: "Kardex de mezclas" },
  { id: "tintas", label: "Tintas y solventes" },
] as const;
export type Vista = (typeof VISTAS)[number]["id"];

export const ESTADO_ORDEN: Record<OrdenPreparada["estado"], { label: string; tono: string }> = {
  programada: { label: "Programada", tono: "pendiente" },
  parcial: { label: "Parcial", tono: "en_curso" },
  ejecutada: { label: "Ejecutada", tono: "finalizado" },
  anulada: { label: "Anulada", tono: "neutral" },
};

export const POLITICAS: Array<{ id: PoliticaCosto; label: string }> = [
  { id: "promedio", label: "Promedio" },
  { id: "maximo", label: "El más alto" },
  { id: "minimo", label: "El más bajo" },
  { id: "ultimo", label: "Última preparada" },
];

const redondear = (n: number) => Math.round(n * 1000) / 1000;

/** Número con coma o punto decimal y hasta `decimales`; null si no es válido o es negativo. */
export function leerNumero(texto: string, decimales = 3): number | null {
  const t = texto.trim().replace(",", ".");
  if (!new RegExp(`^\\d+(\\.\\d{1,${decimales}})?$`).test(t)) return null;
  return Number(t);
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

/** «2 × 250 kg + 100 kg» */
export function describirCargas(cargas: number[], fmtKg: (n: number) => string): string {
  const llenas = cargas.filter(c => c === CAPACIDAD_KG).length;
  const resto = cargas.find(c => c !== CAPACIDAD_KG);
  return [llenas && `${llenas} × ${CAPACIDAD_KG} kg`, resto && `${llenas ? "" : "1 × "}${fmtKg(resto)} kg`].filter(Boolean).join(" + ");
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
  if (libre < num(m.inventario_minimo)) return { label: "Bajo el mínimo", tono: "pendiente", reponer: true };
  return { label: "En stock", tono: "finalizado", reponer: false };
}

/** Materias primas contadas que no alcanzan para `pedido` (kg por materia) además de lo ya comprometido. */
export function faltantes(materias: MateriaPrima[], pedido: Map<number, number>): Array<{ materia: MateriaPrima; kg: number }> {
  return materias.flatMap(materia => {
    const libre = disponible(materia);
    const kg = redondear((pedido.get(materia.id) ?? 0) - Math.max(libre ?? 0, 0));
    return pedido.has(materia.id) && libre !== null && kg > 0 ? [{ materia, kg }] : [];
  });
}

export const listaParaPesar = (orden: OrdenPreparada, p: Preparada) =>
  p.estado === "pendiente" && orden.materiales.every(m => p.alistados.includes(m.id));

export const coincide = (busqueda: string, ...textos: Array<string | null | undefined>) =>
  normalizar(textos.filter(Boolean).join(" ")).includes(normalizar(busqueda.trim()));

export function rolMateriales(p: Permisos | undefined): string {
  if (!p) return "Consulta";
  return [p.puede_gestionar && "Jefatura de Producción", p.puede_recibir && "Extrusión", p.puede_recibir_devolucion && "Almacenes", p.puede_cambiar_costos && "Costos"].filter(Boolean).join(" · ") || "Consulta";
}

export function fechaHora(iso: string): string {
  return new Date(iso).toLocaleString("es-BO", { timeZone: "America/La_Paz", dateStyle: "short", timeStyle: "short" });
}

/** AAAA-MM-DD → DD/MM/AAAA */
export const fechaCorta = (iso: string) => iso.slice(0, 10).split("-").reverse().join("/");
