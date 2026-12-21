
import { api } from "@/api/api.config";
import type {
  PaginatedResponse,
  Pedido,
  PedidoConDetalles,
} from "@/features/comercial/comercial.types";

export interface PedidoHabilitadoConDetalles {
  pedido: Pedido;
  detalle: PedidoConDetalles;
}


export interface BorradorRevisionOTResponse {
  existe: boolean;
  id?: number;
  pedido_detalle_id?: number;
  datos_revision: Record<string, any>;
  observaciones: string;
  numero_registro_lote?: number | null;
  lote?: string | null;
  actualizado_en?: string;
  actualizado_por?: string;
}

export interface GuardarBorradorRevisionOTResponse {
  exito: boolean;
  mensaje: string;
  id: number;
  actualizado_en: string;
  numero_registro_lote?: number;
  lote?: string;
}

export interface CrearOrdenProduccionDesdePedidoResponse {
  exito: boolean;
  orden_produccion_id?: number;
  numero_orden?: string;
  mensaje: string;
  pedido_detalle?: number;
}

// ============================================================
// PARÁMETROS PLANIFICADOS DE OT
// ============================================================

export type AreaParametroOT = "extrusion" | "flexografia" | "confeccion";

export interface ParametrosExtrusionOT {
  id: number;
  orden_produccion: number;
  material: string;
  ancho_extrusion: string | null;
  ancho_desdoblado: string | null;
  micraje: string | null;
  metros: string | null;
  rodillo: number | null;
  tratado: string;
  refilado: string;
  laminado: string;
  medio: string;
  fuelle: boolean | null;
  fuelle_izquierdo: string | null;
  fuelle_derecho: string | null;
  fuelle_superior: string | null;
  fuelle_inferior: string | null;
  configuracion_pelicula: string;
  diametro_nucleo: string | null;
  tipo_nucleo: string;
  created_at: string;
  updated_at: string;
}

export interface ParametrosFlexografiaOT {
  id: number;
  orden_produccion: number;
  arte_a: number | null;
  arte_b: number | null;
  colores_impresion: string[];
  detalles_color: ColorParametroFlexografiaOT[];
  cantidad_colores: number;
  tratamiento: string;
  metros_min: string | null;
  tipo_tratado: "interno" | "externo" | "ambas" | "";
  tipo_trabajo: "nuevo" | "repeticion" | "con_cambios" | "";
  modalidad_impresion: "superficie" | "laminacion" | "";
  peso_inicial: string | null;
  peso_final: string | null;
  fecha: string | null;
  observaciones: string;
  rodillo_cara_a: number | null;
  rodillo_cara_b: number | null;
  tesa: string;
  tesa_catalogo: number | null;
  espesor_tesa: string | null;
  pintura: number | null;
  alcohol: number | null;
  solvente: number | null;
  acetato: number | null;
  espesor_cliche: string | null;
  pz: string | null;
  lpi: string | null;
  bcm: string | null;
  aplicacion_placa: string;
  viscosidad: string | null;
  created_at: string;
  updated_at: string;
}

export interface ColorParametroFlexografiaOT {
  id?: number;
  cara: "cara_a" | "cara_b";
  numero_color: number;
  color: string;
  lpi: string | null;
  bcm: string | null;
  peso_inicial: string | null;
  peso_final: string | null;
  aplicacion: string;
  viscosidad: string | null;
}

export interface ParametrosConfeccionOT {
  id: number;
  orden_produccion: number;
  tipo_troquel: string;
  tipo_sello: string;
  ancho_confeccion: string | null;
  largo_confeccion: string | null;
  asa: number | null;
  numero_troquel: string;
  created_at: string;
  updated_at: string;
}

export interface ParametrosOTResponse {
  orden_produccion_id: number;
  numero: string;
  estado: string;
  extrusion: ParametrosExtrusionOT | null;
  flexografia: ParametrosFlexografiaOT | null;
  confeccion: ParametrosConfeccionOT | null;
}

export interface HistorialCambioParametroOT {
  id: number;
  orden_produccion: number;
  area: AreaParametroOT;
  campo: string;
  valor_anterior: unknown;
  valor_nuevo: unknown;
  usuario: number;
  observacion: string;
  fecha: string;
}

export interface HistorialParametrosOTResponse {
  orden_produccion_id: number;
  numero: string;
  total_cambios: number;
  historial: HistorialCambioParametroOT[];
}

export interface ActualizarParametrosOTRequest {
  area: AreaParametroOT;
  parametros: Record<string, unknown>;
  observacion?: string;
}

export interface ActualizarParametrosOTResponse {
  exito: boolean;
  mensaje: string;
  parametros:
    | ParametrosExtrusionOT
    | ParametrosFlexografiaOT
    | ParametrosConfeccionOT;
  cambios: number;
}

export interface CatalogoRodilloFlexografia { id: number; codigo: string; identificacion: string; medida: string | null; unidad: string; estado: string; }
export interface CatalogoDiseno { id: number; nombre: string; version: number; estado: string; }
export interface CatalogoPintura { id: number; codigo: string; nombre: string; }
export interface CatalogoRodilloExtrusion { id: number; codigo: string; identificacion: string; medida: string; unidad: string; estado: string; }
export interface CatalogoTesa { id: number; codigo: string; nombre: string; espesor: string; unidad_medida: string; activo: boolean; }
export interface CatalogoDisolvente { id: number; codigo: string; nombre: string; tipo: "alcohol" | "solvente" | "acetato"; unidad_medida: string; activo: boolean; }

