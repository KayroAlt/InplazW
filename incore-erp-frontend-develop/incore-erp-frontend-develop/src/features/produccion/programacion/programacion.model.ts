/**
 * Lógica pura de la pantalla Programación (prototipo INCORE V0.52).
 * Fechas como texto ISO (AAAA-MM-DD) para evitar desfases de zona horaria.
 */
import type {
  CronogramaListado,
  EstadoVisual,
  IdPendiente,
  LineaInput,
  LineaTablero,
  Maquina,
  Tablero,
} from "./programacion.types";

export const MESES = [
  "enero", "febrero", "marzo", "abril", "mayo", "junio",
  "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre",
];
export const DIAS_CORTOS = ["LUN", "MAR", "MIÉ", "JUE", "VIE", "SÁB", "DOM"];

/* ------------------------------------------------------------------ */
/* Áreas                                                               */
/* ------------------------------------------------------------------ */

export const normalizar = (s: string) => s.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();

/** Orden del proceso productivo; las áreas nuevas van al final, por nombre. */
const ORDEN_PROCESO = ["extrus", "flexo", "refil", "confec"];

export function ordenarAreas<T extends { nombre: string }>(areas: T[]): T[] {
  const rango = (nombre: string) => {
    const i = ORDEN_PROCESO.findIndex(k => normalizar(nombre).includes(k));
    return i === -1 ? ORDEN_PROCESO.length : i;
  };
  return [...areas].sort((a, b) => rango(a.nombre) - rango(b.nombre) || a.nombre.localeCompare(b.nombre));
}

/* ------------------------------------------------------------------ */
/* Fechas                                                              */
/* ------------------------------------------------------------------ */

export function parseIso(iso: string): Date {
  const [y, m, d] = iso.slice(0, 10).split("-").map(Number);
  return new Date(y, m - 1, d);
}

