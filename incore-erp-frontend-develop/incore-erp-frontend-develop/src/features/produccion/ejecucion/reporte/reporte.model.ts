/** Lo que dice el reporte de producción, igual en pantalla y en papel. */
import { fmt, num, parseIso } from "../../programacion/programacion.model";
import { DESPERDICIO, fecha, hora } from "../../registro/registro.model";
import { mismaArea } from "../../wip/wip.model";
import type { AreaReporte, Parada, Renglon, ReporteId, TipoDesperdicio } from "./reporte.types";

const DIAS = ["dom", "lun", "mar", "mié", "jue", "vie", "sáb"];

/** Kg con dos decimales, para que las columnas se puedan sumar a mano. */
export const kg = (n: string | null) => (n === null ? "sin peso" : fmt(n, 2));

/** «sáb 26/12» */
export function dia(iso: string): string {
  const d = parseIso(iso);
  return `${DIAS[d.getDay()]} ${iso.slice(8, 10)}/${iso.slice(5, 7)}`;
}
/** «26/12 07:10» */
export const momento = (iso: string) => `${fecha(iso)} ${hora(iso)}`;

export const nombreBultos = (area: Pick<AreaReporte, "clave">) => (area.clave === "confeccion" ? "Paquetes" : "Bobinas");

export function trabajo(area: AreaReporte): { nombre: string; valor: string } {
  if (!area.iniciada_en) return { nombre: "Empezó", valor: "Todavía no" };
  return area.finalizada_en
    ? { nombre: "Trabajó", valor: `${momento(area.iniciada_en)} a ${momento(area.finalizada_en)}` }
    : { nombre: "Empezó", valor: momento(area.iniciada_en) };
}

export function estadoArea(area: AreaReporte): { texto: string; tono: string } {
  if (area.estado === "completada") return { texto: "Terminada", tono: "finalizado" };
  if (area.detenida) return { texto: "Detenida", tono: "pendiente" };
  return area.estado === "en_proceso" ? { texto: "Trabajando", tono: "en_curso" } : { texto: "Por empezar", tono: "neutral" };
}

export function duracion(minutos: number): string {
  const horas = Math.floor(minutos / 60);
  return [horas && `${horas} h`, (minutos % 60 || !horas) && `${minutos % 60} min`].filter(Boolean).join(" ");
}

export function parada(paradas: Parada[]): { total: string; motivos: string } {
  if (!paradas.length) return { total: "Sin paradas", motivos: "" };
  const abierta = paradas.some(p => p.minutos === null);
  const minutos = paradas.reduce((suma, p) => suma + (p.minutos ?? 0), 0);
  return {
    total: [(minutos > 0 || !abierta) && duracion(minutos), abierta && "detenida ahora"].filter(Boolean).join(", "),
    motivos: [...new Set(paradas.map(p => p.motivo.toLowerCase()))].join(", "),
  };
}

export function calidad(area: AreaReporte): string {
  if (!area.calidad) return area.estado === "completada" ? "Falta revisar" : "Al terminar";
  const resultado = { aprobado: "Aprobado", observado: "Observado", rechazado: "Rechazado" }[area.calidad.resultado];
  return [resultado, area.calidad.usuario].filter(Boolean).join(", ");
}

const suma = (filas: Renglon[], campo: "bultos" | "unidades") => filas.reduce((total, f) => total + num(f[campo]), 0);
export const totalBultos = (area: AreaReporte) => suma(area.produccion, "bultos");

/** Un traspaso que no va de su área a la que sigue en la ruta. */
export const fueraDeRuta = (area: AreaReporte, e: AreaReporte["traspasos"][number]) =>
  !mismaArea(e.origen, area.etapa) || !mismaArea(e.destino, area.destino);

/** Qué le queda al área. */
export function saldoArea(area: AreaReporte, sobrante: number): string {
  if (area.kg_por_entregar === null) return "Hay producción anotada sin peso, por eso no se sabe cuántos kg le quedan.";
  const listo = num(area.kg_por_entregar);
  const porTrabajar = num(area.kg_por_procesar);
  if (porTrabajar < 0) return `Se anotaron ${fmt(-porTrabajar, 2)} kg más de los que recibió. Revisa los registros o las entregas.`;
  const partes = [porTrabajar > 0 && `${fmt(porTrabajar, 2)} kg por trabajar`, listo > 0 && `${fmt(listo, 2)} kg listos para entregar`].filter(Boolean);
  const terminada = area.estado === "completada";
  const queda = partes.length ? `${terminada ? "Le quedaron" : "Todavía tiene"} ${partes.join(" y ")}.` : "No tiene nada por entregar.";
  return sobrante > 0 && terminada ? `${queda} Sobraron ${fmt(sobrante, 2)} kg de mezcla.` : queda;
}

