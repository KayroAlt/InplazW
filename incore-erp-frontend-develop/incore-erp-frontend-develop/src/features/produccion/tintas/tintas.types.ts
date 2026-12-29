/** Tipos de la API /inventario/tintas/. Cantidades como texto con dos decimales. */
export interface PermisosTintas {
  /** Flexografía: pide, recibe y devuelve. */
  puede_pedir: boolean;
  /** Almacenes: entrega, recibe devoluciones y maneja existencias. */
  puede_entregar: boolean;
}

export type TipoArticulo = "tinta" | "solvente";

export interface ArticuloRef {
  /** «tinta-3» o «solvente-5». */
  clave: string;
  tipo: TipoArticulo;
  codigo: string;
  nombre: string;
  unidad: string;
}

export interface Articulo extends ArticuloRef {
  color: string;
  /** Tipo de tinta, o alcohol, solvente o acetato. */
  clase: string;
  clase_label: string;
  proveedor: string;
  activo: boolean;
  saldo: string;
  /** Está en otro almacén: no se entrega desde aquí. */
  en_otro_almacen?: string;
}

export interface FichaArticulo {
  codigo: string;
  nombre: string;
  color: string;
  clase: string;
  proveedor: string;
  activo: boolean;
}

interface Trabajo {
  operacion: number;
  orden_produccion: { id: number; numero: string };
  maquina: string;
}

export interface LineaPedido {
  id: number;
  camara: number;
  articulo: ArticuloRef;
  pedida: string;
  entregada: string | null;
  recibida: string | null;
}

export interface PedidoTintas extends Trabajo {
  id: number;
  numero: string;
  estado: "pendiente" | "entregado" | "recibido" | "anulado";
  estado_label: string;
  observaciones: string;
  pedido_por: string | null;
  pedido_en: string;
  entregado_por: string | null;
  entregado_en: string | null;
  motivo_entrega: string;
  recibido_por: string | null;
  recibido_en: string | null;
  motivo_recepcion: string;
  motivo_anulacion: string;
  lineas: LineaPedido[];
}

export interface DevolucionTintas extends Trabajo {
  id: number;
  numero: string;
  estado: "pendiente" | "recibida" | "anulada";
  estado_label: string;
  articulo: ArticuloRef;
  cantidad: string;
  recibida: string | null;
  motivo: string;
  nota_cierre: string;
  emitida_por: string | null;
  emitida_en: string;
}

export interface EnArea {
  articulo: ArticuloRef;
  recibida: string;
  devuelta: string;
  por_devolver: string;
  /** Peso final anotado en sus cámaras, menos lo ya devuelto. */
  sugerida: string;
}

/** Lo que tiene anotado una cámara en la hoja de Flexografía. */
export interface CamaraAnotada {
  camara: number;
  tinta_inicial: string | null;
  solvente_inicial: string | null;
}

export interface MovimientoTintas {
  id: number;
  fecha: string;
  articulo: ArticuloRef;
  motivo: string;
  observaciones: string;
  orden: string | null;
  cantidad: string;
  usuario: string | null;
}

export interface TintasAlmacen extends PermisosTintas {
  articulos: Articulo[];
  pedidos: PedidoTintas[];
  devoluciones: DevolucionTintas[];
  movimientos: MovimientoTintas[];
}

export interface PropuestaCamara {
  camara: number;
  color: string;
  tinta: string | null;
  solvente: string | null;
}

export interface TintasEtapa extends PermisosTintas {
  admite_pedidos: boolean;
  articulos: Articulo[];
  propuesta: PropuestaCamara[];
  pedidos: PedidoTintas[];
  en_area: EnArea[];
  devoluciones: DevolucionTintas[];
}

export interface LineaNueva {
  camara: number;
  articulo: string;
  cantidad: string;
}

export interface CantidadLinea {
  linea: number;
  cantidad: string;
}
