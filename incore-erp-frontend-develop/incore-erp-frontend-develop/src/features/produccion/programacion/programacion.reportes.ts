/** Cálculos puros para los reportes de Programación (avance, cola, documentos). */
import { addDays, fmt, fmtPct, num } from "./programacion.model";
import type { CandidatoCola, EstadoHabilitacion, EvaluacionCronograma, FilaEvaluacion, IdBasico, TrabajoCola } from "./programacion.types";

export const etiquetaVersion = (version: number) => `V${version}`;

export const etiquetaJornada = (fecha: string) => `${fecha} 07:00 → ${addDays(fecha, 1)} 07:00`;

const ESTADOS_ID: Record<string, string> = {
  planificada: "Planificada",
  revision_jefe: "En revisión",
  aprobada_jefe: "Aprobada",
  en_proceso: "En proceso",
  completada: "Completada",
  cancelada: "Cancelada",
};

export function estadoIdLabel(estado: string | null | undefined) {
  if (!estado) return "Sin estado";
  return ESTADOS_ID[estado] ?? estado.replace(/_/g, " ").replace(/^\w/, c => c.toUpperCase());
}

/** Pendiente de PT y cumplimiento PT del ID. */
export function avanceDeId(l: IdBasico) {
  const objetivo = l.kg_objetivo === null ? null : num(l.kg_objetivo);
  const pt = num(l.kg_pt ?? 0);
  return {
    objetivo,
    pt,
    pendiente: objetivo === null ? null : Math.max(objetivo - pt, 0),
    cumplimientoPt: objetivo ? Math.min(100, (pt / objetivo) * 100) : null,
  };
}

/** «En proceso · Extrusión»: estado del ID y primera etapa que no está completa. */
export function etapaActual(l: IdBasico) {
  const fases = l.fases ?? [];
  const pendiente = fases.find(f => f.estado !== "completada" && (f.avance === null || f.avance < 100));
  const etapa = fases.length === 0
    ? (l.ruta ?? []).join(" → ") || "Sin ruta"
    : pendiente ? pendiente.etapa : "Ruta completa";
  const ruta = l.ruta_origen === "comercial" ? " · ruta prevista (sin ruta de producción creada)" : "";
  return `${estadoIdLabel(l.orden_produccion.estado)} · ${etapa}${ruta}`;
}

/** Texto de plazo de entrega respecto de la jornada actual. */
export function plazoEntrega(fecha: string | null | undefined, hoy: string) {
  const dia = fecha?.slice(0, 10);
  if (!dia) return { texto: "Sin fecha de entrega", tono: "none" as const };
  const dias = Math.round((new Date(`${dia}T00:00:00`).getTime() - new Date(`${hoy}T00:00:00`).getTime()) / 86400000);
  if (dias < 0) return { texto: `Vencido hace ${-dias} d`, tono: "late" as const };
  if (dias === 0) return { texto: "Vence hoy", tono: "red" as const };
  if (dias === 1) return { texto: "Vence mañana", tono: "red" as const };
  if (dias <= 3) return { texto: `Vence en ${dias} d`, tono: "yellow" as const };
  return { texto: `Vence en ${dias} d`, tono: "green" as const };
}

/** Color del estado de una habilitación. */
export const tonoHabilitacion: Record<EstadoHabilitacion, string> = {
  habilitado: "pub",
  futuro: "draft",
  parcial: "draft",
  completado: "pub",
  terminado: "closed",
  retirado: "closed",
  sustituido: "closed",
  liberado_cierre: "closed",
};

/** Trabajos con saldo abierto de una máquina, en el orden de la cola. */
export function trabajosAbiertos(trabajos: TrabajoCola[], equipoId: number) {
  return trabajos.filter(t => t.equipo?.id === equipoId && t.posicion !== null);
}

/** Trabajos anulados al reprogramar cuyo ID no se volvió a habilitar en la jornada. */
export function sustituidosSinReponer(trabajos: TrabajoCola[]) {
  const repuestos = new Set(trabajos.filter(t => t.estado !== "sustituido").map(t => t.orden_produccion.id));
  return trabajos.filter(t => t.estado === "sustituido" && !repuestos.has(t.orden_produccion.id)).length;
}

