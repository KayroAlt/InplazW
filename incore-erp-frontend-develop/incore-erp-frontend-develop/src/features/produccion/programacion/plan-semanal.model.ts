/** Cálculos de «Plan semanal»: lo que falta programar, la carga de cada máquina y los puntos por revisar. */
import { addDays, asignar, fechaCorta, fmt, kgTexto, leerKg, num, type IdPorProgramar, type LineaBorrador } from "./programacion.model";
import type { EstadoVisual, IdPendiente, MaquinaArea } from "./programacion.types";

const DIAS_SEMANA = 7;
const TOLERANCIA = 0.005;

export const ESTADO_CORTO: Record<EstadoVisual, string> = {
  borrador: "Borrador",
  vigente: "Publicado",
  publicado_futuro: "Publicado",
  pendiente_cierre: "Por cerrar",
  cerrado: "Cerrado",
  cancelado: "Cancelado",
};

export const entregaDe = (l: { pedido: IdPendiente["pedido"] }) => l.pedido?.fecha_entrega?.slice(0, 10) ?? null;
/** «Cliente Andino · 40×60 · PEBD»; las medidas llegan con decimales («40.00×60.00»). */
export const detalleDe = ({ pedido, producto }: Pick<IdPendiente, "pedido" | "producto">) =>
  [pedido?.cliente, producto?.medida.replace(/\.0+(?=\D|$)/g, ""), producto?.material?.toUpperCase()].filter(Boolean).join(" · ");

export const kgDe = (l: LineaBorrador) => leerKg(l.cantidad) ?? 0;

/** Lo que un cronograma toma de un ID: lo ya cumplido en la semana dejó de ser saldo. */
export interface KgEnPlan {
  orden_produccion: number;
  kg: number;
  conforme: number;
}

/** ID con kg que no están en ningún cronograma. `enPlan`: lo que lleva el de la pantalla, que la API no descuenta. */
export function porProgramar(pendientes: IdPendiente[], enPlan: KgEnPlan[]): IdPorProgramar[] {
  const tomado = new Map(enPlan.map(l => [l.orden_produccion, Math.max(l.kg - l.conforme, 0)]));
  return pendientes.flatMap((p): IdPorProgramar[] => {
    const mio = tomado.get(p.orden_produccion.id);
    if (p.kg_libre === null) return mio === undefined ? [{ ...p, kg: null }] : [];
    const kg = Math.round((num(p.kg_libre) - (mio ?? 0)) * 100) / 100;
    return kg > TOLERANCIA ? [{ ...p, kg }] : [];
  });
}

export const kgPorProgramar = (ids: IdPorProgramar[]) => ids.reduce((s, p) => s + (p.kg ?? 0), 0);

/* ------------------------------------------------------------------ Carga */

export interface Carga {
  kg: number;
  /** Días que ocupa, de una semana de 7 trabajando día y noche. null: la máquina no tiene kg por hora registrados. */
  dias: number | null;
  /** Kg que todavía caben en la semana; negativo si se pasa. */
  caben: number;
}

const masLenta = (m: MaquinaArea) => Math.min(...Object.values(m.kg_h ?? {}).map(num));

/** Kg por hora de la máquina con ese material; si no lo tiene registrado, su velocidad más baja. */
function velocidad(m: MaquinaArea, material: string | undefined) {
  return num(m.kg_h?.[(material ?? "").toUpperCase()]) || masLenta(m);
}

export function cargaDe(m: MaquinaArea, lineas: Array<{ kg: number; material?: string }>): Carga {
  const kg = lineas.reduce((s, l) => s + l.kg, 0);
  const lenta = masLenta(m);
  if (!Number.isFinite(lenta) || lenta <= 0) return { kg, dias: null, caben: 0 };
  const dias = lineas.reduce((s, l) => s + l.kg / (velocidad(m, l.material) * 24), 0);
  return { kg, dias, caben: (DIAS_SEMANA - dias) * 24 * lenta };
}

export const excede = (c: Carga) => c.dias !== null && c.dias > DIAS_SEMANA + 0.05;
export const cargaTexto = (c: Carga) => (c.dias === null ? "" : `${fmt(c.dias)} de ${DIAS_SEMANA} días`);
export const cabenTexto = (c: Carga) =>
  c.dias === null ? "" : c.caben < 0 ? `Excede ${fmt(-c.caben, 0)} kg` : `Caben ${fmt(c.caben, 0)} kg más`;

const enMaquina = (lineas: LineaBorrador[], m: MaquinaArea) =>
  lineas.filter(l => l.equipo === m.id).map(l => ({ kg: kgDe(l), material: l.info.producto?.material }));

export const cargaBorrador = (m: MaquinaArea, lineas: LineaBorrador[]) => cargaDe(m, enMaquina(lineas, m));

/** Máquina operativa con menos carga si recibe esos ID; las que no operan quedan al final. */
export function maquinaMasLibre(maquinas: MaquinaArea[], lineas: LineaBorrador[], ids: IdPorProgramar[] = []): MaquinaArea | null {
  const peso = (m: MaquinaArea) => {
    const c = cargaBorrador(m, asignar(lineas, ids, m.id));
    return [m.estado === "operativo" ? 0 : 1, c.dias ?? c.kg];
  };
  return [...maquinas].sort((a, b) => peso(a)[0] - peso(b)[0] || peso(a)[1] - peso(b)[1])[0] ?? null;
}

