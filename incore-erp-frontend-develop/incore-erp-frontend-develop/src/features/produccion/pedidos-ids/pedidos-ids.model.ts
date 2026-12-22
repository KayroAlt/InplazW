/**
 * Lógica de presentación de «Pedidos e IDs» (prototipo INCORE V0.52).
 *
 * Todo lo de aquí es puro: recibe la respuesta del endpoint
 * `/comercial/pedidos/seguimiento-produccion/` y la transforma para la vista.
 * No inventa datos productivos: estados y riesgos salen de `indicadores`.
 */
import type { PedidoIdProduccion, PedidoIdsPedido, PedidoIdsProducto } from "../pedidos-ids.types";

export type EstadoVista = "pendiente" | "en_curso" | "finalizado";
export type Riesgo = "green" | "yellow" | "red" | "late" | "none" | "closed";
export type RiesgoFiltro = "" | "green" | "yellow" | "red" | "late";
export type EstadoFiltro = "todos" | "pendiente" | "en_curso" | "atrasado" | "finalizado";
export type PeriodoEntrega = "todos" | "hoy" | "semana" | "mes" | "proximos7" | "rango";

export const ESTADO_LABEL: Record<EstadoVista, string> = {
  pendiente: "Pendiente",
  en_curso: "En curso",
  finalizado: "Finalizado",
};

export const RIESGO_LABEL: Record<Riesgo, string> = {
  green: "En plazo",
  yellow: "Precaución",
  red: "Riesgo alto",
  late: "Atraso crítico",
  none: "Sin fecha",
  closed: "Finalizado",
};

export const PERIODO_LABEL: Record<PeriodoEntrega, string> = {
  todos: "Todos",
  hoy: "Hoy",
  semana: "Esta semana",
  mes: "Este mes",
  proximos7: "Próximos 7 días",
  rango: "Rango",
};

const ID_ESTADO_LABEL: Record<string, string> = {
  planificada: "Planificada",
  revision_jefe: "En revisión",
  aprobada_jefe: "Aprobada",
  en_proceso: "En curso",
  completada: "Finalizado",
  finalizada: "Finalizado",
  cancelada: "Cancelada",
};

/* ------------------------------------------------------------------ */
/* Números                                                             */
/* ------------------------------------------------------------------ */

export function toNumber(value: string | number | null | undefined): number | null {
  if (value === null || value === undefined || value === "") return null;
  const parsed = typeof value === "number" ? value : Number(value);
  return Number.isFinite(parsed) ? parsed : null;
}

/** Formato boliviano con separador de miles siempre: 1.200,00 */
export function fmt(value: string | number | null | undefined, decimals = 2): string {
  const n = toNumber(value);
  if (n === null) return "—";
  const negative = n < 0;
  const [entero, decimal] = Math.abs(n).toFixed(decimals).split(".");
  const miles = entero.replace(/\B(?=(\d{3})+(?!\d))/g, ".");
  return `${negative ? "-" : ""}${miles}${decimal ? `,${decimal}` : ""}`;
}

export const fmtKg = (value: string | number | null | undefined, decimals = 2) => fmt(value, decimals);
export const fmtUnidades = (value: string | number | null | undefined) => fmt(value, 0);
export const fmtBs = (value: string | number | null | undefined) => `Bs ${fmt(value ?? 0, 2)}`;
export const fmtPct = (value: number) => `${Math.round(clampPct(value))}%`;

export function clampPct(value: number | null | undefined) {
  const n = Number(value ?? 0);
  if (!Number.isFinite(n)) return 0;
  return Math.max(0, Math.min(100, n));
}

/* ------------------------------------------------------------------ */
/* Estado, riesgo y entrega                                            */
/* ------------------------------------------------------------------ */

export function estadoPedido(pedido: PedidoIdsPedido): EstadoVista {
  if (pedido.indicadores.finalizado) return "finalizado";
  if (pedido.indicadores.en_curso) return "en_curso";
  return "pendiente";
}

