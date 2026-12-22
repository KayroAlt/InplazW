export type PedidoIdsFiltro = "" | "en_curso" | "atrasados" | "finalizados" | "en_plazo" | "riesgo_atraso" | "riesgo_critico" | "sin_fecha";

export interface PedidoIdsOperacion {
  id: number;
  fase: string;
  estado: string;
  maquina: string;
  fecha_inicio_real: string | null;
  fecha_fin_real: string | null;
  cantidad_producida: string;
  resultados: Array<{ codigo: string; cantidad: string; unidad: string; fecha: string }>;
}

export interface PedidoIdsFase {
  clave: string;
  nombre: string;
  objetivo: string;
  /** null: la etapa tiene registros en kg y el producto no tiene peso para convertirlos. */
  producido: string | null;
  pendiente: string | null;
  avance: number | null;
  estado: "completada" | "en_proceso" | "pendiente";
}

export interface PedidoIdProduccion {
  id: number;
  numero: string;
  lote_comercial: string | null;
  numero_registro_lote: number | null;
  estado: string;
  objetivo: string;
  producido: string;
  pendiente: string;
  avance: number;
  iniciada: boolean;
  ruta: Array<{ clave: string; nombre: string }>;
  fases: PedidoIdsFase[];
  operaciones: PedidoIdsOperacion[];
  kg_objetivo: string | null;
  kg_terminado: string | null;
  kg_pendiente: string | null;
  unidades_objetivo: string | null;
  unidades_terminadas: string | null;
  unidades_pendientes: string | null;
}

/** Corte a medida en Refilado, en cm. `ancho` null: no se corta. */
export interface CorteAMedida {
  ancho: string | null;
  ancho_bobina: string;
  /** false: algún ID ya tiene ruta. */
  editable: boolean;
}

export interface PedidoIdsProducto {
  id: number;
  nombre: string;
  especificaciones: Record<string, string>;
  cantidad_solicitada: string;
  unidad: string;
  objetivo: string;
  producido: string;
  pendiente: string;
  kg_objetivo: string | null;
  kg_terminado: string | null;
  kg_pendiente: string | null;
  unidades_objetivo: string | null;
  unidades_terminadas: string | null;
  unidades_pendientes: string | null;
  importe_bs: string | null;
  ruta: Array<{ clave: string; nombre: string }>;
  avance: number;
  estado: string;
  fases: PedidoIdsFase[];
  ids: PedidoIdProduccion[];
  cantidad_ids: number;
  cantidad_ids_pendientes: string;
  /** null: no es una bobina. */
  corte: CorteAMedida | null;
}

export interface PedidoIdsPedido {
  id: number;
  numero: string;
  cliente: string;
  cliente_alias: string;
  fecha_entrega: string | null;
  estado_pedido: string;
  estado_seguimiento: string;
  indicadores: {
    en_curso: boolean;
    atrasado: boolean;
    finalizado: boolean;
    en_plazo: boolean;
    riesgo_atraso: boolean;
    riesgo_critico: boolean;
    sin_fecha: boolean;
    preventivo: boolean;
  };
  dias_para_entrega: number | null;
  avance: number;
  objetivo: string;
  producido: string;
  pendiente: string;
  kg_objetivo: string | null;
  kg_objetivo_completo: boolean;
  /** Suma de los kg conocidos aunque falten detalles sin peso. */
  kg_objetivo_parcial?: string | null;
  detalles_sin_kg: number;
  kg_terminado: string | null;
  kg_pendiente: string | null;
  unidades_objetivo: string | null;
  unidades_terminadas: string | null;
  unidades_pendientes: string | null;
  importe_bs: string | null;
  cantidad_productos: number;
  cantidad_ids: number;
  cantidad_ids_pendientes: string;
  productos: PedidoIdsProducto[];
}

export interface PedidoIdsResponse {
  resumen: Record<string, { pedidos: number; ids: number; kg_objetivo: string | null; kg_objetivo_completo: boolean; detalles_sin_kg: number; kg_terminado: string | null; kg_pendiente: string | null; unidades_objetivo: string | null; unidades_terminadas: string | null; unidades_pendientes: string | null; importe_bs: string | null }>;
  count: number;
  next: string | null;
  previous: string | null;
  results: PedidoIdsPedido[];
}

export interface PedidoIdsParams {
  search?: string;
  desde?: string;
  hasta?: string;
  filtro?: PedidoIdsFiltro;
  estado_pedido?: string;
  pedido_id?: number;
  page?: number;
  page_size?: number;
}

/** Parámetros que se envían al backend para traer la cartera completa. */
export interface PedidoIdsCarteraParams {
  desde?: string;
  hasta?: string;
}
