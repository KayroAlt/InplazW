/** Lógica de la pantalla WIP: textos de un traspaso y fechas de La Paz. */
import { addDays, normalizar } from "../programacion/programacion.model";
import { kilos } from "../materiales/materiales.model";
import type { Entrega, LineaKardex } from "./wip.types";

export type Vista = "pasar" | "area" | "comprobantes" | "comprobante" | "recorrido";

/** Enlaces guardados de cuando la pantalla tenía cuatro pestañas. */
const ANTES: Record<string, Vista> = { entregas: "pasar", movimientos: "comprobantes", kardex: "recorrido" };
const VISTAS: Vista[] = ["pasar", "area", "comprobantes", "comprobante", "recorrido"];
export const leerVista = (valor: string | null): Vista => VISTAS.find(v => v === valor) ?? ANTES[valor ?? ""] ?? "pasar";

export const conKg = (n: string | number | null) => (n === null ? "sin peso" : `${kilos(n)} kg`);

/** Un número entero de rollos o paquetes; null si no lo es. */
export function leerBultos(texto: string): number | null {
  const n = Number(texto.trim());
  return /^\d{1,5}$/.test(texto.trim()) && n > 0 ? n : null;
}

/** Confección entrega paquetes; las demás áreas, rollos. */
export const unidadBultos = (origen: string) => (normalizar(origen).includes("confec") ? "paquetes" : "rollos");
export function textoBultos(e: Pick<Entrega, "bultos" | "origen">): string {
  if (e.bultos === null) return "";
  const unidad = unidadBultos(e.origen);
  return `${e.bultos} ${e.bultos === 1 ? unidad.slice(0, -1) : unidad}`;
}

export const mismaArea = (a: string, b: string) => normalizar(a) === normalizar(b);

/** Cómo está un traspaso, con las palabras del comprobante. */
export function estadoTraspaso(e: Pick<Entrega, "estado" | "kg_diferencia">): { texto: string; tono: string } {
  if (e.estado === "en_transito") return { texto: "Falta recibir", tono: "pendiente" };
  if (e.estado === "devuelta") return { texto: "Devuelto", tono: "rechazado" };
  if (e.estado === "baja") return { texto: "Merma", tono: "neutral" };
  return e.kg_diferencia ? { texto: "Recibido con diferencia", tono: "pendiente" } : { texto: "Recibido", tono: "finalizado" };
}

const partes = (fecha: Date, opciones: Intl.DateTimeFormatOptions) => new Intl.DateTimeFormat("en-CA", { timeZone: "America/La_Paz", ...opciones }).format(fecha);
/** Día de La Paz, AAAA-MM-DD. */
export const diaDe = (fecha: Date) => partes(fecha, { year: "numeric", month: "2-digit", day: "2-digit" });
const horaDe = (fecha: Date) => partes(fecha, { hour: "2-digit", minute: "2-digit", hourCycle: "h23" });
const corta = (dia: string) => dia.split("-").reverse().join("/");

/** «28/12/2026, 16:35», con la hora de 24. */
export const fechaCompleta = (iso: string) => `${corta(diaDe(new Date(iso)))}, ${horaDe(new Date(iso))}`;

/** «hoy 10:05», «ayer 16:20» o la fecha completa. */
export function cuando(iso: string, ahora = new Date()): string {
  const fecha = new Date(iso);
  const dia = diaDe(fecha);
  const hoy = diaDe(ahora);
  if (dia === hoy) return `hoy ${horaDe(fecha)}`;
  return dia === addDays(hoy, -1) ? `ayer ${horaDe(fecha)}` : fechaCompleta(iso);
}

/** Qué pasó en una línea del inventario: «Entregó a Confección», «Produjo». */
export function textoMovimiento(l: Pick<LineaKardex, "tipo" | "otra_area">): string {
  if (l.tipo === "Producción") return "Produjo";
  if (!l.otra_area) return l.tipo;
  if (l.tipo === "Recepción" || l.tipo === "Reingreso") return `Recibió de ${l.otra_area}`;
  if (l.tipo === "Devolución") return `${l.otra_area} lo devolvió`;
  if (l.tipo.startsWith("Entrega")) return `Entregó a ${l.otra_area}`;
  return l.tipo;
}
