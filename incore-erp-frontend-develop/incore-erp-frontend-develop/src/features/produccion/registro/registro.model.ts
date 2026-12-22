import type { IdEjecucion, Operacion } from "../ejecucion/ejecucion.types";
import type { FaseKg } from "../programacion/programacion.types";
import type { AreaRegistro } from "./registro.types";

export const AREAS: Array<{ clave: AreaRegistro; nombre: string }> = [
  { clave: "extrusion", nombre: "Extrusión" },
  { clave: "flexografia", nombre: "Flexografía" },
  { clave: "refilado", nombre: "Refilado" },
  { clave: "confeccion", nombre: "Confección" },
];

export interface Trabajo {
  id: IdEjecucion;
  etapa: Operacion;
  fase: FaseKg | undefined;
}

const ORDEN = { producir: 0, iniciar: 1, recibir: 2, esperar: 3 } as const;

/** Etapas del área que el operador tiene por hacer: primero lo que está en marcha, después por máquina. */
export function trabajosDe(ids: IdEjecucion[], area: AreaRegistro): Trabajo[] {
  return ids
    .filter(id => !["crear_ruta", "aprobar", "completada"].includes(id.paso))
    .flatMap(id => id.operaciones.map((etapa, i) => ({ id, etapa, fase: id.fases?.[i] })))
    .filter(t => t.etapa.clave === area && t.etapa.paso !== null && t.etapa.paso in ORDEN)
    .sort((a, b) =>
      ORDEN[a.etapa.paso as keyof typeof ORDEN] - ORDEN[b.etapa.paso as keyof typeof ORDEN]
      || a.etapa.equipo.codigo.localeCompare(b.etapa.equipo.codigo)
      || a.id.orden_produccion.id - b.id.orden_produccion.id);
}

export function estadoDe({ etapa }: Trabajo): { label: string; tono: string } {
  if (etapa.detenida) return { label: "Detenida", tono: "pendiente" };
  if (etapa.paso === "producir") return { label: "En proceso", tono: "en_curso" };
  if (etapa.paso === "iniciar") return { label: "Por iniciar", tono: "pendiente" };
  return { label: etapa.paso === "recibir" ? "Por recibir" : "Sin material", tono: "neutral" };
}

/**
 * Peso de balanza. A diferencia de `leerCantidad`, el punto siempre es decimal: «1.700» son 1,7 kg.
 * Vacío vale 0; null si no es un número.
 */
export function leerPeso(texto: string): number | null {
  const t = texto.trim().replace(",", ".");
  if (!t) return 0;
  return /^\d+(\.\d+)?$/.test(t) ? Math.round(Number(t) * 1000) / 1000 : null;
}

/** «1,7» para volver a escribir en un campo un decimal que llega como «1.700». */
export function editable(valor: string | number | null | undefined): string {
  return valor === null || valor === undefined || valor === "" || Number(valor) === 0 ? "" : String(Number(valor)).replace(".", ",");
}

export function hora(iso: string | null): string {
  return iso ? new Date(iso).toLocaleTimeString("es-BO", { timeZone: "America/La_Paz", hour: "2-digit", minute: "2-digit", hourCycle: "h23" }) : "";
}

export function fecha(iso: string): string {
  return new Date(iso).toLocaleDateString("es-BO", { timeZone: "America/La_Paz", day: "2-digit", month: "2-digit" });
}
