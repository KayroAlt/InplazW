import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api } from "@/api/api.config";
import type {
  Devolucion, Distribucion, Entrega, FichaMateria, FiltroKardex, Kardex, MateriaPrima, MaterialGeneral, Mezcla, MezclaEntrada, MovimientoMateria,
  Necesidades, OrdenPreparada, Permisos, PoliticaCosto, ResultadoImportacion,
} from "./materiales.types";

const BASE = "/inventario/mezclado/";

const formularioExcel = (archivo: File, simular: boolean) => {
  const datos = new FormData();
  datos.append("archivo", archivo);
  datos.append("simular", String(simular));
  return datos;
};

export const materialesApi = {
  materias: () => api.get<Permisos & { materias_primas: MateriaPrima[] }>(`${BASE}materias-primas/`),
  crearMateria: (ficha: FichaMateria) => api.post<MateriaPrima>(`${BASE}materias-primas/`, ficha),
  editarMateria: (id: number, ficha: FichaMateria) => api.patch<MateriaPrima>(`${BASE}materias-primas/${id}/`, ficha),
  cambiarCosto: (id: number, costo_kg: string | null) =>
    api.post<MateriaPrima & { ordenes_completadas: number }>(`${BASE}materias-primas/${id}/costo/`, { costo_kg }),
  importar: (archivo: File, simular: boolean) =>
    api.post<ResultadoImportacion>(`${BASE}materias-primas/importar/`, formularioExcel(archivo, simular)),

  ingresarMateria: (id: number, kg: string, costo_kg: string | null, observaciones: string) =>
    api.post<MateriaPrima>(`${BASE}materias-primas/${id}/ingreso/`, { kg, costo_kg, observaciones }),
  contarMateria: (id: number, kg_contados: string, motivo: string) =>
    api.post<MateriaPrima>(`${BASE}materias-primas/${id}/conteo/`, { kg_contados, motivo }),
  movimientosMateria: (id: number) =>
    api.get<{ total: number; movimientos: MovimientoMateria[] }>(`${BASE}materias-primas/${id}/movimientos/`),

  mezclas: () => api.get<Permisos & { generales: MaterialGeneral[]; mezclas: Mezcla[] }>(`${BASE}mezclas/`),
  renombrarGeneral: (id: number, nombre: string) => api.patch<MaterialGeneral>(`${BASE}generales/${id}/`, { nombre }),
  cambiarPolitica: (id: number, politica_costo: PoliticaCosto) =>
    api.post<MaterialGeneral>(`${BASE}generales/${id}/politica/`, { politica_costo }),
  crearMezcla: (datos: MezclaEntrada) => api.post<Mezcla>(`${BASE}mezclas/`, datos),
  editarMezcla: (id: number, datos: Partial<MezclaEntrada>) => api.patch<Mezcla>(`${BASE}mezclas/${id}/`, datos),

  necesidades: (fecha: string) => api.get<Necesidades>(`${BASE}necesidades/`, { params: fecha ? { fecha } : {} }),
  asignar: (orden_produccion: number, mezcla: number) =>
    api.post<{ mensaje: string }>(`${BASE}necesidades/asignar/`, { orden_produccion, mezcla }),

  ordenes: () => api.get<Permisos & { capacidad_kg: string; ordenes: OrdenPreparada[] }>(`${BASE}ordenes/`),
  crearOrdenes: (fecha: string, lineas: Array<{ mezcla: number; kg: string }>) =>
    api.post<{ ordenes: OrdenPreparada[] }>(`${BASE}ordenes/`, { fecha, lineas }),
  anularOrden: (id: number, motivo: string) => api.post<OrdenPreparada>(`${BASE}ordenes/${id}/anular/`, { motivo }),
  alistar: (preparada: number, material: number, listo: boolean) =>
    api.post<OrdenPreparada>(`${BASE}preparadas/${preparada}/alistar/`, { material, listo }),
  finalizar: (preparada: number, kg_reales: string, observaciones: string) =>
    api.post<OrdenPreparada>(`${BASE}preparadas/${preparada}/finalizar/`, { kg_reales, observaciones }),
  corregirPeso: (preparada: number, kg_reales: string, motivo: string) =>
    api.post<OrdenPreparada>(`${BASE}preparadas/${preparada}/corregir-peso/`, { kg_reales, motivo }),

  kardex: (filtro: FiltroKardex) => api.get<Kardex>(`${BASE}kardex/`, { params: { ...filtro } }),
  salida: (orden_produccion: number, kg: string, observaciones: string) =>
    api.post<{ mensaje: string }>(`${BASE}kardex/salida/`, { orden_produccion, kg, observaciones }),
  anularSalida: (id: number, motivo: string) => api.post<{ mensaje: string }>(`${BASE}kardex/${id}/anular/`, { motivo }),

  distribucion: () => api.get<Distribucion>(`${BASE}distribucion/`),
  recibirEntrega: (id: number, kg_recibidos: string, motivo: string) =>
    api.post<Entrega>(`${BASE}distribucion/${id}/recibir/`, { kg_recibidos, motivo }),
  devolver: (orden_produccion: number, kg: string, motivo: string) =>
    api.post<Devolucion>(`${BASE}devoluciones/`, { orden_produccion, kg, motivo }),
  recibirDevolucion: (id: number, kg_recibidos: string, motivo: string) =>
    api.post<Devolucion>(`${BASE}devoluciones/${id}/recibir/`, { kg_recibidos, motivo }),
  anularDevolucion: (id: number, motivo: string) => api.post<Devolucion>(`${BASE}devoluciones/${id}/anular/`, { motivo }),
};

const KEY = ["produccion", "materiales"] as const;

export const useMaterias = () => useQuery({ queryKey: [...KEY, "materias"], queryFn: materialesApi.materias });
export const useMovimientosMateria = (id: number) =>
  useQuery({ queryKey: [...KEY, "movimientos", id], queryFn: () => materialesApi.movimientosMateria(id) });
export const useMezclas = () => useQuery({ queryKey: [...KEY, "mezclas"], queryFn: materialesApi.mezclas });
export const useNecesidades = (fecha = "") =>
  useQuery({ queryKey: [...KEY, "necesidades", fecha], queryFn: () => materialesApi.necesidades(fecha), refetchInterval: 60_000 });
export const useOrdenes = () => useQuery({ queryKey: [...KEY, "ordenes"], queryFn: materialesApi.ordenes, refetchInterval: 30_000 });
export const useDistribucion = () =>
  useQuery({ queryKey: [...KEY, "distribucion"], queryFn: materialesApi.distribucion, refetchInterval: 30_000 });
export const useKardex = (filtro: FiltroKardex) =>
  useQuery({ queryKey: [...KEY, "kardex", filtro], queryFn: () => materialesApi.kardex(filtro), placeholderData: previo => previo });

/**
 * Ejecuta un cambio y refresca todas las pantallas de producción: recibir la mezcla destraba Trabajos del día,
 * Ejecución y Anotar producción. También si falla: otro usuario pudo adelantarse.
 */
export function useAccion() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (accion: () => Promise<unknown>) => accion(),
    onSettled: () => qc.invalidateQueries({ queryKey: ["produccion"] }),
  });
}
