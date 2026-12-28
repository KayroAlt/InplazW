/** Mezclas de hoy: en qué paso está cada trabajo de Extrusión, qué falta preparar y qué se hace primero. */
import { num } from "../programacion/programacion.model";
import { lista } from "../programacion/trabajos-dia.model";
import { describirCargas, dividirEnCargas, kilos, redondear } from "./materiales.model";
import type {
  ConsumoId, Devolucion, Distribucion, Entrega, MateriaPrima, Mezcla, Necesidades, NecesidadId, OrdenPreparada, Permisos, Preparada,
} from "./materiales.types";

/** Una diferencia menor es de la balanza: no se propone devolverla. */
const SOBRA_MINIMA_KG = 1;

export type AccionTrabajo = "recibir" | "entregar" | "elegir" | "devolver" | "vuelve";
export type AccionReceta = "preparar" | "carga";
/** Formulario abierto: qué se hace y en qué tarjeta. */
export interface Abierto {
  tipo: AccionTrabajo | AccionReceta | "corregir" | "noDevolver" | "anular";
  id: string;
}

export interface TrabajoMezcla {
  /** Identifica la tarjeta: un trabajo puede tener además una devolución en camino. */
  id: string;
  orden: { id: number; numero: string };
  maquinas: string[];
  producto: NecesidadId["producto"];
  mezcla: number | null;
  receta: string;
  estado: string;
  tono: "en_curso" | "pendiente" | "finalizado" | "rechazado" | "neutral";
  linea: string;
  accion: AccionTrabajo | null;
  boton: string;
  /** Hoy espera mezcla. */
  espera: boolean;
  /** Lo que se puede llevar o devolver. */
  kg: number;
  /** Lo que le falta recibir. */
  falta: number;
  entrega: Entrega | null;
  devolucion: Devolucion | null;
  /** Recibido y sin usar. */
  consumo: ConsumoId | null;
}

/** Reparte lo ya preparado entre los trabajos, en el orden de la lista. */
function alcance(ids: NecesidadId[], datos: Necesidades): Map<number, number> {
  const libre = new Map(datos.mezclas.map(m => [m.mezcla, num(m.kg_disponibles)]));
  return new Map(ids.map(i => {
    const hay = libre.get(i.mezcla ?? 0) ?? 0;
    const kg = redondear(Math.min(hay, num(i.kg_por_suministrar)));
    libre.set(i.mezcla ?? 0, hay - kg);
    return [i.orden_produccion.id, kg];
  }));
}

const PERMISO: Record<AccionTrabajo, keyof Permisos> = {
  recibir: "puede_recibir", entregar: "puede_gestionar", elegir: "puede_gestionar", devolver: "puede_devolver", vuelve: "puede_recibir_devolucion",
};
const BOTON: Record<AccionTrabajo, string> = {
  recibir: "Recibir", entregar: "Entregar", elegir: "Elegir receta", devolver: "Devolver", vuelve: "Ya volvió",
};

/**
 * `hoy` son las necesidades de hoy y `hasta` las del último día elegido (puede ser el mismo).
 * Solo se entrega lo de hoy; lo de los días siguientes se deja preparado.
 */
