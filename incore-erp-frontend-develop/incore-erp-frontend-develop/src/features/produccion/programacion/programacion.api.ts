import { api } from "@/api/api.config";
import type {
  AreasResponse,
  ColaParams,
  ColaTrabajo,
  DocumentoCronograma,
  EvaluacionCronograma,
  CronogramaListado,
  IdPendiente,
  LineaInput,
  PanelArea,
  Tablero,
  TableroIntegral,
  TrabajosDia,
  VersionCronograma,
} from "./programacion.types";

const BASE = "/produccion/cronogramas/";

export const programacionApi = {
  areas: () => api.get<AreasResponse>(`${BASE}areas/`),

  listar: (params: { desde?: string; hasta?: string; area?: number }) =>
    api.get<CronogramaListado[]>(BASE, { params }),

  tablero: (id: number) => api.get<Tablero>(`${BASE}${id}/tablero/`),

  integral: (semana: string) =>
    api.get<TableroIntegral>(`${BASE}tablero-integral/`, { params: { semana, incluir_borradores: 1 } }),

  pendientes: (params: { area: number; cronograma?: number; search?: string }) =>
    api.get<IdPendiente[]>(`${BASE}pendientes/`, { params }),

  historial: (id: number) => api.get<VersionCronograma[]>(`${BASE}${id}/historial/`),

  crear: (data: { area_produccion: number; fecha_inicio: string; lineas: LineaInput[]; observaciones?: string }) =>
    api.post<Tablero>(BASE, data),

  actualizar: (id: number, data: { lineas?: LineaInput[]; observaciones?: string; visto?: string }) =>
    api.patch<Tablero>(`${BASE}${id}/`, data),

  eliminar: (id: number) => api.delete<void>(`${BASE}${id}/`),

  publicar: (id: number) => api.post<Tablero>(`${BASE}${id}/publicar/`, {}),

  reprogramar: (id: number, data: { motivo: string; version: number; lineas: LineaInput[]; observaciones?: string }) =>
    api.post<Tablero>(`${BASE}${id}/reprogramar/`, data),

  siguienteCiclo: (id: number) => api.post<Tablero>(`${BASE}${id}/siguiente-ciclo/`, {}),

  documento: (id: number, version?: number | null) =>
    api.get<DocumentoCronograma>(`${BASE}${id}/documento/`, {
      params: version === null || version === undefined ? {} : { version },
    }),

  evaluacion: (id: number) => api.get<EvaluacionCronograma>(`${BASE}${id}/evaluacion/`),

  cola: (id: number, params: ColaParams) => api.get<ColaTrabajo>(`${BASE}${id}/cola/`, { params }),

  panel: (area: number) => api.get<PanelArea>(`${BASE}panel/`, { params: { area } }),

  trabajosDia: (params: { jornada?: string; area?: number }) => api.get<TrabajosDia>(`${BASE}trabajos-dia/`, { params }),

  habilitar: (id: number, data: { jornada: string; lineas: Array<{ orden_produccion: number; kg: string }> }) =>
    api.post<ColaTrabajo>(`${BASE}${id}/habilitar/`, data),

  reordenarCola: (id: number, data: { jornada: string; equipo: number; habilitaciones: number[] }) =>
    api.post<ColaTrabajo>(`${BASE}${id}/reordenar-cola/`, data),

  retirarHabilitacion: (id: number, data: { habilitaciones: number[]; motivo: string }, jornada?: string) =>
    api.post<ColaTrabajo>(`${BASE}${id}/retirar-habilitacion/`, data, { params: jornada ? { jornada } : {} }),
};