export const ordenesTrabajoApi = {
  obtenerRodillosFlexografia: (): Promise<CatalogoRodilloFlexografia[]> =>
    api.get<CatalogoRodilloFlexografia[]>("/recursos/rodillos/", { params: { page_size: 200 } }).then((r: any) => Array.isArray(r) ? r : r.results ?? []),
  obtenerDisenos: (): Promise<CatalogoDiseno[]> =>
    api.get<CatalogoDiseno[]>("/recursos/disenos/", { params: { page_size: 200 } }).then((r: any) => Array.isArray(r) ? r : r.results ?? []),
  obtenerPinturas: (): Promise<CatalogoPintura[]> =>
    api.get<CatalogoPintura[]>("/inventario/pinturas/", { params: { page_size: 200 } }).then((r: any) => Array.isArray(r) ? r : r.results ?? []),
  obtenerRodillosExtrusion: (): Promise<CatalogoRodilloExtrusion[]> =>
    api.get<CatalogoRodilloExtrusion[]>("/recursos/rodillos-extrusion/", { params: { page_size: 200 } }).then((r: any) => Array.isArray(r) ? r : r.results ?? []),
  obtenerTesas: (): Promise<CatalogoTesa[]> =>
    api.get<CatalogoTesa[]>("/inventario/tesas/", { params: { page_size: 200 } }).then((r: any) => Array.isArray(r) ? r : r.results ?? []),
  obtenerDisolventes: (tipo?: CatalogoDisolvente["tipo"]): Promise<CatalogoDisolvente[]> =>
    api.get<CatalogoDisolvente[]>("/inventario/disolventes/", { params: { page_size: 200, ...(tipo ? { tipo } : {}) } }).then((r: any) => (Array.isArray(r) ? r : r.results ?? []).filter((x: CatalogoDisolvente) => !tipo || x.tipo === tipo)),
  obtenerBorradorRevision: (pedidoDetalleId: number): Promise<BorradorRevisionOTResponse> =>
    api.get<BorradorRevisionOTResponse>("/produccion/ordenes-produccion/borrador-revision/", { params: { pedido_detalle_id: pedidoDetalleId } }),

  guardarBorradorRevision: (pedidoDetalleId: number, datosRevision: Record<string, any>, observaciones = ""): Promise<GuardarBorradorRevisionOTResponse> =>
    api.post<GuardarBorradorRevisionOTResponse>("/produccion/ordenes-produccion/borrador-revision/", { pedido_detalle_id: pedidoDetalleId, datos_revision: datosRevision, observaciones }),

  eliminarBorradorRevision: (pedidoDetalleId: number): Promise<{ exito: boolean; mensaje: string }> =>
    api.delete<{ exito: boolean; mensaje: string }>("/produccion/ordenes-produccion/borrador-revision/", { params: { pedido_detalle_id: pedidoDetalleId } }),

  pedidosHabilitados: async (): Promise<PedidoHabilitadoConDetalles[]> => {
    const response = await api.get<PaginatedResponse<Pedido>>(
      "/comercial/pedidos/",
      { params: { estado: "habilitado_produccion", page_size: 100 } },
    );

    return Promise.all(
      response.results.map(async (pedido) => ({
        pedido,
        detalle: await api.get<PedidoConDetalles>(
          `/comercial/pedidos/${pedido.id}/con_detalles/`,
        ),
      })),
    );
  },

  previsualizarRequerimiento: (
    pedidoDetalleId: number,
    datosRevision: Record<string, any>,
    observaciones = "",
  ): Promise<Blob> =>
    api.post<Blob>(
      `/comercial/pedidos-detalles/${pedidoDetalleId}/pdf-requerimiento/`,
      { datos_revision: datosRevision, observaciones },
      { config: { responseType: "blob" } },
    ),

  crearDesdePedido: (
    pedidoDetalleId: number,
    observaciones = "",
    cantidadPlanificada?: number,
  ): Promise<CrearOrdenProduccionDesdePedidoResponse> =>
    api.post<CrearOrdenProduccionDesdePedidoResponse>(
      "/produccion/ordenes-produccion/crear-desde-pedido/",
      { pedido_detalle_id: pedidoDetalleId, observaciones, ...(cantidadPlanificada ? { cantidad_planificada: cantidadPlanificada } : {}) },
    ),

  // Consultar parámetros planificados de una OT.
  obtenerParametrosOT: (ordenId: number): Promise<ParametrosOTResponse> =>
    api.get<ParametrosOTResponse>(
      `/produccion/ordenes-produccion/${ordenId}/parametros-ot/`,
    ),

  // Actualizar parámetros de un área.
  actualizarParametrosOT: (
    ordenId: number,
    datos: ActualizarParametrosOTRequest,
  ): Promise<ActualizarParametrosOTResponse> =>
    api.patch<ActualizarParametrosOTResponse>(
      `/produccion/ordenes-produccion/${ordenId}/actualizar-parametros-ot/`,
      datos,
    ),

  // Consultar historial de modificaciones.
  obtenerHistorialParametrosOT: (
    ordenId: number,
  ): Promise<HistorialParametrosOTResponse> =>
    api.get<HistorialParametrosOTResponse>(
      `/produccion/ordenes-produccion/${ordenId}/historial-parametros/`,
    ),
};