export function trabajosMezcla(hoy: Necesidades, hasta: Necesidades, d: Distribucion, mezclas: Mezcla[]): TrabajoMezcla[] {
  const receta = (id: number | null) => mezclas.find(m => m.id === id)?.nombre_completo ?? "";
  const deHoy = new Map(hoy.ids.map(i => [i.orden_produccion.id, i]));
  // Primero alcanza para lo de hoy.
  const ordenados = [...hasta.ids].sort((a, b) => Number(deHoy.has(b.orden_produccion.id)) - Number(deHoy.has(a.orden_produccion.id)));
  const alcanza = alcance(ordenados, hasta);
  const consumos = new Map(d.consumos.map(c => [c.orden_produccion.id, c]));
  const enCamino = new Map<number, Entrega[]>();
  for (const e of [...d.entregas].reverse()) if (!e.recepcion) enCamino.set(e.orden_produccion.id, [...(enCamino.get(e.orden_produccion.id) ?? []), e]);

  const armar = (base: Partial<TrabajoMezcla> & Pick<TrabajoMezcla, "id" | "orden" | "estado" | "tono" | "linea">): TrabajoMezcla => ({
    maquinas: [], producto: null, mezcla: null, receta: "", accion: null, espera: false, kg: 0, falta: 0, entrega: null, devolucion: null, consumo: null,
    ...base, boton: base.accion && d[PERMISO[base.accion]] ? base.boton ?? BOTON[base.accion] : "",
  });
  const camino = (e: Entrega) => ({
    estado: "En camino", tono: "en_curso", linea: `Van ${kilos(e.kg)} kg. ¿Ya llegaron?`, accion: "recibir", espera: true, kg: num(e.kg), entrega: e,
  } as const);

  const trabajos = ordenados.map(i => {
    const { id, numero } = i.orden_produccion;
    const falta = num(i.kg_por_suministrar);
    const paraHoy = num(deHoy.get(id)?.kg_por_suministrar);
    const hay = alcanza.get(id) ?? 0;
    const consumo = consumos.get(id) ?? null;
    const comun = {
      id: `t${id}`, orden: { id, numero }, maquinas: i.maquinas ?? [], producto: i.producto, mezcla: i.mezcla, receta: receta(i.mezcla), falta, consumo,
    };
    const entrega = enCamino.get(id)?.[0];
    if (entrega) return armar({ ...comun, ...camino(entrega) });
    if (falta <= 0) {
      const empezo = num(consumo?.kg_registrado) > 0;
      return armar({ ...comun, estado: empezo ? "Ya empezó" : "Ya puede empezar", tono: "finalizado", linea: "Tiene toda su mezcla" });
    }
    const necesita = `${num(i.kg_entregados) > 0 ? `Tiene ${kilos(i.kg_entregados)}; faltan` : "Necesita"} ${kilos(falta)} kg`;
    if (!i.mezcla) return armar({ ...comun, estado: "Sin receta", tono: "rechazado", linea: necesita, accion: "elegir", espera: paraHoy > 0 });
    if (paraHoy <= 0) {
      const alcanzaTodo = hay >= falta;
      return armar({ ...comun, estado: alcanzaTodo ? "Mezcla lista" : "Falta preparar", tono: alcanzaTodo ? "finalizado" : "pendiente", linea: `${necesita}, no es para hoy` });
    }
    const kg = Math.min(hay, paraHoy);
    if (kg >= paraHoy) return armar({ ...comun, estado: "Lista para llevar", tono: "finalizado", linea: necesita, accion: "entregar", kg, espera: true });
    return armar({
      ...comun, estado: "Falta preparar", tono: "pendiente", linea: `${necesita}${kg > 0 ? `. Hay ${kilos(kg)} listos` : ""}`, espera: true,
      ...(kg > 0 ? { accion: "entregar" as const, boton: "Entregar parte", kg } : {}),
    });
  });

  const puestos = new Set(hasta.ids.map(i => i.orden_produccion.id));
  const deConsumo = (c: ConsumoId) => ({ orden: c.orden_produccion, mezcla: c.mezcla.id, receta: receta(c.mezcla.id) || c.mezcla.nombre, consumo: c });
  for (const [id, [entrega]] of enCamino) {
    if (!puestos.has(id)) trabajos.push(armar({ id: `t${id}`, orden: entrega.orden_produccion, mezcla: entrega.mezcla.id, receta: receta(entrega.mezcla.id) || entrega.mezcla.nombre, ...camino(entrega) }));
  }
  for (const v of d.devoluciones) if (v.estado === "pendiente") {
    trabajos.push(armar({
      id: `d${v.id}`, orden: v.orden_produccion, mezcla: v.mezcla.id, receta: receta(v.mezcla.id) || v.mezcla.nombre, estado: "Devuelve mezcla", tono: "en_curso",
      linea: `${kilos(v.kg)} kg vuelven a Almacenes`, accion: "vuelve", kg: num(v.kg), devolucion: v,
    }));
  }
  for (const c of d.consumos) {
    const sobra = num(c.kg_en_area);
    if (!c.terminado || sobra < SOBRA_MINIMA_KG || enCamino.has(c.orden_produccion.id)) continue;
    trabajos.push(armar({ id: `s${c.orden_produccion.id}`, ...deConsumo(c), estado: "Terminó", tono: "neutral", linea: `Sobraron ${kilos(sobra)} kg`, accion: "devolver", kg: sobra }));
  }
  // Primero lo que se puede hacer ya, después lo que espera su mezcla y al final lo que está completo.
  const lugar = (t: TrabajoMezcla) => (t.accion && t.espera ? 0 : t.accion ? 1 : t.falta > 0 ? 2 : 3);
  return trabajos.sort((a, b) => lugar(a) - lugar(b));
}

