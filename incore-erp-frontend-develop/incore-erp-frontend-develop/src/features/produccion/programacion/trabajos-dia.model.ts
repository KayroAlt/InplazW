/** Qué dice la pantalla «Trabajos del día» en cada momento. Sin estado ni llamadas a la API. */
import { nombreProducto } from "../ejecucion/ejecucion.model";
import { DIAS_CORTOS, MESES, addDays, fmt, normalizar, num, parseIso } from "./programacion.model";
import type { DetalleDia, FaltaPoner, MaquinaDia, ResumenAreaDia, TrabajoDia, TrabajosDia } from "./programacion.types";

export const MOTIVOS_QUITAR = ["Falta material", "Falla de la máquina", "Entró algo urgente"];

const DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"];
const indiceDia = (fecha: string) => (parseIso(fecha).getDay() + 6) % 7;
const mayuscula = (texto: string) => texto.charAt(0).toUpperCase() + texto.slice(1);

export const diaCorto = (fecha: string) => DIAS_CORTOS[indiceDia(fecha)].toLowerCase();
export const diaLargo = (fecha: string) => `${DIAS[indiceDia(fecha)]} ${parseIso(fecha).getDate()} de ${MESES[parseIso(fecha).getMonth()]}`;

export function fechaTexto(fecha: string, hoy: string) {
  const largo = diaLargo(fecha);
  const dia = fecha === hoy ? `Hoy, ${largo}` : fecha === addDays(hoy, 1) ? `Mañana, ${largo}` : mayuscula(largo);
  return `${dia} · de 07:00 a 07:00 del día siguiente`;
}

/** «hoy» o «el jueves». */
export const enDia = (fecha: string, hoy: string) => (fecha === hoy ? "hoy" : `el ${DIAS[indiceDia(fecha)]}`);

/** Kg sin ceros de más: «900», «1.234,5». */
export const kgTexto = (kg: string | number) => fmt(kg, 2).replace(/,00$|(,\d)0$/, "$1");

/** Totales: sin decimales, para leerlos de un vistazo. */
export const kgTotal = (kg: string | number) => fmt(kg, 0);

export const lista = (textos: string[]) => textos.join(", ").replace(/, ([^,]*)$/, " y $1");

export const describir = ({ producto, pedido }: Pick<TrabajoDia, "producto" | "pedido">) => ({
  // El número no se separa de su unidad al cortar la línea.
  producto: producto ? nombreProducto(producto).replace(/ (×|cm|µ)/g, "\u00a0$1").replace(/× /g, "×\u00a0") : "Producto",
  cliente: pedido?.cliente ?? "",
});

/** «1.234,5», «25,5» o «25.5» → número; null si no lo es. El punto con tres cifras detrás separa miles, como se muestran. */
export function leerKg(texto: string): number | null {
  const limpio = texto.trim().replace(/\.(?=\d{3}(\D|$))/g, "").replace(",", ".");
  return /^\d+(\.\d+)?$/.test(limpio) ? Number(limpio) : null;
}

/** Valida los kg escritos para cada trabajo del plan. Los que se dejan vacíos no se ponen. */
export function lineasPoner(trabajos: FaltaPoner[], kg: Record<number, string>) {
  const lineas: Array<{ orden_produccion: number; kg: string }> = [];
  for (const t of trabajos) {
    const { id, numero } = t.orden_produccion;
    const texto = kg[id] ?? "";
    if (!texto.trim()) continue;
    const valor = leerKg(texto);
    if (!valor) return { error: `Escribe cuántos kg de ${numero}.`, lineas: [] };
    if (valor > num(t.kg_quedan) + 0.005) return { error: `De ${numero} solo quedan ${kgTexto(t.kg_quedan)} kg.`, lineas: [] };
    lineas.push({ orden_produccion: id, kg: valor.toFixed(2) });
  }
  return lineas.length ? { error: null, lineas } : { error: "Escribe cuántos kg.", lineas: [] };
}

export const abiertos = (m: MaquinaDia) => m.trabajos.filter(t => t.habilitaciones.length > 0);

/** Todas las habilitaciones abiertas de la máquina con el trabajo movido un lugar; null si ya está en el extremo. */
export function ordenMovido(m: MaquinaDia, ordenId: number, paso: -1 | 1): number[] | null {
  const filas = abiertos(m);
  const desde = filas.findIndex(t => t.orden_produccion.id === ordenId);
  const hasta = desde + paso;
  if (desde < 0 || hasta < 0 || hasta >= filas.length) return null;
  [filas[desde], filas[hasta]] = [filas[hasta], filas[desde]];
  return filas.flatMap(t => t.habilitaciones);
}

/** Lo que le falta a un trabajo para empezar; null si nada lo impide. */
export function faltaMaterialDe(t: TrabajoDia, area: string) {
  if (t.material !== "sin_material" && t.material !== "en_transito") return null;
  if (normalizar(area).includes("extrus")) return "Falta recibir la mezcla";
  if (!t.origen) return "Falta material";
  return t.material === "en_transito" ? `Falta recibir lo que mandó ${t.origen}` : `Falta que llegue de ${t.origen}`;
}