/** Riesgo de entrega según los indicadores calculados por el backend. */
export function riesgoPedido(pedido: PedidoIdsPedido): Riesgo {
  const i = pedido.indicadores;
  if (i.finalizado) return "closed";
  if (i.atrasado) return "late";
  if (i.riesgo_critico) return "red";
  if (i.riesgo_atraso) return "yellow";
  if (i.sin_fecha) return "none";
  if (i.en_plazo) return "green";
  return "none";
}

export function riesgoDescripcion(pedido: PedidoIdsPedido): string {
  const i = pedido.indicadores;
  if (i.finalizado) return "Finalizado";
  if (i.atrasado) return "Atraso crítico";
  if (i.riesgo_critico) return "Riesgo crítico";
  if (i.riesgo_atraso) return "En riesgo";
  if (i.sin_fecha) return "Sin fecha de entrega";
  if (i.preventivo) return "En plazo · ventana preventiva";
  return "En plazo";
}

export function estadoId(id: PedidoIdProduccion): { label: string; tone: EstadoVista | "neutral" } {
  const label = ID_ESTADO_LABEL[id.estado] ?? id.estado.replaceAll("_", " ");
  // Producción terminó, pero Almacenes todavía no aceptó todo el producto (NEPA).
  const almacenes = id.fases.find(f => f.clave === "almacenes");
  if (id.estado === "completada" && almacenes && almacenes.estado !== "completada") return { label: "Por entregar", tone: "en_curso" };
  if (["completada", "finalizada"].includes(id.estado) || id.avance >= 100) return { label: "Finalizado", tone: "finalizado" };
  if (id.estado === "cancelada") return { label, tone: "neutral" };
  if (id.iniciada || id.estado === "en_proceso") return { label: "En curso", tone: "en_curso" };
  return { label, tone: "pendiente" };
}

export function textoDias(pedido: PedidoIdsPedido): string {
  const dias = pedido.dias_para_entrega;
  if (pedido.indicadores.finalizado) return "";
  if (dias === null || dias === undefined) return "Sin fecha";
  if (dias < 0) return `${Math.abs(dias)} d de atraso`;
  if (dias === 0) return "0 d · vence hoy";
  return `${dias} d restantes`;
}

export function fechaCorta(value: string | null | undefined): string {
  if (!value) return "Sin fecha";
  const iso = value.slice(0, 10);
  return /^\d{4}-\d{2}-\d{2}$/.test(iso) ? iso : value;
}

/* ------------------------------------------------------------------ */
/* Rango de fechas de entrega                                          */
/* ------------------------------------------------------------------ */

function iso(date: Date) {
  const y = date.getFullYear();
  const m = String(date.getMonth() + 1).padStart(2, "0");
  const d = String(date.getDate()).padStart(2, "0");
  return `${y}-${m}-${d}`;
}

function addDays(date: Date, days: number) {
  const copy = new Date(date.getFullYear(), date.getMonth(), date.getDate());
  copy.setDate(copy.getDate() + days);
  return copy;
}

/** Convierte el periodo elegido en los parámetros `desde`/`hasta` del endpoint. */
export function rangoEntrega(
  periodo: PeriodoEntrega,
  hoy: Date,
  rango: { desde?: string; hasta?: string } = {},
): { desde?: string; hasta?: string } {
  switch (periodo) {
    case "hoy":
      return { desde: iso(hoy), hasta: iso(hoy) };
    case "semana": {
      const offset = (hoy.getDay() + 6) % 7; // lunes = 0
      const lunes = addDays(hoy, -offset);
      return { desde: iso(lunes), hasta: iso(addDays(lunes, 6)) };
    }
    case "mes": {
      const inicio = new Date(hoy.getFullYear(), hoy.getMonth(), 1);
      const fin = new Date(hoy.getFullYear(), hoy.getMonth() + 1, 0);
      return { desde: iso(inicio), hasta: iso(fin) };
    }
    case "proximos7":
      return { desde: iso(hoy), hasta: iso(addDays(hoy, 7)) };
    case "rango":
      return { desde: rango.desde || undefined, hasta: rango.hasta || undefined };
    default:
      return {};
  }
}

/* ------------------------------------------------------------------ */
/* Productos e IDs                                                     */
/* ------------------------------------------------------------------ */