export interface CargaReceta {
  orden: OrdenPreparada;
  carga: Preparada;
  /** Posición dentro de las cargas abiertas de la receta. */
  posicion: number;
}

export interface RecetaPorPreparar {
  mezcla: number;
  nombre: string;
  /** Trabajos que la esperan. */
  para: string[];
  cargas: CargaReceta[];
  /** Primera carga sin terminar; null: todavía no se empezó. */
  siguiente: CargaReceta | null;
  /** Kg que faltan y no tienen carga creada. */
  sinCargas: number;
  /** Todo lo que falta preparar. */
  queda: number;
  cortos: Array<{ nombre: string; hay: number; falta: number }>;
}

export function recetasPorPreparar(hasta: Necesidades, ordenes: OrdenPreparada[], mezclas: Mezcla[], materias: MateriaPrima[]): RecetaPorPreparar[] {
  const abiertas = ordenes.filter(o => o.estado === "programada" || o.estado === "parcial")
    .sort((a, b) => a.fecha_programada.localeCompare(b.fecha_programada) || a.id - b.id);
  const ids = new Set([...hasta.mezclas.filter(m => num(m.kg_por_preparar) > 0).map(m => m.mezcla), ...abiertas.map(o => o.mezcla.id)]);
  return [...ids].flatMap(id => {
    const propias = abiertas.filter(o => o.mezcla.id === id);
    const cargas = propias.flatMap(orden => orden.preparadas.filter(p => p.estado !== "anulada").map(carga => ({ orden, carga })))
      .map((c, i) => ({ ...c, posicion: i + 1 }));
    const siguiente = cargas.find(c => c.carga.estado === "pendiente") ?? null;
    const sinCargas = num(hasta.mezclas.find(m => m.mezcla === id)?.kg_por_preparar);
    if (!siguiente && sinCargas <= 0) return [];
    const mezcla = mezclas.find(m => m.id === id);
    const pendientes = cargas.reduce((s, c) => s + (c.carga.estado === "pendiente" ? num(c.carga.kg_previstos) : 0), 0);
    const usadas = new Set([...(mezcla?.componentes ?? []).map(c => c.materia_prima), ...propias.flatMap(o => o.materiales.map(m => m.materia_prima))]);
    return [{
      mezcla: id,
      nombre: mezcla?.nombre_completo ?? propias[0]?.mezcla.nombre_completo ?? "Mezcla",
      para: hasta.ids.filter(i => i.mezcla === id && num(i.kg_por_suministrar) > 0).map(i => i.orden_produccion.numero),
      cargas, siguiente, sinCargas, queda: redondear(pendientes + sinCargas),
      // Lo comprometido ya cuenta las cargas creadas de todas las recetas. Lo que nunca se contó no avisa.
      cortos: materias.filter(m => usadas.has(m.id) && m.saldo_kg !== null).flatMap(m => {
        const porcentaje = num(mezcla?.componentes.find(c => c.materia_prima === m.id)?.porcentaje);
        const falta = redondear(num(m.comprometido_kg) + (sinCargas * porcentaje) / 100 - Math.max(num(m.saldo_kg), 0));
        return falta > 0 ? [{ nombre: m.nombre, hay: num(m.saldo_kg), falta }] : [];
      }),
    }];
  }).sort((a, b) => Number(b.siguiente !== null) - Number(a.siguiente !== null) || a.nombre.localeCompare(b.nombre));
}

