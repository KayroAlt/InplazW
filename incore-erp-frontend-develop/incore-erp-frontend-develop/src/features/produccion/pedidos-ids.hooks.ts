import { useQuery } from "@tanstack/react-query";
import { pedidosIdsApi } from "./pedidos-ids.api";
import type { PedidoIdsCarteraParams, PedidoIdsParams } from "./pedidos-ids.types";

export const pedidosIdsQueryKey = (params: PedidoIdsParams) => ["produccion", "pedidos-ids", params] as const;
export const pedidosIdsCarteraQueryKey = (params: PedidoIdsCarteraParams) => ["produccion", "pedidos-ids", "cartera-completa", params] as const;

export function useCarteraPedidosIds(params: PedidoIdsParams) {
  return useQuery({
    queryKey: pedidosIdsQueryKey(params),
    queryFn: () => pedidosIdsApi.obtenerCartera(params),
    refetchInterval: 30_000,
  });
}

/** Cartera completa para la vista «Pedidos e IDs» (filtros y KPIs en cliente). */
export function useCarteraPedidosIdsCompleta(params: PedidoIdsCarteraParams) {
  return useQuery({
    queryKey: pedidosIdsCarteraQueryKey(params),
    queryFn: () => pedidosIdsApi.obtenerCarteraCompleta(params),
    refetchInterval: 30_000,
    placeholderData: previous => previous,
  });
}