const ETIQUETA_SPEC: Record<string, string> = {
  material: "Material",
  capas: "Capas",
  micraje: "Micraje",
  impresion: "Impresión",
  ancho: "Ancho",
  largo: "Largo",
  ancho_doblado: "Ancho doblado",
  ancho_desdoblado: "Ancho desdoblado",
  largo_doblado: "Largo doblado",
  largo_desdoblado: "Largo desdoblado",
  fuelle: "Fuelle",
  tipo_sello: "Sello",
  configuracion_pelicula: "Película",
};

/** «ancho × largo × micras · MATERIAL», como en la columna del prototipo. */
export function medidaProducto(producto: PedidoIdsProducto): string {
  const s = producto.especificaciones ?? {};
  const ancho = s.ancho_desdoblado || s.ancho || s.ancho_doblado;
  const largo = s.largo_desdoblado || s.largo || s.largo_doblado;
  const partes = [ancho, largo].filter(Boolean);
  let medida = partes.length ? partes.join(" × ") : "";
  if (s.micraje) medida = medida ? `${medida} × ${s.micraje} µ` : `${s.micraje} µ`;
  const material = s.material ? s.material.toUpperCase() : "";
  return [medida || "—", material].filter(Boolean).join(" · ");
}

export function especificacionesLegibles(producto: PedidoIdsProducto): string[] {
  return Object.entries(producto.especificaciones ?? {})
    .filter(([key, value]) => value && !["material"].includes(key))
    .map(([key, value]) => `${ETIQUETA_SPEC[key] ?? key}: ${value}`);
}

/**
 * Importe estimado de un ID: el backend entrega el importe por producto, así que
 * se prorratea por la cantidad planificada del ID (mismo criterio que usa el
 * backend para los kg objetivo por ID).
 */
export function importeId(producto: PedidoIdsProducto, id: PedidoIdProduccion): number | null {
  const total = toNumber(producto.importe_bs);
  const objetivoProducto = toNumber(producto.objetivo);
  const objetivoId = toNumber(id.objetivo);
  if (total === null || !objetivoProducto || objetivoId === null) return null;
  return total * Math.min(objetivoId / objetivoProducto, 1);
}

export interface FilaId {
  producto: PedidoIdsProducto;
  id: PedidoIdProduccion | null;
}

/** Una fila por ID; los productos sin ID generado aparecen una vez como «Sin ID». */
export function filasIds(pedido: PedidoIdsPedido): FilaId[] {
  return pedido.productos.flatMap<FilaId>(producto =>
    producto.ids.length ? producto.ids.map(id => ({ producto, id })) : [{ producto, id: null }],
  );
}

export function productosConPendiente(pedido: PedidoIdsPedido) {
  return pedido.productos.filter(producto => (toNumber(producto.cantidad_ids_pendientes) ?? 0) > 0);
}

/* ------------------------------------------------------------------ */
/* Filtros                                                             */
/* ------------------------------------------------------------------ */

function normalizar(value: string) {
  return value.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
}

export function coincideBusqueda(pedido: PedidoIdsPedido, termino: string): boolean {
  const q = normalizar(termino.trim());
  if (!q) return true;
  const campos = [
    pedido.numero,
    pedido.cliente,
    pedido.cliente_alias,
    ...pedido.productos.flatMap(producto => [
      producto.nombre,
      producto.especificaciones?.material ?? "",
      ...producto.ids.map(id => id.numero),
      ...producto.ids.map(id => id.lote_comercial ?? ""),
    ]),
  ];
  return campos.some(campo => campo && normalizar(String(campo)).includes(q));
}

export function coincideEstado(pedido: PedidoIdsPedido, estado: EstadoFiltro): boolean {
  switch (estado) {
    case "pendiente":
      return estadoPedido(pedido) === "pendiente";
    case "en_curso":
      return estadoPedido(pedido) === "en_curso";
    case "atrasado":
      return pedido.indicadores.atrasado;
    case "finalizado":
      return pedido.indicadores.finalizado;
    default:
      return true;
  }
}

export interface FiltrosCartera {
  estado: EstadoFiltro;
  riesgo: RiesgoFiltro;
  busqueda: string;
  mostrarFinalizados: boolean;
}