export function toIso(date: Date): string {
  return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, "0")}-${String(date.getDate()).padStart(2, "0")}`;
}

/** Fecha AAAA-MM-DD que existe en el calendario. */
export function esFechaIso(valor: string | null): valor is string {
  return valor !== null && /^\d{4}-\d{2}-\d{2}$/.test(valor) && toIso(parseIso(valor)) === valor;
}

export function addDays(iso: string, days: number): string {
  const d = parseIso(iso);
  d.setDate(d.getDate() + days);
  return toIso(d);
}

export function lunesDe(iso: string): string {
  const d = parseIso(iso);
  const offset = (d.getDay() + 6) % 7;
  d.setDate(d.getDate() - offset);
  return toIso(d);
}

/** Número de semana ISO 8601. */
export function semanaIso(iso: string): { semana: number; anio: number } {
  const d = parseIso(iso);
  const jueves = new Date(d.getFullYear(), d.getMonth(), d.getDate() + 3 - ((d.getDay() + 6) % 7));
  const primerJueves = new Date(jueves.getFullYear(), 0, 4);
  const semana = 1 + Math.round(((jueves.getTime() - primerJueves.getTime()) / 86400000 - 3 + ((primerJueves.getDay() + 6) % 7)) / 7);
  return { semana, anio: jueves.getFullYear() };
}

export interface SemanaCalendario {
  lunes: string;
  domingo: string;
  dias: Array<{ iso: string; dia: number; delMes: boolean }>;
  semana: number;
}

/** Semanas (lunes a domingo) que tocan el mes indicado. */
export function semanasDelMes(anio: number, mes: number): SemanaCalendario[] {
  const primero = toIso(new Date(anio, mes, 1));
  const ultimo = toIso(new Date(anio, mes + 1, 0));
  const semanas: SemanaCalendario[] = [];
  for (let lunes = lunesDe(primero); lunes <= ultimo; lunes = addDays(lunes, 7)) {
    const dias = Array.from({ length: 7 }, (_, i) => {
      const iso = addDays(lunes, i);
      const d = parseIso(iso);
      return { iso, dia: d.getDate(), delMes: d.getMonth() === mes };
    });
    semanas.push({ lunes, domingo: addDays(lunes, 6), dias, semana: semanaIso(lunes).semana });
  }
  return semanas;
}

const MESES_CORTOS = MESES.map(m => m.slice(0, 3));

/** «vie 1 ene». */
export function fechaCorta(iso: string) {
  const d = parseIso(iso);
  return `${DIAS_CORTOS[(d.getDay() + 6) % 7].toLowerCase()} ${d.getDate()} ${MESES_CORTOS[d.getMonth()]}`;
}

/** «2026-12-28» → «28/12/2026». */
export const fechaDoc = (iso: string) => iso.slice(0, 10).split("-").reverse().join("/");

export function tituloMes(anio: number, mes: number) {
  const nombre = MESES[mes];
  return `${nombre.charAt(0).toUpperCase()}${nombre.slice(1)} de ${anio}`;
}

/* ------------------------------------------------------------------ */
/* Números                                                             */
/* ------------------------------------------------------------------ */

export function num(value: string | number | null | undefined): number {
  const n = typeof value === "number" ? value : Number(value ?? 0);
  return Number.isFinite(n) ? n : 0;
}

/** Formato boliviano con miles siempre agrupados: 16.900,0 */
export function fmt(value: string | number | null | undefined, decimals = 1): string {
  if (value === null || value === undefined || value === "") return "—";
  const n = num(value);
  const [entero, dec] = Math.abs(n).toFixed(decimals).split(".");
  return `${n < 0 ? "-" : ""}${entero.replace(/\B(?=(\d{3})+(?!\d))/g, ".")}${dec ? `,${dec}` : ""}`;
}

/** Kg sin ceros de más: «900», «1.234,5». */
export const kgTexto = (kg: string | number) => fmt(kg, 2).replace(/,00$|(,\d)0$/, "$1");

/** «1.234,5», «25,5» o «25.5» → número; null si no lo es. El punto con tres cifras detrás separa miles, como se muestran. */
export function leerKg(texto: string): number | null {
  const limpio = texto.trim().replace(/\.(?=\d{3}(\D|$))/g, "").replace(",", ".");
  return /^\d+(\.\d+)?$/.test(limpio) ? Number(limpio) : null;
}

export const fmtBs = (value: string | number | null | undefined) => `Bs ${fmt(value ?? 0, 2)}`;
/** Porcentaje sin decimales. Solo dice 100 cuando de verdad se llegó. */
export const pctEntero = (valor: number) => (valor >= 100 ? 100 : Math.max(0, Math.min(99, Math.round(valor))));

export const fmtPct = (value: number | null | undefined) => (value === null || value === undefined ? "—" : `${fmt(value, 1)}%`);

/* ------------------------------------------------------------------ */
/* Estados                                                             */
/* ------------------------------------------------------------------ */

export const ESTADO_LABEL: Record<EstadoVisual, string> = {
  borrador: "Borrador",
  vigente: "Vigente",
  publicado_futuro: "Publicado · futuro",
  pendiente_cierre: "Pendiente de cierre",
  cerrado: "Cerrado",
  cancelado: "Cancelado",
};

/** Clase de color de la celda del calendario (leyenda del prototipo). */
export function tonoEstado(estado: EstadoVisual): "pub" | "draft" | "close" | "closed" | "none" {
  switch (estado) {
    case "vigente":
    case "publicado_futuro":
      return "pub";
    case "borrador":
      return "draft";
    case "pendiente_cierre":
      return "close";
    case "cerrado":
      return "closed";
    default:
      return "none";
  }
}

export function cronogramaDeSemana(lista: CronogramaListado[], areaId: number, lunes: string) {
  return lista.find(c => c.area?.id === areaId && c.fecha_inicio === lunes && c.estado !== "cancelado") ?? null;
}

export function etiquetaCronograma(c: { numero: number | null; version: number }) {
  return `N° ${c.numero ?? "—"} · V${c.version}`;
}

/* ------------------------------------------------------------------ */
/* Borrador en edición                                                 */
/* ------------------------------------------------------------------ */

export interface LineaBorrador {
  key: string;
  orden_produccion: number;
  numero: string;
  equipo: number;
  cantidad: string;
  fecha: string | null;
  /** Datos para mostrar (pedido, producto, importe, avance…). */
  info: Pick<LineaTablero, "pedido" | "producto" | "importe_bs" | "avance_id" | "kg_objetivo">;
  /** Kg procesados ya registrados para esta línea (0 si es nueva). */
  procesado: number;
  /** Parte de lo procesado que no rechazó Calidad: es lo que cumple el plan. */
  conforme: number;
  /** El área ya terminó con el ID: se conserva o se quita, sin cambiar kg ni máquina. */
  terminado: boolean;
}

/** ID pendiente con los kg que todavía no están en ningún cronograma; null si no se conoce su peso. */
export interface IdPorProgramar extends IdPendiente {
  kg: number | null;
}

export function borradorDesdeTablero(tablero: Tablero): LineaBorrador[] {
  return tablero.maquinas
    .flatMap(m => m.lineas)
    .sort((a, b) => a.posicion - b.posicion)
    .filter(l => l.equipo)
    .map(l => ({
      key: `${l.orden_produccion.id}`,
      orden_produccion: l.orden_produccion.id,
      numero: l.orden_produccion.numero,
      equipo: l.equipo!.id,
      cantidad: kgTexto(l.kg_plan),
      fecha: l.fecha_programada,
      info: { pedido: l.pedido, producto: l.producto, importe_bs: l.importe_bs, avance_id: l.avance_id, kg_objetivo: l.kg_objetivo },
      procesado: num(l.kg_procesados),
      conforme: num(l.kg_conformes),
      terminado: l.terminado,
    }));
}

function lineaDesdePendiente(p: IdPorProgramar, equipo: number): LineaBorrador {
  return {
    key: `${p.orden_produccion.id}`,
    orden_produccion: p.orden_produccion.id,
    numero: p.orden_produccion.numero,
    equipo,
    cantidad: p.kg ? kgTexto(p.kg) : "",
    fecha: null,
    info: { pedido: p.pedido, producto: p.producto, importe_bs: p.importe_bs, avance_id: p.avance_id, kg_objetivo: p.kg_objetivo },
    procesado: 0,
    conforme: 0,
    terminado: false,
  };
}

/** Pone los kg sin programar de cada ID en la máquina. Hay una línea por ID: si ya está en el plan, se suman a la suya. */
export function asignar(borrador: LineaBorrador[], pendientes: IdPorProgramar[], equipo: number): LineaBorrador[] {
  const nuevos = new Map(pendientes.map(p => [p.orden_produccion.id, p]));
  const lineas = borrador.map(l => {
    const p = nuevos.get(l.orden_produccion);
    nuevos.delete(l.orden_produccion);
    return p?.kg ? { ...l, cantidad: kgTexto((leerKg(l.cantidad) ?? 0) + p.kg) } : l;
  });
  return [...lineas, ...[...nuevos.values()].map(p => lineaDesdePendiente(p, equipo))];
}

/** Añade los saldos de cronogramas anteriores, cada uno a la máquina que tenía (o a `respaldo` si ya no está en el área). */
export function agregarSaldos(borrador: LineaBorrador[], pendientes: IdPorProgramar[], maquinas: Maquina[], respaldo: number): LineaBorrador[] {
  const validas = new Set(maquinas.map(m => m.id));
  return pendientes.filter(p => p.arrastre).reduce((lineas, p) => {
    const equipo = p.arrastre!.equipo;
    return asignar(lineas, [{ ...p, kg: num(p.arrastre!.kg_saldo) }], equipo !== null && validas.has(equipo) ? equipo : respaldo);
  }, borrador);
}

/** Mueve una línea dentro de su máquina (−1 arriba, +1 abajo). */
export function mover(borrador: LineaBorrador[], key: string, dir: -1 | 1): LineaBorrador[] {
  const linea = borrador.find(l => l.key === key);
  if (!linea) return borrador;
  const mismas = borrador.filter(l => l.equipo === linea.equipo);
  const idx = mismas.indexOf(linea);
  const destino = mismas[idx + dir];
  if (!destino) return borrador;
  const a = borrador.indexOf(linea);
  const b = borrador.indexOf(destino);
  const copia = [...borrador];
  [copia[a], copia[b]] = [copia[b], copia[a]];
  return copia;
}

/** Líneas en el formato del backend; la posición sigue el orden por máquina. */
export function lineasParaGuardar(borrador: LineaBorrador[], maquinas: Maquina[]): LineaInput[] {
  const orden = new Map(maquinas.map((m, i) => [m.id, i]));
  const ordenadas = [...borrador].sort((a, b) => (orden.get(a.equipo) ?? 999) - (orden.get(b.equipo) ?? 999));
  return ordenadas.map((l, i) => ({
    orden_produccion: l.orden_produccion,
    equipo: l.equipo,
    cantidad_programada: (leerKg(l.cantidad) ?? 0).toFixed(2),
    fecha_programada: l.fecha || null,
    posicion: i + 1,
  }));
}

export function erroresBorrador(borrador: LineaBorrador[]): string | null {
  for (const l of borrador) {
    if (!leerKg(l.cantidad)) return `Indica los kg del ID ${l.numero} (mayor que 0).`;
  }
  return null;
}

/* ------------------------------------------------------------------ */
/* Consolidado de materiales                                           */
/* ------------------------------------------------------------------ */

export interface FilaMaterial {
  material: string;
  ids: number;
  kgPlan: number;
  kgProc: number;
  kgSaldo: number;
  monto: number;
  avance: number | null;
  lineas: LineaTablero[];
}

export function consolidadoMateriales(lineas: LineaTablero[]): FilaMaterial[] {
  const grupos = new Map<string, LineaTablero[]>();
  for (const l of lineas) {
    const key = (l.producto?.material || "Sin material").toUpperCase();
    grupos.set(key, [...(grupos.get(key) ?? []), l]);
  }
  return [...grupos.entries()]
    .map(([material, ls]) => {
      const avances = ls.map(l => l.avance_id).filter((a): a is number => a !== null);
      return {
        material,
        ids: new Set(ls.map(l => l.orden_produccion.id)).size,
        kgPlan: ls.reduce((s, l) => s + num(l.kg_plan), 0),
        kgProc: ls.reduce((s, l) => s + num(l.kg_procesados), 0),
        kgSaldo: ls.reduce((s, l) => s + num(l.kg_saldo), 0),
        monto: ls.reduce((s, l) => s + num(l.importe_bs), 0),
        avance: avances.length ? avances.reduce((s, a) => s + a, 0) / avances.length : null,
        lineas: ls,
      };
    })
    .sort((a, b) => b.kgPlan - a.kgPlan);
}

/* ------------------------------------------------------------------ */
/* Errores de la API                                                   */
/* ------------------------------------------------------------------ */

/** Extrae el mensaje del backend ({detail}) o el primer error de campo de DRF. */
export function mensajeError(error: unknown): string {
  const e = error as { code?: string; details?: unknown; message?: string } | null;
  const details = e?.details as Record<string, unknown> | undefined;
  if (details && typeof details === "object") {
    if (typeof details.detail === "string") return details.detail;
    const primero = (valor: unknown): string | null => {
      if (typeof valor === "string") return valor;
      if (Array.isArray(valor)) {
        for (const v of valor) {
          const m = primero(v);
          if (m) return m;
        }
      }
      if (valor && typeof valor === "object") {
        for (const v of Object.values(valor)) {
          const m = primero(v);
          if (m) return m;
        }
      }
      return null;
    };
    const m = primero(details);
    if (m) return m;
  }
  return FALLAS[e?.code ?? ""]?.(e?.message ?? "") ?? (e?.message && !EN_INGLES.test(e.message) ? e.message : "No se pudo completar la operación.");
}

/** Lo que dice el navegador cuando la respuesta no trae mensaje. */
const EN_INGLES = /^(network error|request failed|timeout of|request aborted)/i;
const FALLAS: Partial<Record<string, (mensaje: string) => string>> = {
  NETWORK_ERROR: mensaje => !EN_INGLES.test(mensaje) ? mensaje
    : /^timeout/i.test(mensaje) ? "El sistema tardó demasiado en responder. Antes de repetir, revisa si el cambio ya quedó guardado."
      : "No hay conexión con el sistema. Revisa la red o que el servidor esté encendido, y vuelve a intentar.",
  SERVER_ERROR: mensaje => EN_INGLES.test(mensaje) ? "El sistema tuvo una falla interna. Vuelve a intentar y, si sigue igual, avisa a quien lo administra." : mensaje,
};
