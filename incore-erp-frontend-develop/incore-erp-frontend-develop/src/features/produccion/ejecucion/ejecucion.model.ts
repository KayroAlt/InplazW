import { normalizar, num } from "../programacion/programacion.model";
import type { IdEjecucion, Operacion, OperacionDetalle } from "./ejecucion.types";

export type Grupo = "jefe" | "operador" | "almacenes" | "comercial" | "terminado";

/** Lo que falta en un ID o en una etapa y a quién le toca, según los permisos de cada acción. */
export interface Tarea {
  titulo: string;
  grupo: Grupo;
  quien: string;
}

/** «Pendientes» reúne todo lo que no terminó, también lo que espera a Comercial. */
export const FILTROS: Array<{ grupo: Grupo | null; label: string }> = [
  { grupo: null, label: "Pendientes" },
  { grupo: "jefe", label: "Jefe" },
  { grupo: "operador", label: "Operadores" },
  { grupo: "almacenes", label: "Almacenes" },
  { grupo: "terminado", label: "Terminados" },
];

export const TONO_GRUPO: Record<Grupo, string> = {
  jefe: "en_curso", operador: "finalizado", almacenes: "pendiente", comercial: "pendiente", terminado: "neutral",
};

const jefe = (titulo: string): Tarea => ({ titulo, grupo: "jefe", quien: "Jefe de Producción" });
const operador = (titulo: string, etapa: string): Tarea => ({ titulo, grupo: "operador", quien: `Operador de ${etapa}` });
const almacenes = (titulo: string): Tarea => ({ titulo, grupo: "almacenes", quien: "Almacenes" });

/** «le toca al Jefe de Producción», «le toca a Almacenes». */
export const leToca = (t: Tarea) => `le toca ${t.grupo === "jefe" || t.grupo === "operador" ? "al" : "a"} ${t.quien}`;

/** Lo que toca en una etapa. `bloqueo` solo cuenta mientras no empezó. */
export function tareaDeEtapa(o: Operacion, id: Pick<IdEjecucion, "bloqueo" | "revision_comercial" | "fases" | "operaciones">): Tarea {
  if (o.paso === "iniciar") {
    if (id.bloqueo) {
      return id.revision_comercial === "aceptada"
        ? almacenes("Falta homologar el producto")
        : { titulo: "Falta aceptar la orden", grupo: "comercial", quien: "Comercial" };
    }
    if (o.mezcla?.impide_iniciar) return num(o.mezcla.en_transito) > 0 ? operador("Falta recibir la mezcla", o.etapa) : jefe("Falta entregar la mezcla");
    if (o.ocupada_por) return operador(`${o.equipo.codigo} está ocupada`, o.etapa);
    return operador(`${o.etapa} puede empezar`, o.etapa);
  }
  if (o.paso === "producir") {
    if (o.detenida) return operador(`${o.etapa}: máquina parada`, o.etapa);
    return operador(completa(o, id) ? `Falta terminar ${o.etapa}` : `${o.etapa} está trabajando`, o.etapa);
  }
  if (o.paso === "calidad") {
    const resultado = o.calidad_final?.resultado;
    if (resultado === "rechazado") return jefe(`Calidad rechazó ${o.etapa}`);
    return jefe(resultado === "observado" ? `Falta volver a revisar ${o.etapa}` : `Falta revisar la calidad de ${o.etapa}`);
  }
  if (o.paso === "recibir") return operador(`Falta que ${o.etapa} reciba`, o.etapa);
  if (o.paso === "esperar") return operador(`${o.etapa} espera material`, o.etapa);
  if (o.wip.a_almacenes && !o.wip.falta_entregar && num(o.wip.en_transito) > 0) return almacenes("Falta que Almacenes reciba");
  return operador(`Falta entregar a ${o.wip.destino}`, o.etapa);
}

/** Por qué no puede empezar aunque ya tenga su material; null si su máquina está libre. */
export const faltaMaquina = (o: Pick<Operacion, "equipo" | "ocupada_por">) =>
  o.ocupada_por ? `${o.equipo.codigo} está haciendo ${o.ocupada_por}. Espera a que termine o usa otra máquina.` : null;

