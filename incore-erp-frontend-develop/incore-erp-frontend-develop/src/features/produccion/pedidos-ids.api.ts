import { api } from "@/api/api.config";
import type { PedidoIdsParams, PedidoIdsResponse } from "./pedidos-ids.types";

export const pedidosIdsApi = {
  obtenerCartera: (params: PedidoIdsParams = {}) =>
    api.get<PedidoIdsResponse>("/comercial/pedidos/seguimiento-produccion/", {
      params: { page_size: 20, ...params },
    }),
};
