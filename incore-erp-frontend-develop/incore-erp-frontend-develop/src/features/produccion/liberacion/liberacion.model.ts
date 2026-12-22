import { normalizar } from "../programacion/programacion.model";
import type { LiberacionListado, OrdenLiberacion, PasoOrden } from "./liberacion.types";

export const PASOS_ORDEN: Array<{ paso: PasoOrden; label: string }> = [
  { paso: "aceptar", label: "Por aceptar" },
  { paso: "rechazada", label: "Rechazadas" },
  { paso: "homologar", label: "Por homologar" },
  { paso: "no_homologado", label: "Homologación rechazada" },
  { paso: "lista", label: "Listas" },
];

export const TONO_ORDEN: Record<PasoOrden, string> = {
  aceptar: "pendiente",
  rechazada: "rechazado",
  homologar: "pendiente",
  no_homologado: "rechazado",
  lista: "finalizado",
};

export function rolLiberacion(d: LiberacionListado | undefined) {
  const roles = [d?.puede_aceptar && "Comercial", d?.puede_homologar && "Almacenes", d?.puede_reenviar && "Jefatura de Producción"];
  return roles.filter(Boolean).join(" · ") || "Consulta";
}

/** Sin paso elegido se muestra todo lo que aún no está listo para producir. */
export function filtrarOrdenes(ordenes: OrdenLiberacion[], paso: PasoOrden | null, busqueda: string) {
  const q = normalizar(busqueda);
  return ordenes.filter(o => {
    if (paso ? o.paso !== paso : o.paso === "lista") return false;
    if (!q) return true;
    const texto = [
      o.orden_produccion.numero, o.pedido?.numero, o.pedido?.cliente, o.producto?.nombre,
      o.homologacion?.producto.codigo, o.homologacion?.numero, o.lote,
    ];
    return normalizar(texto.filter(Boolean).join(" ")).includes(q);
  });
}
