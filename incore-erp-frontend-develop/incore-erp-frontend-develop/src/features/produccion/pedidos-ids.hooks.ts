import { useQuery } from "@tanstack/react-query";
import { pedidosIdsApi } from "./pedidos-ids.api";
import type { PedidoIdsParams } from "./pedidos-ids.types";

export const pedidosIdsQueryKey = (params: PedidoIdsParams) => ["produccion", "pedidos-ids", params] as const;

export function useCarteraPedidosIds(params: PedidoIdsParams) {
  return useQuery({
    queryKey: pedidosIdsQueryKey(params),
    queryFn: () => pedidosIdsApi.obtenerCartera(params),
    refetchInterval: 30_000,
  });
}
