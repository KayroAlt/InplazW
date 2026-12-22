import { normalizar } from "../programacion/programacion.model";
import type { IdEjecucion, PasoId } from "./ejecucion.types";

export const PASOS: Array<{ paso: PasoId; label: string }> = [
  { paso: "crear_ruta", label: "Sin ruta" },
  { paso: "aprobar", label: "Por aprobar" },
  { paso: "iniciar", label: "Por iniciar" },
  { paso: "producir", label: "En producción" },
  { paso: "calidad", label: "Calidad final" },
  { paso: "entregar", label: "Por entregar" },
  { paso: "recibir", label: "Por recibir" },
  { paso: "completada", label: "Completados" },
];

export const TONO_PASO: Record<PasoId, string> = {
  crear_ruta: "neutral",
  aprobar: "pendiente",
  iniciar: "pendiente",
  producir: "en_curso",
  calidad: "pendiente",
  entregar: "pendiente",
  recibir: "pendiente",
  completada: "finalizado",
};

export const CLASIFICACIONES_MERMA = [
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

export function etapaDe(id: IdEjecucion) {
  return id.operaciones.find(o => o.id === id.operacion_actual) ?? null;
}

export function filtrarIds(ids: IdEjecucion[], paso: PasoId | null, busqueda: string) {
  const q = normalizar(busqueda);
  return ids.filter(id => {
    if (paso ? id.paso !== paso : id.paso === "completada") return false;
    if (!q) return true;
    const texto = [id.orden_produccion.numero, id.pedido?.numero, id.pedido?.cliente, id.producto?.nombre, etapaDe(id)?.equipo.codigo];
    return normalizar(texto.filter(Boolean).join(" ")).includes(q);
  });
}

export function fechaHora(iso: string | null) {
  return iso ? new Date(iso).toLocaleString("es-BO", { timeZone: "America/La_Paz", dateStyle: "short", timeStyle: "short" }) : "—";
}
