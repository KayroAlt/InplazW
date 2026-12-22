import { api } from "@/api/api.config";
import type { Respuesta } from "./ejecucion/ejecucion.types";
import type { PedidoIdsCarteraParams, PedidoIdsParams, PedidoIdsPedido, PedidoIdsResponse } from "./pedidos-ids.types";

/** Máximo permitido por PaginacionERP en el backend. */
const PAGE_SIZE_MAXIMO = 100;
/** Corte de seguridad: 50 páginas × 100 = 5.000 pedidos. */
const PAGINAS_MAXIMAS = 50;

export const pedidosIdsApi = {
  obtenerCartera: (params: PedidoIdsParams = {}) =>
    api.get<PedidoIdsResponse>("/comercial/pedidos/seguimiento-produccion/", {
      params: { page_size: 20, ...params },
    }),

  definirCorte: (detalleId: number, ancho: string | null) =>
    api.post<Respuesta>(`/comercial/pedidos-detalles/${detalleId}/corte-a-medida/`, { ancho }),

  /**
   * Trae toda la cartera (todas las páginas) para que la vista pueda filtrar,
   * calcular indicadores y paginar en el navegador, igual que el prototipo.
   * Solo el rango de fechas de entrega se filtra en el servidor.
   */
  obtenerCarteraCompleta: async (params: PedidoIdsCarteraParams = {}): Promise<PedidoIdsResponse> => {
    const primera = await pedidosIdsApi.obtenerCartera({ ...params, page: 1, page_size: PAGE_SIZE_MAXIMO });
    const results: PedidoIdsPedido[] = [...primera.results];
    let next = primera.next;
    let page = 2;
    while (next && page <= PAGINAS_MAXIMAS) {
      const respuesta = await pedidosIdsApi.obtenerCartera({ ...params, page, page_size: PAGE_SIZE_MAXIMO });
      results.push(...respuesta.results);
      next = respuesta.next;
      page += 1;
    }
    return { ...primera, results, next: null, previous: null, count: primera.count };
  },
};