/** Ids de la máquina con el trabajo movido un lugar; null si ya está en el extremo. */
export function moverTrabajo(abiertos: TrabajoCola[], id: number, paso: -1 | 1): number[] | null {
  const ids = abiertos.map(t => t.id);
  const desde = ids.indexOf(id);
  const hasta = desde + paso;
  if (desde < 0 || hasta < 0 || hasta >= ids.length) return null;
  [ids[desde], ids[hasta]] = [ids[hasta], ids[desde]];
  return ids;
}

/** Valida los kg escritos en la cola antes de enviarlos. Devuelve el error o las líneas. */
export function lineasHabilitar(candidatos: CandidatoCola[], borrador: Record<number, string>) {
  const lineas: Array<{ orden_produccion: number; kg: string }> = [];
  for (const c of candidatos) {
    const texto = (borrador[c.orden_produccion.id] ?? "").trim().replace(",", ".");
    if (!texto) continue;
    const kg = Number(texto);
    if (!Number.isFinite(kg) || kg < 0) return { error: `Kg inválidos en ${c.orden_produccion.numero}.`, lineas: [] };
    if (kg === 0) continue;
    if (kg > num(c.kg_habilitable) + 0.005) {
      return { error: `${c.orden_produccion.numero}: máximo habilitable ${c.kg_habilitable} kg.`, lineas: [] };
    }
    lineas.push({ orden_produccion: c.orden_produccion.id, kg: kg.toFixed(2) });
  }
  if (!lineas.length) return { error: "Escribe los kg a habilitar en al menos un ID.", lineas: [] };
  return { error: null, lineas };
}

export function totalBorrador(borrador: Record<number, string>) {
  return Object.values(borrador).reduce((s, v) => {
    const n = Number(String(v).replace(",", "."));
    return s + (Number.isFinite(n) && n > 0 ? n : 0);
  }, 0);
}

/** Indicadores de la evaluación semanal. El avance de cada ID va en su fila. */
export function resumenEvaluacion({ resumen: r }: EvaluacionCronograma) {
  const rechazado = num(r.kg_no_conformes);
  return [
    { titulo: "Cumplimiento del programa", valor: fmtPct(r.cumplimiento), detalle: `${fmt(r.kg_conformes)} conformes de ${fmt(r.kg_plan_final)} kg` },
    { titulo: "Producido", valor: `${fmt(r.kg_procesados)} kg`, detalle: rechazado > 0 ? `${fmt(rechazado)} kg rechazados` : "sin rechazos" },
    {
      titulo: "Avance de pendientes del área", valor: fmtPct(r.avance_area),
      detalle: r.avance_area === null
        ? "sin material registrado"
        : `${fmt(r.area_kg_hechos)} de ${fmt(r.area_kg_inicial)} iniciales + ${fmt(r.area_kg_ingresos)} ingresados`,
    },
    {
      titulo: "Pendiente", valor: `${fmt(r.kg_saldo)} kg`,
      detalle: num(r.kg_falta_material) > 0 ? `${fmt(r.kg_falta_material)} kg por falta de material` : "",
    },
    { titulo: "Plan inicial", valor: `${fmt(r.kg_plan_inicial)} kg`, detalle: "" },
  ];
}

/** «Faltaron 400 kg de Extrusión»: lo que el área no pudo hacer porque no le llegó. */
export function faltaMaterial(f: FilaEvaluacion, cerrada: boolean) {
  if (num(f.kg_falta_material) <= 0) return null;
  const origen = f.origen_material ? ` de ${f.origen_material}` : " de material";
  return `${cerrada ? "Faltaron" : "Falta recibir"} ${fmt(f.kg_falta_material)} kg${origen}`;
}

export function notaEvaluacion(e: EvaluacionCronograma) {
  return `Cumplimiento del programa = conforme ÷ programado (versión vigente; ${e.versiones} ${e.versiones === 1 ? "versión" : "versiones"}). `
    + "Lo rechazado por Calidad se produjo, pero sigue pendiente. "
    + "Avance de pendientes del área = conforme ÷ (material que había al empezar la semana + ingresos), con todos los ID del área. "
    + "Avance del ID = lo que salió del área por WIP o NEPA ÷ lo que entró, desde que empezó.";
}