/* ------------------------------------------------------------------ Puntos por revisar */

export interface Punto {
  key: string;
  titulo: string;
  texto: string;
  /** No deja publicar: el servidor lo rechazaría. Los demás solo avisan. */
  bloquea?: boolean;
  /** Botón que lo resuelve: deja el programa así, o marca esos ID en la lista. */
  arreglo?: { texto: string; lineas: LineaBorrador[] } | { texto: string; marcar: number[] };
}

/** Kg máximos que acepta el servidor para cada ID del programa; null si no se conoce su peso. */
export function maximoDe(linea: LineaBorrador, pendientes: IdPendiente[], reprograma: boolean): number | null {
  const p = pendientes.find(x => x.orden_produccion.id === linea.orden_produccion);
  if (p && p.kg_libre === null) return null;
  return Math.round((num(p?.kg_libre) + (reprograma ? linea.conforme : 0)) * 100) / 100;
}

export function puntosPorRevisar({ lineas, maquinas, pendientes, sinProgramar, lunes, reprograma, antes = [] }: {
  lineas: LineaBorrador[];
  maquinas: MaquinaArea[];
  /** undefined mientras se consultan: sin ellos no se conoce el saldo de cada ID. */
  pendientes: IdPendiente[] | undefined;
  sinProgramar: IdPorProgramar[];
  lunes: string;
  reprograma: boolean;
  /** Las líneas publicadas, al reprogramar. */
  antes?: LineaBorrador[];
}): Punto[] {
  const puntos: Punto[] = [];
  const cambiar = (linea: LineaBorrador, cambio: Partial<LineaBorrador>) => lineas.map(l => (l === linea ? { ...l, ...cambio } : l));

  for (const l of lineas.filter(x => !x.terminado)) {
    const kg = kgDe(l);
    const maximo = pendientes ? maximoDe(l, pendientes, reprograma) : null;
    const sobra = maximo !== null && kg > maximo + TOLERANCIA;
    if (kg > 0 && !sobra) continue;
    puntos.push({
      key: `kg-${l.key}`, titulo: l.numero, bloquea: true,
      texto: sobra ? `${kgTexto(kg)} kg supera su saldo de ${kgTexto(maximo)} kg` : "faltan los kg",
      arreglo: maximo === null ? undefined
        : maximo > TOLERANCIA ? { texto: `Usar ${kgTexto(maximo)} kg`, lineas: cambiar(l, { cantidad: kgTexto(maximo) }) }
          : { texto: "Quitar del plan", lineas: lineas.filter(x => x !== l) },
    });
  }

  for (const l of antes) {
    if (l.terminado || l.procesado <= TOLERANCIA || lineas.some(x => x.orden_produccion === l.orden_produccion)) continue;
    const codigo = maquinas.find(m => m.id === l.equipo)?.codigo;
    puntos.push({
      key: `quitado-${l.key}`, titulo: l.numero,
      texto: `lo quitas del plan y ya se está trabajando${codigo ? ` en ${codigo}` : ""}: van ${kgTexto(l.procesado)} de ${l.cantidad} kg`,
      arreglo: { texto: "Dejarlo en el plan", lineas: [...lineas, l] },
    });
  }

  for (const m of maquinas) {
    const carga = cargaBorrador(m, lineas);
    if (!excede(carga)) continue;
    const ultima = lineas.filter(l => l.equipo === m.id && !l.terminado).pop();
    const destino = ultima && maquinas
      .filter(o => o.id !== m.id && o.estado === "operativo")
      .map(o => ({ o, carga: cargaBorrador(o, cambiar(ultima, { equipo: o.id })) }))
      .filter(x => x.carga.dias !== null && !excede(x.carga))
      .sort((a, b) => a.carga.dias! - b.carga.dias!)[0]?.o;
    puntos.push({
      key: `carga-${m.id}`, titulo: m.codigo, texto: `${fmt(carga.dias)} días de carga en una semana de ${DIAS_SEMANA}`,
      arreglo: destino && { texto: `Pasar ${ultima.numero} a ${destino.codigo}`, lineas: cambiar(ultima, { equipo: destino.id }) },
    });
  }

  for (const l of lineas) {
    const entrega = entregaDe(l.info);
    if (l.terminado || !l.fecha || !entrega || l.fecha <= entrega) continue;
    puntos.push({
      key: `dia-${l.key}`, titulo: l.numero, texto: `puesto el ${fechaCorta(l.fecha)}, se entrega el ${fechaCorta(entrega)}`,
      arreglo: { texto: "Quitar el día", lineas: cambiar(l, { fecha: null }) },
    });
  }

  const domingo = addDays(lunes, 6);
  const urgentes = sinProgramar.filter(p => (entregaDe(p) ?? "9999") <= domingo);
  if (urgentes.length) {
    puntos.push({
      key: "entregas", titulo: `${urgentes.length} ID`, texto: `con entrega hasta el ${fechaCorta(domingo)} sin programar`,
      arreglo: { texto: "Marcar", marcar: urgentes.map(p => p.orden_produccion.id) },
    });
  }
  return puntos;
}
