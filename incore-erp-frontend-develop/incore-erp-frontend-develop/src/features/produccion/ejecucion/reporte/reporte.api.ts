import { useQuery } from "@tanstack/react-query";

import { api } from "@/api/api.config";
import type { ReporteId } from "./reporte.types";

// Bajo «produccion»: cualquier acción de Ejecución, WIP o Anotar producción lo refresca.
export const useReporte = (id: number) =>
  useQuery({ queryKey: ["produccion", "reporte", id], queryFn: () => api.get<ReporteId>(`/produccion/ejecucion/${id}/reporte/`), refetchInterval: 60_000 });