export const sobranteDe = (r: ReporteId) => num(r.cuadre?.partes.find(p => p.clave === "sobrante")?.kg);

const nombreTipo = (t: TipoDesperdicio) => (t.tipo === "color_malo" ? "Color malo, a reciclaje" : t.nombre);

/** «Color malo, a reciclaje: 5,00 kg · Recorte: 4,00 kg». Vacío si no hubo. */
export const textoTipos = (tipos: TipoDesperdicio[]) =>
  tipos.map(t => `${nombreTipo(t)}: ${t.kg === null ? "sin peso" : `${kg(t.kg)} kg`}`).join(" · ");

export const terminado = (r: ReporteId) => r.paso === "completada";

/** Título, número grande y explicación de «Cuánto falta». */
export function avance(r: ReporteId): { titulo: string; valor: string; detalle: string; almacenes: string } {
  const almacenes = num(r.kg_almacenes);
  const recibido = almacenes > 0 ? `Almacenes recibió ${fmt(almacenes, 2)} kg.` : "Almacenes todavía no recibió nada.";
  if (r.kg_objetivo === null || r.kg_terminado === null) {
    return { titulo: "Cuánto falta", valor: "Sin peso", detalle: "El producto no tiene peso cargado, por eso no se puede calcular en kg.", almacenes: recibido };
  }
  const van = `de ${fmt(r.kg_objetivo, 2)} kg pedidos, el ${fmt(r.porcentaje, 0)}\u00a0%.`;
  return terminado(r)
    ? { titulo: "Terminado", valor: `${kg(r.kg_terminado)} kg`, detalle: `Se hicieron ${kg(r.kg_terminado)} ${van}`, almacenes: recibido }
    : { titulo: "Cuánto falta", valor: `${kg(r.kg_falta)} kg`, detalle: `Van ${kg(r.kg_terminado)} ${van}`, almacenes: recibido };
}

export function descuadre(r: ReporteId): string {
  const kilos = num(r.cuadre?.sin_cuadrar);
  if (kilos === 0) return "";
  return kilos < 0
    ? `Se anotaron ${fmt(-kilos, 2)} kg más de los que entraron. Revisa los registros o las entregas.`
    : `Faltan ubicar ${fmt(kilos, 2)} kg. Revisa los registros o las entregas.`;
}

/** Una línea por cada entrega o devolución de mezcla que llegó con menos kg. */
export const mezclaFaltante = (r: ReporteId) => (r.mezcla_faltante ?? []).map(f =>
  `${f.referencia}: faltaron ${kg(f.kg)} kg de mezcla al llegar a ${f.destino}${f.motivo ? `, ${f.motivo.toLowerCase()}` : ""}.`);

export const tituloCuadre = (r: ReporteId) =>
  (r.cuadre ? `Dónde están los ${fmt(r.cuadre.entrada, 2)} kg ${r.cuadre.es_mezcla ? "de mezcla" : "anotados"}` : "Dónde están los kg");

export const sinCuadre = (r: ReporteId) =>
  (r.areas.some(a => a.kg_producido === null) ? "Hay producción anotada sin peso, por eso no se puede repartir en kg." : "Todavía no entró material.");

/** Lo que conviene leer aparte de los números. */
export function observaciones(r: ReporteId): string[] {
  return [
    descuadre(r),
    ...mezclaFaltante(r),
    ...r.areas.flatMap(a => [
      a.maquina_programada && `${a.etapa} estaba programada en ${a.maquina_programada.codigo} y se hizo en ${a.equipo.codigo}.`,
      ...a.traspasos.filter(e => e.motivo || e.motivo_desvio).map(e => {
        const falta = e.kg_diferencia ? `llegaron ${fmt(e.kg_diferencia, 2)} kg menos, ` : e.estado === "devuelta" ? "devuelto, " : "";
        return `${e.numero}: ${falta}${(e.motivo || e.motivo_desvio).toLowerCase()}.`;
      }),
      a.paradas.length > 0 && `Paradas de ${a.etapa}: ${a.paradas.map(p => `${fecha(p.inicio)} ${p.motivo.toLowerCase()}${p.minutos === null ? ", sigue detenida" : `, ${duracion(p.minutos)}`}`).join("; ")}.`,
      ...a.notas.map(nota => `${a.etapa}: ${nota}`),
    ]),
  ].filter((t): t is string => Boolean(t));
}

export const TITULO_DESPERDICIO = DESPERDICIO.charAt(0).toUpperCase() + DESPERDICIO.slice(1);
