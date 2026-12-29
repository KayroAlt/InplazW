import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api } from "@/api/api.config";
import type {
  Articulo, CantidadLinea, DevolucionTintas, FichaArticulo, LineaNueva, PedidoTintas, TintasAlmacen, TintasEtapa, TipoArticulo,
} from "./tintas.types";

const BASE = "/inventario/tintas/";

export const tintasApi = {
  almacen: () => api.get<TintasAlmacen>(BASE),
  etapa: (operacion: number) => api.get<TintasEtapa>(`${BASE}etapa/${operacion}/`),

  crearArticulo: (tipo: TipoArticulo, ficha: FichaArticulo, saldo: string) => api.post<Articulo>(`${BASE}articulos/`, { tipo, ...ficha, saldo }),
  editarArticulo: (clave: string, ficha: FichaArticulo) => api.patch<Articulo>(`${BASE}articulos/${clave}/`, ficha),
  ingresar: (clave: string, cantidad: string, observaciones: string) =>
    api.post<Articulo>(`${BASE}articulos/${clave}/ingreso/`, { cantidad, observaciones }),
  ajustar: (clave: string, contado: string, motivo: string) => api.post<Articulo>(`${BASE}articulos/${clave}/ajuste/`, { contado, motivo }),

  pedir: (operacion: number, lineas: LineaNueva[], observaciones: string) =>
    api.post<PedidoTintas>(`${BASE}pedidos/`, { operacion, lineas, observaciones }),
  entregar: (id: number, lineas: CantidadLinea[], motivo: string) => api.post<PedidoTintas>(`${BASE}pedidos/${id}/entregar/`, { lineas, motivo }),
  /** `incluidas`: líneas que ya estaban contadas en el peso inicial de su cámara. */
  recibir: (id: number, lineas: CantidadLinea[], motivo: string, incluidas: number[] = []) =>
    api.post<PedidoTintas>(`${BASE}pedidos/${id}/recibir/`, { lineas, motivo, ...(incluidas.length > 0 && { incluidas }) }),
  anular: (id: number, motivo: string) => api.post<PedidoTintas>(`${BASE}pedidos/${id}/anular/`, { motivo }),
  anularEntrega: (id: number, motivo: string) => api.post<PedidoTintas>(`${BASE}pedidos/${id}/anular-entrega/`, { motivo }),

  devolver: (operacion: number, articulo: string, cantidad: string, motivo: string) =>
    api.post<DevolucionTintas>(`${BASE}devoluciones/`, { operacion, articulo, cantidad, motivo }),
  recibirDevolucion: (id: number, recibida: string, motivo: string) =>
    api.post<DevolucionTintas>(`${BASE}devoluciones/${id}/recibir/`, { recibida, motivo }),
  anularDevolucion: (id: number, motivo: string) => api.post<DevolucionTintas>(`${BASE}devoluciones/${id}/anular/`, { motivo }),
};

const KEY = ["produccion", "tintas"] as const;

export const useTintasAlmacen = () => useQuery({ queryKey: [...KEY, "almacen"], queryFn: tintasApi.almacen, refetchInterval: 30_000 });
export const useTintasEtapa = (operacion: number) =>
  useQuery({ queryKey: [...KEY, "etapa", operacion], queryFn: () => tintasApi.etapa(operacion), refetchInterval: 30_000 });

/** Refresca todas las pantallas de producción: recibir completa las cámaras del operador y mueve materias primas. */
export function useAccionTintas() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (accion: () => Promise<unknown>) => accion(),
    onSettled: () => qc.invalidateQueries({ queryKey: ["produccion"] }),
  });
}