/** Máquina en una lista para elegir: si es la recomendada y si está ocupada. */
export function opcionMaquina(a: OperacionDetalle["alternativas"][number]) {
  const notas = [a.recomendada && "recomendada", a.ocupada_por && `ocupada con ${a.ocupada_por}`].filter(Boolean);
  return notas.length ? `${a.codigo} (${notas.join(", ")})` : a.codigo;
}

/** La etapa llegó a su objetivo y se puede terminar. */
export function completa(o: Operacion, id: Pick<IdEjecucion, "fases" | "operaciones">) {
  const fase = id.fases?.[id.operaciones.findIndex(x => x.id === o.id)];
  return o.registros > 0 && (fase?.avance ?? 0) >= 100;
}

export function tareaDe(id: IdEjecucion): Tarea {
  if (id.paso === "crear_ruta") return jefe("Falta crear la ruta");
  if (id.paso === "aprobar") return jefe("Falta aprobar la ruta");
  const etapa = etapaDe(id);
  if (id.paso === "completada" || !etapa) return { titulo: "Trabajo terminado", grupo: "terminado", quien: "Terminado" };
  return tareaDeEtapa(etapa, id);
}

export const CLASIFICACIONES_MERMA = [
  ["color_malo", "Color malo (a reciclaje)"],
  ["recorte", "Recorte"],
  ["merma_normal", "Merma normal"],
  ["merma_extraordinaria", "Merma extraordinaria"],
  ["producto_no_conforme", "Producto no conforme"],
  ["error_operativo", "Error operativo"],
  ["falla_tecnica", "Falla técnica"],
  ["defecto_materia_prima", "Defecto de materia prima"],
  ["error_procedimiento", "Error de procedimiento"],
  ["causa_externa_no_determinada", "Causa externa o no determinada"],
] as const;

/** Cantidad escrita a mano → número con dos decimales. «1.500» son mil quinientos y «25,5» lleva decimales. */
export function leerCantidad(texto: string): number | null {
  const t = texto.trim();
  const normal = /^\d{1,3}(\.\d{3})+(,\d+)?$/.test(t) ? t.replace(/\./g, "").replace(",", ".") : t.replace(",", ".");
  if (!/^\d+(\.\d+)?$/.test(normal)) return null;
  const n = Math.round(Number(normal) * 100) / 100;
  return n > 0 ? n : null;
}

/** Nombre y medida del producto. Muchos nombres ya traen la medida y no hace falta repetirla. */
export function nombreProducto(producto: IdEjecucion["producto"]) {
  if (!producto?.nombre) return producto?.medida ?? "Producto";
  const medida = producto.medida?.replace(/\.0+(?=\D|$)/g, "") ?? "";
  const comparable = (texto: string) => texto.toLowerCase().replace(/×/g, "x");
  return comparable(producto.nombre).includes(comparable(medida)) ? producto.nombre : `${producto.nombre} · ${medida}`;
}

export function etapaDe(id: IdEjecucion) {
  return id.operaciones.find(o => o.id === id.operacion_actual) ?? null;
}

export const enGrupo = (id: IdEjecucion, grupo: Grupo | null) => {
  const actual = tareaDe(id).grupo;
  return grupo === null ? actual !== "terminado" : actual === grupo;
};

export function filtrarIds(ids: IdEjecucion[], grupo: Grupo | null, busqueda: string) {
  const q = normalizar(busqueda);
  return ids.filter(id => {
    if (!enGrupo(id, grupo)) return false;
    if (!q) return true;
    const texto = [id.orden_produccion.numero, id.pedido?.numero, id.pedido?.cliente, id.producto?.nombre, id.producto?.medida, ...id.operaciones.map(o => o.equipo.codigo)];
    return normalizar(texto.filter(Boolean).join(" ")).includes(q);
  });
}

export function fechaHora(iso: string | null) {
  return iso ? new Date(iso).toLocaleString("es-BO", { timeZone: "America/La_Paz", dateStyle: "short", timeStyle: "short" }) : "—";
}
