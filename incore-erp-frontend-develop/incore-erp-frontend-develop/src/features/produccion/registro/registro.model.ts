import type { IdEjecucion, Operacion } from "../ejecucion/ejecucion.types";
import { coincide } from "../materiales/materiales.model";
import { fmt, num } from "../programacion/programacion.model";
import type { FaseKg } from "../programacion/programacion.types";
import type { AreaRegistro, Hoja, Pieza, TipoDesperdicio } from "./registro.types";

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
/** El color malo va a reciclaje, que por ahora solo se cuenta. */
export const TIPOS_DESPERDICIO: Array<{ tipo: TipoDesperdicio; nombre: string }> = [
  { tipo: "color_malo", nombre: "Color malo" },
  { tipo: "recorte", nombre: "Recorte" },
  { tipo: "merma_normal", nombre: "Otro" },
];
/** El que viene marcado en cada área; se puede cambiar. */
export const TIPO_DE_AREA: Record<AreaRegistro, TipoDesperdicio> = {
  extrusion: "color_malo", flexografia: "merma_normal", refilado: "recorte", confeccion: "recorte",
};
export const OTRO = "Otro motivo";
/** Motivos que se ofrecen para tocar; siempre se puede escribir otro. */
export const MOTIVOS_PARADA = ["Cambio de material", "Falla de la máquina", "Corte de luz", "Limpieza"];
export const MOTIVOS_TERMINAR = ["Se acabó el material", "Se redujo el pedido", "Falla de la máquina"];
export const MOTIVOS_ANULAR = ["Peso mal anotado", "Se anotó dos veces"];

export const mayuscula = (texto: string) => texto.charAt(0).toUpperCase() + texto.slice(1);

/** En qué está un trabajo y si el operador ya puede hacer algo con él. */
export function estadoDe({ etapa }: Trabajo): { label: string; tono: string; toca: boolean } {
  if (etapa.detenida) return { label: "Máquina parada", tono: "pendiente", toca: true };
  if (etapa.paso === "producir") return { label: "Trabajando", tono: "en_curso", toca: true };
  if (etapa.paso === "recibir") return { label: "Por recibir", tono: "pendiente", toca: false };
  if (etapa.paso === "esperar") return { label: "Sin material", tono: "neutral", toca: false };
  if (etapa.mezcla?.impide_iniciar) return { label: "Falta la mezcla", tono: "pendiente", toca: false };
  return { label: "Por iniciar", tono: "finalizado", toca: true };
}

export interface MaquinaConTrabajos {
  codigo: string;
  /** El primero es el que manda: lo que está en marcha o lo que ya se puede iniciar. */
  trabajos: Trabajo[];
}

/** Una entrada por máquina, por código. `esperan`: a las que todavía les falta material, mezcla o recibir. */
export function porMaquina(trabajos: Trabajo[], busqueda = ""): { listas: MaquinaConTrabajos[]; esperan: MaquinaConTrabajos[] } {
  const grupos = new Map<string, Trabajo[]>();
  for (const t of trabajos) {
    const { equipo } = t.etapa;
    if (!coincide(busqueda, equipo.codigo, equipo.nombre, t.id.orden_produccion.numero, t.id.pedido?.numero, t.id.pedido?.cliente, t.id.producto?.nombre, t.id.producto?.medida)) continue;
    grupos.set(equipo.codigo, [...(grupos.get(equipo.codigo) ?? []), t]);
  }
  const maquinas = [...grupos]
    .map(([codigo, suyos]) => ({ codigo, trabajos: suyos.sort((a, b) => Number(estadoDe(b).toca) - Number(estadoDe(a).toca)) }))
    .sort((a, b) => a.codigo.localeCompare(b.codigo, "es", { numeric: true }));
  const lista = (m: MaquinaConTrabajos) => estadoDe(m.trabajos[0]).toca;
  return { listas: maquinas.filter(lista), esperan: maquinas.filter(m => !lista(m)) };
}

