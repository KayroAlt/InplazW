/** Lógica de la pantalla NEPA: dónde está cada kg de un pedido, su plazo y cómo está cada nota. */
import { addDays, DIAS_CORTOS, num, parseIso } from "../programacion/programacion.model";
import type { AvanceNepa, Entrega } from "../wip/wip.types";

export type Vista = "entregas" | "avance" | "notas" | "nota";

const VISTAS: Vista[] = ["entregas", "avance", "notas", "nota"];
/** `historial`: enlaces guardados de cuando la segunda pestaña se llamaba así. */
export const leerVista = (valor: string | null): Vista => (valor === "historial" ? "notas" : VISTAS.find(v => v === valor) ?? "entregas");

/** Lo que se busca, tal como va en la dirección de la página. */
export type Busqueda = Partial<Record<"q" | "ver" | "desde" | "hasta" | "pagina", string>>;

export interface Parte {
  clave: "almacenes" | "camino" | "aclarar" | "listo" | "proceso" | "sin";
  nombre: string;
  kg: number;
}

const redondear = (n: number) => Math.round(n * 100) / 100;

/** Dónde están los kg de un ID. Lo aceptado se dice siempre; lo demás, solo si hay. */
export function partesDe(a: AvanceNepa): Parte[] {
  const partes: Parte[] = [
    { clave: "almacenes", nombre: "En Almacenes", kg: num(a.kg_aceptados) },
    { clave: "camino", nombre: "En camino", kg: num(a.kg_en_camino) },
    { clave: "aclarar", nombre: "Por aclarar", kg: num(a.kg_por_aclarar) },
    { clave: "listo", nombre: "Listo", kg: num(a.kg_listos) },
    { clave: "proceso", nombre: "En proceso", kg: num(a.kg_en_proceso) },
  ];
  const hay = partes.reduce((s, p) => s + p.kg, 0);
  partes.push({ clave: "sin", nombre: "Sin producir", kg: a.sin_mas_material ? 0 : Math.max(redondear(num(a.kg_objetivo) - hay), 0) });
  return partes.filter(p => p.clave === "almacenes" || p.kg > 0);
}

/** Kg que Almacenes todavía no aceptó; null si el producto no tiene peso por unidad. */
export function faltaEnAlmacenes(a: AvanceNepa): number | null {
  if (a.completo) return 0;
  return a.kg_objetivo === null ? null : redondear(partesDe(a).reduce((s, p) => (p.clave === "almacenes" ? s : s + p.kg), 0));
}

/** Kg del objetivo que ya no se van a producir, por desperdicio o porque pesó menos. */
export function menosQueLoPedido(a: AvanceNepa): number {
  if (a.kg_objetivo === null || !a.sin_mas_material) return 0;
  return Math.max(redondear(num(a.kg_objetivo) - partesDe(a).reduce((s, p) => s + p.kg, 0)), 0);
}

/** «Para el mar. 29/12», con el color según lo cerca que está. */
export function plazo(fecha: string | null, hoy: string, completo = false): { texto: string; tono: string } {
  if (!fecha) return { texto: "Sin fecha", tono: "neutral" };
  const dia = fecha.slice(0, 10);
  const texto = `${DIAS_CORTOS[(parseIso(dia).getDay() + 6) % 7].toLowerCase()}. ${dia.slice(8)}/${dia.slice(5, 7)}`;
  if (completo) return { texto: `Era para el ${texto}`, tono: "neutral" };
  if (dia < hoy) return { texto: `Atrasado, era el ${texto}`, tono: "rechazado" };
  return { texto: `Para el ${texto}`, tono: dia <= addDays(hoy, 1) ? "rechazado" : "en_curso" };
}

/** Cómo está una nota, con las palabras de Almacenes. */
export function estadoNota(e: Pick<Entrega, "estado" | "diferencia_estado">): { texto: string; tono: string } {
  if (e.estado === "en_transito") return { texto: "Falta recibir", tono: "pendiente" };
  if (e.estado === "devuelta") return { texto: "Rechazada", tono: "rechazado" };
  if (e.diferencia_estado === "pendiente") return { texto: "Diferencia por aclarar", tono: "rechazado" };
  return { texto: e.diferencia_estado ? "Diferencia aclarada" : "Aceptada", tono: "finalizado" };
}

/** «Cliente Andino, pedido PED-116». */
export const clienteYPedido = (e: { cliente: string; pedido?: string }) => [e.cliente, e.pedido && `pedido ${e.pedido}`].filter(Boolean).join(", ");
