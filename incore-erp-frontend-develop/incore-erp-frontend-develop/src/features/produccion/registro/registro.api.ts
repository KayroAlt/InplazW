import { useQuery } from "@tanstack/react-query";

import { api } from "@/api/api.config";
import type { Respuesta } from "../ejecucion/ejecucion.types";
import type { DatosBobina, DatosCorte, DatosInsumo, DatosPieza, Hoja } from "./registro.types";

export type TipoRenglon = "piezas" | "bobinas" | "cortes" | "desperdicios";

const url = (etapa: number, accion = "") => `/produccion/registro/${etapa}/${accion}`;

export const registroApi = {
  hoja: (etapa: number) => api.get<Hoja>(url(etapa)),
  pieza: (etapa: number, datos: DatosPieza) => api.post<Respuesta>(url(etapa, "piezas/"), datos),
  bobina: (etapa: number, datos: DatosBobina) => api.post<Respuesta>(url(etapa, "bobinas/"), datos),
  corte: (etapa: number, datos: DatosCorte) => api.post<Respuesta>(url(etapa, "cortes/"), datos),
  anular: (etapa: number, tipo: TipoRenglon, id: number, motivo: string) =>
    api.post<Respuesta>(url(etapa, `${tipo}/${id}/anular/`), { motivo }),
  insumo: (etapa: number, datos: DatosInsumo) => api.post<Respuesta>(url(etapa, "insumos/"), datos),
  detener: (etapa: number, motivo: string) => api.post<Respuesta>(url(etapa, "detener/"), { motivo }),
  reanudar: (etapa: number) => api.post<Respuesta>(url(etapa, "reanudar/"), {}),
};

/** Las acciones se envían con `useAccionEjecucion`, que refresca toda la producción. */
export function useHoja(etapa: number) {
  return useQuery({ queryKey: ["produccion", "registro", etapa], queryFn: () => registroApi.hoja(etapa), refetchInterval: 30_000 });
}