export function filtrarCartera(pedidos: PedidoIdsPedido[], filtros: FiltrosCartera) {
  return pedidos.filter(pedido => {
    if (!filtros.mostrarFinalizados && filtros.estado !== "finalizado" && pedido.indicadores.finalizado) return false;
    if (!coincideEstado(pedido, filtros.estado)) return false;
    if (filtros.riesgo && riesgoPedido(pedido) !== filtros.riesgo) return false;
    return coincideBusqueda(pedido, filtros.busqueda);
  });
}

/* ------------------------------------------------------------------ */
/* Indicadores (tarjetas)                                              */
/* ------------------------------------------------------------------ */

export interface ResumenGrupo {
  pedidos: number;
  ids: number;
  kg: number;
  /** true si algún pedido no tiene kg objetivo completo. */
  kgParcial: boolean;
  importe: number;
  /** true si algún pedido no tiene importe en Bs. */
  importeParcial: boolean;
}

export function resumir(pedidos: PedidoIdsPedido[]): ResumenGrupo {
  return pedidos.reduce<ResumenGrupo>((acc, pedido) => {
    const kg = toNumber(pedido.kg_objetivo) ?? toNumber(pedido.kg_objetivo_parcial ?? null);
    const importe = toNumber(pedido.importe_bs);
    return {
      pedidos: acc.pedidos + 1,
      ids: acc.ids + (pedido.cantidad_ids ?? 0),
      kg: acc.kg + (kg ?? 0),
      kgParcial: acc.kgParcial || kg === null || pedido.kg_objetivo_completo === false,
      importe: acc.importe + (importe ?? 0),
      importeParcial: acc.importeParcial || importe === null,
    };
  }, { pedidos: 0, ids: 0, kg: 0, kgParcial: false, importe: 0, importeParcial: false });
}

export const TARJETAS_ESTADO: Array<{ filtro: EstadoFiltro; titulo: string; tono: "" | "amber" | "green" | "late" | "gray" }> = [
  { filtro: "todos", titulo: "Pedidos", tono: "" },
  { filtro: "pendiente", titulo: "Pendientes", tono: "amber" },
  { filtro: "en_curso", titulo: "En curso", tono: "green" },
  { filtro: "atrasado", titulo: "Atrasados", tono: "late" },
  { filtro: "finalizado", titulo: "Finalizados", tono: "gray" },
];

export const TARJETAS_RIESGO: Array<{ riesgo: Exclude<RiesgoFiltro, "">; titulo: string; ayuda: string }> = [
  { riesgo: "green", titulo: "Riesgo bajo", ayuda: "Pedidos pendientes de producción con más de 3 días para la entrega." },
  { riesgo: "yellow", titulo: "En riesgo", ayuda: "Entrega en 3 días o menos con producción pendiente." },
  { riesgo: "red", titulo: "Riesgo crítico", ayuda: "Entrega en 1 día o menos y la producción aún no inició." },
  { riesgo: "late", titulo: "Atraso crítico", ayuda: "Fecha de entrega vencida con producción pendiente." },
];

export function resumenPorEstado(pedidos: PedidoIdsPedido[]) {
  return Object.fromEntries(
    TARJETAS_ESTADO.map(t => [t.filtro, resumir(pedidos.filter(p => coincideEstado(p, t.filtro)))]),
  ) as Record<EstadoFiltro, ResumenGrupo>;
}

export function resumenPorRiesgo(pedidos: PedidoIdsPedido[]) {
  return Object.fromEntries(
    TARJETAS_RIESGO.map(t => [t.riesgo, resumir(pedidos.filter(p => riesgoPedido(p) === t.riesgo))]),
  ) as Record<Exclude<RiesgoFiltro, "">, ResumenGrupo>;
}

/* ------------------------------------------------------------------ */
/* Permisos para generar IDs                                           */
/* ------------------------------------------------------------------ */

export const ESTADOS_PEDIDO_CON_ID = ["confirmado", "habilitado_produccion", "en_produccion"];

export function pedidoAdmiteIds(pedido: PedidoIdsPedido) {
  return ESTADOS_PEDIDO_CON_ID.includes(pedido.estado_pedido);
}
