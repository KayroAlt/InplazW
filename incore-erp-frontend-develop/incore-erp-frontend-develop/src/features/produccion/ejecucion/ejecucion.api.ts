import { api } from "@/api/api.config";
import type {
  EjecucionListado,
  IdEjecucionDetalle,
  RegistroMerma,
  RegistroProduccion,
  Respuesta,
  ResultadoCalidad,
} from "./ejecucion.types";

const ORDENES = "/produccion/ordenes-produccion/";
const OPERACIONES = "/produccion/producciones-operaciones/";

export const ejecucionApi = {
  listar: () => api.get<EjecucionListado>("/produccion/ejecucion/"),
  detalle: (id: number) => api.get<IdEjecucionDetalle>(`/produccion/ejecucion/${id}/`),

  crearRuta: (ordenId: number) => api.post<Respuesta>(`${ORDENES}${ordenId}/crear-ruta/`, {}),
  aprobarRuta: (ordenId: number) => api.post<Respuesta>(`${ORDENES}${ordenId}/aprobar_jefe/`, {}),
  cambiarMaquina: (operacionId: number, equipoId: number) =>
    api.post<Respuesta>(`${OPERACIONES}${operacionId}/modificar_maquina/`, { equipo_id: equipoId }),

  iniciar: (operacionId: number) => api.post<Respuesta>(`${OPERACIONES}${operacionId}/iniciar/`, {}),
  registrarProduccion: (operacionId: number, datos: RegistroProduccion) =>
    api.post<Respuesta>(`${OPERACIONES}${operacionId}/registrar-produccion/`, datos),
  registrarMerma: (operacionId: number, datos: RegistroMerma) =>
    api.post<Respuesta>(`${OPERACIONES}${operacionId}/registrar-merma/`, datos),
  finalizar: (operacionId: number, motivo: string) =>
    api.post<Respuesta>(`${OPERACIONES}${operacionId}/finalizar/`, { motivo }),
  calidadFinal: (operacionId: number, datos: { resultado: ResultadoCalidad; observaciones: string }) =>
    api.post<Respuesta>(`${OPERACIONES}${operacionId}/calidad-final/`, datos),
  reabrir: (operacionId: number, motivo: string) =>
    api.post<Respuesta>(`${OPERACIONES}${operacionId}/reabrir/`, { motivo }),
};