/** Aviso debajo de un trabajo: dónde se hace, si va fuera de orden o qué lo frena. `lugar` es el que ocupa en la cola, desde 0. */
export function avisoTrabajo(t: TrabajoDia, area: string, lugar: number): { texto: string; tono: "dato" | "atencion" } | null {
  if (t.equipo_real) return { texto: `${t.en_marcha ? "Se está haciendo" : "Se trabajó"} en ${t.equipo_real.codigo}`, tono: "dato" };
  if (t.en_marcha && lugar > 0) return { texto: "Se está haciendo ahora", tono: "dato" };
  const falta = faltaMaterialDe(t, area);
  return falta ? { texto: falta, tono: "atencion" } : null;
}

export function avanceTrabajo(t: TrabajoDia, futuro: boolean) {
  if (!t.habilitaciones.length && num(t.kg_falta) <= 0) return `Terminado: ${kgTexto(t.kg_hechos)} kg`;
  return futuro ? `${kgTexto(t.kg_carga)} kg por hacer` : `Hecho ${kgTexto(t.kg_hechos)} de ${kgTexto(t.kg_carga)} kg`;
}

export function vieneTexto(t: TrabajoDia) {
  if (num(t.kg_viene) <= 0) return "";
  return num(t.kg_viene) >= num(t.kg_carga) ? "viene del día anterior" : `${kgTexto(t.kg_viene)} kg vienen del día anterior`;
}

const cuantos = (n: number) => `${n} ${n === 1 ? "trabajo" : "trabajos"}`;
const suma = (trabajos: TrabajoDia[], campo: "kg_carga" | "kg_hechos") => trabajos.reduce((s, t) => s + num(t[campo]), 0);

export interface EstadoTarjeta {
  label: string;
  tono: "en_curso" | "pendiente" | "finalizado" | "neutral" | "parada";
  nota: string;
}

/** Estado de una máquina en el día elegido y, si hace falta, la frase que lo explica. */
export function estadoMaquina(m: MaquinaDia, d: DetalleDia, fecha: string, hoy: string): EstadoTarjeta {
  const porHacer = abiertos(m);
  if (fecha < hoy) {
    if (!m.trabajos.length) return { label: "Sin trabajos", tono: "neutral", nota: "" };
    const hecho = `Hecho ${kgTotal(suma(m.trabajos, "kg_hechos"))} de ${kgTotal(suma(m.trabajos, "kg_carga"))} kg`;
    return { label: hecho, tono: porHacer.length ? "pendiente" : "finalizado", nota: "" };
  }
  const ajeno = m.ajeno
    ? `Está haciendo ${m.ajeno.numero}, ${m.ajeno.equipo ? `que en el plan era de ${m.ajeno.equipo}` : "que no estaba puesto para hoy"}.`
    : "";
  if (m.estado === "trabajando") return { label: "Trabajando", tono: "finalizado", nota: ajeno };
  if (m.estado === "detenida") {
    return { label: "Detenida", tono: "parada", nota: [ajeno, m.parada && `Motivo: ${m.parada}.`].filter(Boolean).join(" ") };
  }
  if (m.equipo.estado !== "operativo") return { label: "Fuera de servicio", tono: "neutral", nota: "" };
  if (m.estado === "espera_material") return { label: "Esperando", tono: "pendiente", nota: "" };
  if (m.estado === "por_empezar") return { label: "Por empezar", tono: "en_curso", nota: "" };
  if (porHacer.length && m.estado === null) return { label: cuantos(porHacer.length), tono: "en_curso", nota: "" };

  const propuesta = d.falta_poner.find(t => t.orden_produccion.id === m.propuesta);
  const nota = propuesta ? `El plan tiene ${propuesta.orden_produccion.numero} para esta máquina.`
    : porHacer.length || d.bloqueo || d.falta_poner.some(t => t.equipo.id === m.equipo.id) ? ""
      : m.en_plan ? "Ya no le queda nada en el plan." : "No está en el plan de esta semana.";
  return { label: m.trabajos.length && !porHacer.length ? "Terminó lo de hoy" : "Sin trabajo", tono: "neutral", nota };
}

export type AccionSiguiente = "poner" | "plan" | "hoy" | "ejecucion" | "planta";

