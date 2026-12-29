/** Lógica de la pantalla NEPA: dónde está cada kg de un pedido, su plazo y cómo está cada nota. */
import { kilos, leerKilos } from "../materiales/materiales.model";
import { addDays, DIAS_CORTOS, num, parseIso } from "../programacion/programacion.model";
import { conKg, unidadBultos } from "../wip/wip.model";
import type { AvanceNepa, Entrega, ListoNepa, NotaNepa } from "../wip/wip.types";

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
export function estadoNota(n: Pick<NotaNepa, "estado"> & { lineas: Array<Pick<Entrega, "diferencia_estado">> }): { texto: string; tono: string } {
  if (n.estado === "en_transito") return { texto: "Falta recibir", tono: "pendiente" };
  if (n.estado === "devuelta") return { texto: "No recibida", tono: "rechazado" };
  // Solo en las de antes, cuando se podía recibir menos.
  if (n.lineas.some(l => l.diferencia_estado === "pendiente")) return { texto: "Diferencia por aclarar", tono: "rechazado" };
  return { texto: "Recibida", tono: "finalizado" };
}

/** Qué pasó con lo que faltó en una nota de antes. Vacío si no faltó nada. */
export function textoDiferencia(e: Entrega): string {
  if (!e.diferencia_estado) return "";
  const cierre = { pendiente: "por aclarar", retornada: `volvieron a ${e.origen}`, baja: "se dieron de baja" }[e.diferencia_estado];
  return `Faltaron ${conKg(e.kg_diferencia)} de ${e.orden_produccion.numero}, ${cierre}. ${[e.motivo, e.diferencia_nota].filter(Boolean).join(". ")}`;
}

/* --------------------------------------------------- Las tres cantidades de un ID */

export const MAXIMO_ID = 10;

/** Lo que se escribe de un ID en la nota. */
export interface Renglon {
  unidades: string;
  kg: string;
  bultos: string;
}

/** «1 bolsa», «5.000 bolsas», «3 bobinas». */
export function textoUnidades(n: number, origen: string): string {
  return `${kilos(n)} ${nombreUnidades(origen, n)}`;
}
export function nombreUnidades(origen: string, n = 2): string {
  const nombre = unidadBultos(origen) === "paquetes" ? "bolsa" : "bobina";
  return n === 1 ? nombre : `${nombre}s`;
}

/** Bolsas y bobinas nunca van juntas, porque una nota es de una sola área. null si alguna no se anotó. */
export const totalUnidades = (n: Pick<NotaNepa, "lineas">) =>
  n.lineas.reduce<number | null>((s, l) => (s === null || l.unidades == null ? null : s + l.unidades), 0);

const entero = (texto: string) => {
  const n = leerKilos(texto);
  return n !== null && n > 0 && Number.isInteger(n) ? n : null;
};
const escribir = (n: number | string | null) => (n === null ? "" : kilos(n));

/** Todo lo que falta entregar de un ID, según lo anotado. */
export const todo = (l: ListoNepa): Renglon => ({ unidades: escribir(l.unidades), kg: escribir(l.kg), bultos: escribir(l.bultos) });

/** Al cambiar las unidades, los kg y los bultos que les tocan. Se pueden corregir a mano. */
export function conUnidades(l: ListoNepa, antes: Renglon, unidades: string): Renglon {
  const n = entero(unidades);
  if (n === null || !l.unidades || n > l.unidades) return { ...antes, unidades };
  if (n === l.unidades) return { ...todo(l), unidades };
  return {
    unidades,
    kg: l.kg === null ? antes.kg : kilos(Math.round((num(l.kg) * n * 100) / l.unidades) / 100),
    bultos: l.bultos === null ? antes.bultos : String(Math.ceil((n * l.bultos) / l.unidades)),
  };
}

const juntar = (unidades: number | null, kg: number | null, origen: string) =>
  [unidades !== null && textoUnidades(unidades, origen), kg !== null && conKg(kg)].filter(Boolean).join(" y ");

/** Compara lo escrito con lo anotado en producción. */
export function revisar(l: ListoNepa, r: Renglon): {
  /** Listo para guardar; null si falta algo o no coincide. */
  linea: { unidades: number; kg: string; bultos: number } | null;
  /** Hay que corregir antes de entregar. */
  corregir?: string;
  /** Entrega parcial: lo que sigue en el área. */
  queda?: string;
} {
  const [unidades, kg, bultos] = [entero(r.unidades), leerKilos(r.kg), entero(r.bultos)];
  if (unidades === null || !kg) return { linea: null };
  const hay = juntar(l.unidades, l.kg === null ? null : num(l.kg), l.origen);
  const faltanUnidades = l.unidades === null ? 0 : l.unidades - unidades;
  const faltanKg = l.kg === null ? 0 : redondear(num(l.kg) - kg);
  if (faltanUnidades < 0 || faltanKg < 0) return { linea: null, corregir: `Sin entregar hay ${hay}. Si hay más, anótalo primero en Producción.` };
  if ((faltanUnidades || faltanKg) && l.terminado) {
    return { linea: null, corregir: `Ya terminó y sin entregar hay ${hay}: ${faltanUnidades === 1 && !faltanKg ? "falta" : "faltan"} ${juntar(faltanUnidades || null, faltanKg || null, l.origen)}. Corrige lo anotado antes de entregar.` };
  }
  return {
    linea: bultos === null ? null : { unidades, kg: kg.toFixed(2), bultos },
    ...((faltanUnidades || faltanKg) && { queda: `Entrega parcial: quedan ${juntar(faltanUnidades || null, faltanKg || null, l.origen)} en el área.` }),
  };
}

/** «Cliente Andino, pedido PED-116». */
export const clienteYPedido = (e: { cliente: string; pedido?: string }) => [e.cliente, e.pedido && `pedido ${e.pedido}`].filter(Boolean).join(", ");