export const paraTexto = (r: RecetaPorPreparar) =>
  `${r.para.length ? `Para ${lista(r.para)}. ` : ""}Falta preparar ${kilos(r.queda)} kg${r.siguiente ? "" : `: ${describirCargas(dividirEnCargas(r.queda))}`}.`;

export const botonReceta = (r: RecetaPorPreparar) => (r.siguiente ? `Preparar carga ${r.siguiente.posicion}` : `Preparar ${kilos(r.sinCargas)} kg`);
export const abrirReceta = (r: RecetaPorPreparar): Abierto => ({ tipo: r.siguiente ? "carga" : "preparar", id: String(r.mezcla) });

export interface Siguiente {
  titulo: string;
  detalle: string;
  boton: string;
  abrir: Abierto | null;
}

/** Lo primero que se puede hacer; si nada le toca a este usuario, lo primero que se espera de otro. */
export function queSigueMezclas(trabajos: TrabajoMezcla[], recetas: RecetaPorPreparar[], gestiona: boolean): Siguiente {
  const de = (accion: AccionTrabajo, sirve: (t: TrabajoMezcla) => boolean = () => true) => trabajos.find(t => t.accion === accion && sirve(t));
  const donde = (t: TrabajoMezcla) => (t.maquinas.length ? lista(t.maquinas) : "Extrusión");
  const paso = (t: TrabajoMezcla | undefined, titulo: (n: string) => string, detalle: (t: TrabajoMezcla) => string, boton: string): Siguiente[] =>
    t ? [{ titulo: titulo(t.orden.numero), detalle: detalle(t), boton: t.boton && boton, abrir: t.boton && t.accion ? { tipo: t.accion, id: t.id } : null }] : [];
  const receta = recetas[0];
  const pasos = [
    ...paso(de("recibir"), n => `La mezcla de ${n} va en camino`, t => `No se puede empezar en ${donde(t)} hasta confirmar que llegó.`, "Confirmar que llegó"),
    ...paso(de("entregar", t => t.kg >= t.falta), n => `La mezcla de ${n} está lista`, t => `Llévala a ${donde(t)}: ${kilos(t.kg)} kg de ${t.receta}.`, "Entregar"),
    ...paso(de("elegir"), n => `${n} no tiene receta`, () => "Sin receta no se sabe qué mezcla preparar.", "Elegir receta"),
    ...(receta ? [{ titulo: `Falta preparar ${receta.nombre}`, detalle: paraTexto(receta), boton: gestiona ? botonReceta(receta) : "", abrir: gestiona ? abrirReceta(receta) : null }] : []),
    ...paso(de("entregar"), n => `Hay mezcla lista para ${n}`, t => `Llévala a ${donde(t)}: ${kilos(t.kg)} kg de ${t.receta}.`, "Entregar"),
    ...paso(de("devolver"), n => `Sobró mezcla de ${n}`, t => `${kilos(t.kg)} kg siguen en Extrusión.`, "Devolver"),
    ...paso(de("vuelve"), n => `Vuelve mezcla de ${n}`, t => `${kilos(t.kg)} kg van a Almacenes.`, "Confirmar que volvió"),
  ];
  return pasos.find(p => p.abrir) ?? pasos[0] ?? { titulo: "Extrusión ya tiene toda su mezcla", detalle: "No queda nada por hacer.", boton: "", abrir: null };
}

/** Cuánto de lo que Extrusión necesita hoy ya está en el área. Lo que va en camino todavía no cuenta. */
export function avanceHoy(hoy: Necesidades, entregas: Entrega[]): { tiene: number; necesita: number } {
  const camino = (id: number) => entregas.filter(e => !e.recepcion && e.orden_produccion.id === id).reduce((s, e) => s + num(e.kg), 0);
  return hoy.ids.reduce((s, i) => {
    const necesita = num(i.kg_por_procesar);
    const tiene = Math.min(Math.max(num(i.kg_entregados) - camino(i.orden_produccion.id), 0), necesita);
    return { tiene: s.tiene + tiene, necesita: s.necesita + necesita };
  }, { tiene: 0, necesita: 0 });
}

export const contarEspera = (trabajos: TrabajoMezcla[]) => trabajos.filter(t => t.espera).length;