/** Qué sigue: la frase principal de la pantalla y su único botón. */
export function queSigue(datos: TrabajosDia, area: ResumenAreaDia, puede: boolean): {
  titulo: string; detalle: string; accion: AccionSiguiente; boton: string;
} {
  const { jornada, hoy, detalle: d } = datos;
  const pasado = jornada < hoy;
  const volver = { accion: "hoy", boton: "Volver a hoy" } as const;
  const planta = { accion: "planta", boton: "Abrir Pantalla de planta" } as const;
  if (!d) {
    if (pasado) return { titulo: `${area.nombre} no tuvo plan esa semana`, detalle: "", ...volver };
    return {
      titulo: `Falta publicar el plan de ${area.nombre}`,
      detalle: area.plan === "borrador" ? "Está en borrador. Los trabajos del día salen del plan publicado." : "Los trabajos del día salen del plan de la semana.",
      accion: "plan", boton: "Ir a Plan semanal",
    };
  }
  const carga = num(area.kg_carga);
  const hecho = num(area.kg_hechos);
  if (pasado) {
    if (!area.trabajos) return { titulo: "Ese día no hubo trabajos", detalle: "", ...volver };
    const falto = carga - hecho;
    return {
      titulo: `Se hicieron ${kgTotal(hecho)} de ${kgTotal(carga)} kg`,
      detalle: falto >= 0.5
        ? `Faltaron ${kgTotal(falto)} kg${indiceDia(jornada) < 6 ? ", que pasaron solos al día siguiente" : ""}.`
        : "Se terminó todo lo del día.",
      ...volver,
    };
  }
  const dia = enDia(jornada, hoy);
  const libres = d.maquinas.filter(m => m.propuesta !== null).map(m => m.equipo.codigo);
  if (libres.length) {
    const una = libres.length === 1;
    return {
      titulo: una ? `${libres[0]} no tiene trabajo para ${dia}` : `${libres.length} máquinas no tienen trabajo para ${dia}`,
      detalle: una ? "El plan de la semana sí tiene." : `El plan de la semana sí tiene para ${lista(libres)}.`,
      ...(puede ? { accion: "poner", boton: una ? "Darle trabajo" : "Darles trabajo" } as const : planta),
    };
  }
  if (!d.maquinas.some(m => abiertos(m).length)) {
    if (d.bloqueo) return { titulo: "El plan de esta semana ya está cerrado", detalle: "", accion: "plan", boton: "Ir a Plan semanal" };
    if (d.falta_poner.length) return { titulo: `Falta poner los trabajos para ${dia}`, detalle: "Elígelos en «Del plan, falta poner».", ...planta };
    return { titulo: `No queda nada por hacer ${dia}`, detalle: "Todo lo del plan de la semana ya está hecho.", accion: "plan", boton: "Ir a Plan semanal" };
  }
  const frenados = jornada === hoy ? d.maquinas.flatMap(m => {
    if (m.estado === "detenida") {
      const parado = m.ajeno?.numero ?? m.trabajos.find(t => t.en_marcha)?.orden_produccion.numero;
      return parado ? [`${parado} en ${m.equipo.codigo}`] : [];
    }
    return m.trabajos.filter(t => faltaMaterialDe(t, d.area.nombre)).map(t => `${t.orden_produccion.numero} en ${m.equipo.codigo}`);
  }) : [];
  if (frenados.length) {
    return {
      titulo: "Hoy ya está todo repartido",
      detalle: `${frenados.length === 1 ? "1 trabajo está frenado" : `${frenados.length} trabajos están frenados`}: ${lista(frenados)}.`,
      accion: "ejecucion", boton: "Ver en Ejecución",
    };
  }
  return {
    titulo: jornada === hoy ? "Hoy ya está todo repartido" : `${mayuscula(dia)} ya está repartido`,
    detalle: d.falta_poner.length
      ? `Del plan ${d.falta_poner.length === 1 ? "queda 1 trabajo" : `quedan ${d.falta_poner.length} trabajos`} por poner, para cuando sus máquinas se desocupen.`
      : "Todo lo del plan de la semana ya está puesto.",
    ...planta,
  };
}

const porcentaje = (r: ResumenAreaDia) => (num(r.kg_carga) > 0 ? (num(r.kg_hechos) / num(r.kg_carga)) * 100 : null);
const sinPlan = (r: ResumenAreaDia) => r.plan === null || r.plan === "borrador";

/** Resumen de un área: `corto` va en su botón; el resto, en «Todas». */
export function resumenArea(r: ResumenAreaDia, pasado: boolean) {
  const avance = porcentaje(r);
  if (sinPlan(r)) return { corto: "Sin plan", avance: null, titulo: "Sin plan publicado", detalle: pasado ? "" : "Falta publicar su plan de la semana." };
  const libres = r.maquinas_libres;
  return {
    corto: avance === null ? "Sin trabajos" : `${Math.floor(avance)}% hecho`,
    avance,
    titulo: avance === null ? "Sin trabajos" : `Hecho ${kgTotal(r.kg_hechos)} de ${kgTotal(r.kg_carga)} kg`,
    detalle: libres ? (libres === 1 ? "1 máquina sin trabajo" : `${libres} máquinas sin trabajo`)
      : r.trabajos ? (pasado ? cuantos(r.trabajos) : "Todo repartido") : "",
  };
}
