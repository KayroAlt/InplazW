import type { IdEjecucion, Operacion } from "../ejecucion/ejecucion.types";
import type { FaseKg } from "../programacion/programacion.types";
import type { AreaRegistro, Pieza } from "./registro.types";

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

/** Cómo se llama en planta el material perdido (sin confirmar: podría ser «scrap»). Se cambia solo aquí. */
export const DESPERDICIO = "desperdicio";
export const OTRO = "Otro motivo";
/** Motivos que se ofrecen para tocar; siempre se puede escribir otro. */
export const MOTIVOS_PARADA = ["Cambio de material", "Falla de la máquina", "Corte de luz", "Limpieza"];
export const MOTIVOS_TERMINAR = ["Se acabó el material", "Se redujo el pedido", "Falla de la máquina"];
export const MOTIVOS_ANULAR = ["Peso mal anotado", "Se anotó dos veces"];

export const mayuscula = (texto: string) => texto.charAt(0).toUpperCase() + texto.slice(1);

const ANOTAR: Record<AreaRegistro, string> = {
  extrusion: "Anotar bobina", flexografia: "Anotar bobina", refilado: "Anotar corte", confeccion: "Anotar paquete",
};

/** Qué dice la tarjeta de un trabajo y qué le toca hacer al operador. */
export function estadoDe({ etapa }: Trabajo, area: AreaRegistro): { label: string; tono: string; accion: string; toca: boolean } {
  if (etapa.detenida) return { label: "Máquina parada", tono: "pendiente", accion: "Volver a arrancar", toca: true };
  if (etapa.paso === "producir") return { label: "Trabajando", tono: "en_curso", accion: ANOTAR[area], toca: true };
  if (etapa.paso === "recibir") return { label: "Por recibir", tono: "pendiente", accion: "Ver qué falta", toca: false };
  if (etapa.paso === "esperar") return { label: "Sin material", tono: "neutral", accion: "Ver qué falta", toca: false };
  if (etapa.mezcla?.impide_iniciar) return { label: "Falta la mezcla", tono: "pendiente", accion: "Ver qué falta", toca: false };
  return { label: "Por iniciar", tono: "finalizado", accion: "Iniciar", toca: true };
}

/** Flexografía conserva el número con el que la bobina salió de Extrusión. */
export const nombrePieza = (area: AreaRegistro, p: Pieza) =>
  area === "confeccion" ? `Paquete ${p.numero}` : `Bobina ${area === "flexografia" ? p.bobina_entrada || p.numero : p.numero}`;

/** Número que tendrá la próxima pieza: el de una anulada no se reutiliza. */
export function siguienteNumero(piezas: Array<{ numero: number }>): number {
  return Math.max(0, ...piezas.map(p => p.numero)) + 1;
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