/** Flexografía conserva el número con el que la bobina salió de Extrusión. */
export const nombrePieza = (area: AreaRegistro, p: Pieza) =>
  area === "confeccion" ? `Paquete ${p.numero}` : `Bobina ${area === "flexografia" ? p.bobina_entrada || p.numero : p.numero}`;

/** «desperdicio 2,50 kg de color malo (Arranque)»; el tipo «otro» no agrega nada. */
export function textoDesperdicio(r: Pick<Pieza, "scrap_kg" | "scrap_tipo" | "scrap_motivo">): string {
  const tipo = r.scrap_tipo !== "merma_normal" && TIPOS_DESPERDICIO.find(t => t.tipo === r.scrap_tipo)?.nombre.toLowerCase();
  return `${DESPERDICIO} ${fmt(r.scrap_kg, 2)} kg${tipo ? ` de ${tipo}` : ""}${r.scrap_motivo ? ` (${r.scrap_motivo})` : ""}`;
}

/**
 * Kilos anotados por encima del material que tiene el área, contando el desperdicio y los `sumar` que se
 * están por guardar. null si no se pasa, o si no se puede saber: Extrusión lo controla con la mezcla.
 */
export function kilosDeMas({ operacion: { wip } }: Pick<Hoja, "operacion">, sumar = 0): { material: number; anotado: number; demas: number } | null {
  if (wip.por_procesar === null || wip.recibido === null) return null;
  const centesimas = (n: number) => Math.round(n * 100) / 100;
  const demas = centesimas(sumar - num(wip.por_procesar));
  const material = num(wip.material ?? wip.recibido);
  return demas > 0 ? { material, anotado: centesimas(material + demas), demas } : null;
}

/** Cuánto puede variar el peso de las bolsas antes de avisar (sin confirmar en planta). */
const MARGEN_BOLSAS = 0.2;

/**
 * Bolsas que corresponden a ese peso, según los kg y las bolsas del ID. null si lo escrito se le parece,
 * o si no se puede saber: el ID se vende por kilo o no tiene peso.
 */
export function bolsasEsperadas(hoja: Pick<Hoja, "exige_unidades" | "kg_objetivo" | "objetivo">, neto: number, bolsas: number): number | null {
  const kgPorBolsa = num(hoja.kg_objetivo) / num(hoja.objetivo);
  if (!hoja.exige_unidades || !(kgPorBolsa > 0) || !Number.isFinite(kgPorBolsa) || neto <= 0 || bolsas <= 0) return null;
  const esperadas = neto / kgPorBolsa;
  // Un paquete chico siempre puede variar en una bolsa.
  return Math.abs(bolsas - esperadas) > Math.max(1, esperadas * MARGEN_BOLSAS) ? Math.max(1, Math.round(esperadas)) : null;
}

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

/** «1.500» puede ser 1,5 kg de la balanza o mil quinientos: dice cómo se guarda. */
export function dudaPeso(texto: string): string | null {
  const t = texto.trim();
  if (!/^[1-9]\d{0,2}\.\d{3}$/.test(t)) return null;
  return `Se guarda como ${fmt(leerPeso(t), 2)} kg. Si son ${fmt(Number(t.replace(".", "")), 0)}, escríbelo sin punto.`;
}

/** El reloj de la planta puede ir algo adelantado. Igual que el backend. */
const TOLERANCIA_MIN = 5;

/** Horas que todavía no llegan y se guardarían con la fecha de ayer; null si no hay ninguna. */
export function horaDeAyer(inicio: string, fin: string, ahora = hora(new Date().toISOString())): string | null {
  const minutos = (h: string) => Number(h.slice(0, 2)) * 60 + Number(h.slice(3, 5));
  if (fin && minutos(fin) > minutos(ahora) + TOLERANCIA_MIN) return `Todavía no son las ${fin}: se guardará como de ayer.`;
  if (inicio && !fin && minutos(inicio) > minutos(ahora)) return `Todavía no son las ${inicio}: el inicio se guardará como de ayer.`;
  return null;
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
