import { useQuery } from "@tanstack/react-query";

import { api } from "@/api/api.config";
import type { Respuesta } from "../ejecucion/ejecucion.types";
import type { DatosEntrega, Entregas, FiltroMovimientos, KardexId, Movimientos } from "./wip.types";

const BASE = "/produccion/wip/";

export const wipApi = {
  entregas: () => api.get<Entregas>(BASE),
  movimientos: (filtro: FiltroMovimientos) => api.get<Movimientos>(`${BASE}movimientos/`, { params: { ...filtro } }),
  kardex: (orden: number) => api.get<KardexId>(`${BASE}kardex/${orden}/`),

  entregar: (datos: DatosEntrega) => api.post<Respuesta>(`${BASE}entregar/`, datos),
  recibir: (id: number, kg: string, motivo: string) => api.post<Respuesta>(`${BASE}${id}/recibir/`, { kg, motivo }),
  devolver: (id: number, motivo: string) => api.post<Respuesta>(`${BASE}${id}/devolver/`, { motivo }),
};

// Bajo «produccion»: useAccionEjecucion refresca a la vez WIP y Ejecución.
const KEY = ["produccion", "wip"] as const;

export const useEntregas = () => useQuery({ queryKey: [...KEY, "entregas"], queryFn: wipApi.entregas, refetchInterval: 30_000 });
export const useMovimientos = (filtro: FiltroMovimientos) =>
  useQuery({ queryKey: [...KEY, "movimientos", filtro], queryFn: () => wipApi.movimientos(filtro), placeholderData: previo => previo });
export const useKardexId = (orden: number | null) =>
  useQuery({ queryKey: [...KEY, "kardex", orden], queryFn: () => wipApi.kardex(orden!), enabled: orden !== null });
