import { useQuery } from "@tanstack/react-query";

import { api } from "@/api/api.config";
import type { Respuesta } from "../ejecucion/ejecucion.types";
import type {
  Comprobante, DatosEntrega, DatosMermaDePaso, DatosNota, Entregas, FiltroKardexArea, FiltroMovimientos, KardexArea, KardexId, Movimientos, NepaPendientes, NotaNepa, Notas,
} from "./wip.types";

const BASE = "/produccion/wip/";
type FiltroNotas = Omit<FiltroMovimientos, "tipo">;

export const wipApi = {
  entregas: () => api.get<Entregas>(BASE),
  comprobante: (id: number) => api.get<Comprobante>(`${BASE}${id}/`),
  nepa: () => api.get<NepaPendientes>(`${BASE}nepa/`),
  movimientos: (filtro: FiltroMovimientos) => api.get<Movimientos>(`${BASE}movimientos/`, { params: { ...filtro } }),
  notas: (filtro: FiltroNotas) => api.get<Notas>(`${BASE}notas/`, { params: { ...filtro } }),
  nota: (id: number) => api.get<NotaNepa>(`${BASE}notas/${id}/`),
  kardex: (orden: number) => api.get<KardexId>(`${BASE}kardex/${orden}/`),
  kardexArea: (filtro: FiltroKardexArea) => api.get<KardexArea>(`${BASE}kardex-area/`, { params: { ...filtro } }),

  entregar: (datos: DatosEntrega) => api.post<Respuesta>(`${BASE}entregar/`, datos),
  mermaDePaso: (datos: DatosMermaDePaso) => api.post<Respuesta>(`${BASE}merma-de-paso/`, datos),
  /** `bobinas`: las que llegaron, si faltó alguna. */
  recibir: (id: number, kg: string, motivo: string, bobinas?: number[]) => api.post<Respuesta>(`${BASE}${id}/recibir/`, { kg, motivo, ...(bobinas && { bobinas }) }),
  devolver: (id: number, motivo: string) => api.post<Respuesta>(`${BASE}${id}/devolver/`, { motivo }),
  emitirNota: (datos: DatosNota) => api.post<Respuesta>(`${BASE}notas/`, datos),
  recibirNota: (id: number, recibio: string) => api.post<Respuesta>(`${BASE}notas/${id}/recibir/`, { recibio }),
  noRecibirNota: (id: number, motivo: string) => api.post<Respuesta>(`${BASE}notas/${id}/no-recibir/`, { motivo }),
  aclarar: (id: number, resultado: "retornada" | "baja", nota: string) => api.post<Respuesta>(`${BASE}${id}/aclarar/`, { resultado, nota }),
};

// Bajo «produccion»: useAccionEjecucion refresca a la vez WIP y Ejecución.
const KEY = ["produccion", "wip"] as const;

export const useEntregas = (enabled = true) => useQuery({ queryKey: [...KEY, "entregas"], queryFn: wipApi.entregas, refetchInterval: 30_000, enabled });
export const useComprobante = (id: number | null) =>
  useQuery({ queryKey: [...KEY, "comprobante", id], queryFn: () => wipApi.comprobante(id!), enabled: id !== null });
export const useNepa = () => useQuery({ queryKey: [...KEY, "nepa"], queryFn: wipApi.nepa, refetchInterval: 30_000 });
export const useNotas = (filtro: FiltroNotas) =>
  useQuery({ queryKey: [...KEY, "notas", filtro], queryFn: () => wipApi.notas(filtro), placeholderData: previo => previo });
export const useNota = (id: number | null) =>
  useQuery({ queryKey: [...KEY, "nota", id], queryFn: () => wipApi.nota(id!), enabled: id !== null });
export const useMovimientos = (filtro: FiltroMovimientos) =>
  useQuery({ queryKey: [...KEY, "movimientos", filtro], queryFn: () => wipApi.movimientos(filtro), placeholderData: previo => previo });
export const useKardexId = (orden: number | null) =>
  useQuery({ queryKey: [...KEY, "kardex", orden], queryFn: () => wipApi.kardex(orden!), enabled: orden !== null });
export const useKardexArea = (filtro: FiltroKardexArea) =>
  useQuery({ queryKey: [...KEY, "kardex-area", filtro], queryFn: () => wipApi.kardexArea(filtro), placeholderData: previo => previo });
