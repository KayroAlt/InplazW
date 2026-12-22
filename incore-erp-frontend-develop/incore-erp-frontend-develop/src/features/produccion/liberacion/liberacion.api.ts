import { useQuery } from "@tanstack/react-query";

import { api } from "@/api/api.config";
import type { Respuesta } from "../ejecucion/ejecucion.types";
import type { DatosHomologacion, LiberacionListado } from "./liberacion.types";

const ORDENES = "/produccion/ordenes-produccion/";

export const liberacionApi = {
  listar: () => api.get<LiberacionListado>("/produccion/liberacion/"),
  revisar: (ordenId: number, decision: "aceptar" | "rechazar", observaciones = "") =>
    api.post<Respuesta>(`${ORDENES}${ordenId}/revisar-comercialmente/`, { decision, observaciones }),
  reenviar: (ordenId: number) => api.post<Respuesta>(`${ORDENES}${ordenId}/reenviar-revision-comercial/`, {}),
  homologar: (ordenId: number, datos: DatosHomologacion) =>
    api.post<Respuesta>(`${ORDENES}${ordenId}/homologar/`, datos),
};

// Bajo ["produccion"]: useAccionEjecucion la refresca junto con Ejecución y Pedidos e IDs.
export function useLiberacion() {
  return useQuery({ queryKey: ["produccion", "liberacion"], queryFn: liberacionApi.listar, refetchInterval: 30_000 });
}
