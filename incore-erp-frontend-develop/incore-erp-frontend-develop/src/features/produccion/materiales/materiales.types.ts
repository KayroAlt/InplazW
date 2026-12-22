export interface Permisos {
  puede_gestionar: boolean;
  puede_ver_costos: boolean;
  puede_cambiar_costos: boolean;
}

/** Datos editables de la ficha; el costo va aparte porque tiene su propio permiso. */
export interface FichaMateria {
  codigo: string;
  nombre: string;
  categoria: string;
  subcategoria: string;
  color: string;
  marca: string;
  proveedor: string;
  unidad_medida: string;
  unidad_compra: string;
  unidad_venta: string;
  granel: string;
  cantidad_referencia: string | null;
  inventario_minimo: string | null;
  inventario_maximo: string | null;
  activo: boolean;
}

export type TipoCategoria = "R" | "MB" | "otro" | null;

export interface MateriaPrima extends FichaMateria {
  id: number;
  tipo: TipoCategoria;
  costo_kg: string | null;
}

export interface ResultadoImportacion {
  simulado: boolean;
  nuevas: number;
  actualizadas: number;
  costos: number;
  costos_ignorados: boolean;
  errores: string[];
}

export interface Componente {
  materia_prima: number;
  codigo: string;
  nombre: string;
  porcentaje: string;
  costo_kg: string | null;
}

export interface Mezcla {
  id: number;
  codigo: string;
  nombre: string;
  /** Nombre con el sufijo de reciclado y masterbatch, p. ej. «BD NEGRO C/REP R40MB0». */
  nombre_completo: string;
  activo: boolean;
  version: number;
  sin_categoria: string[];
  componentes: Componente[];
  costo_kg: string | null;
  kg_disponibles: string;
  usos: number;
  kg_preparados: string;
}

export interface MezclaEntrada {
  nombre: string;
  activo?: boolean;
  componentes: Array<{ materia_prima: number; porcentaje: string }>;
}

export interface NecesidadId {
  orden_produccion: { id: number; numero: string; estado: string };
  pedido: { id: number; numero: string; cliente: string; fecha_entrega: string | null } | null;
  producto: { nombre: string; medida: string; material: string } | null;
  mezcla: number | null;
  kg_por_procesar: string;
  kg_entregados: string;
  kg_por_suministrar: string;
}

export interface NecesidadMezcla {
  mezcla: number;
  kg_por_suministrar: string;
  kg_disponibles: string;
  kg_pendientes: string;
  kg_por_preparar: string;
}

export interface Necesidades {
  fecha: string;
  hoy: string;
  ids: NecesidadId[];
  mezclas: NecesidadMezcla[];
}

export interface MaterialOrden {
  id: number;
  codigo: string;
  nombre: string;
  color: string;
  porcentaje: string;
  kg: string;
  costo_kg: string | null;
}

export interface Preparada {
  id: number;
  numero: number;
  codigo: string;
  estado: "pendiente" | "finalizada" | "anulada";
  kg_previstos: string;
  kg_reales: string | null;
  diferencia: string | null;
  /** En el mismo orden que `materiales` de la orden. */
  kg_materiales: string[];
  alistados: number[];
  observaciones: string;
  finalizada_por: string | null;
  finalizada_en: string | null;
}

export interface OrdenPreparada {
  id: number;
  numero: string;
  mezcla: { id: number; codigo: string; nombre_completo: string };
  estado: "programada" | "parcial" | "ejecutada" | "anulada";
  kg_previstos: string;
  kg_reales: string;
  fecha_programada: string;
  creado_en: string;
  creado_por: string | null;
  observaciones: string;
  motivo_anulacion: string;
  materiales: MaterialOrden[];
  preparadas: Preparada[];
}

export interface MezclaRef {
  id: number;
  codigo: string;
  nombre: string;
}

export interface Existencia {
  mezcla: MezclaRef;
  saldo_kg: string;
  costo_kg: string | null;
  saldo_bs: string | null;
}

export interface Movimiento {
  id: number;
  fecha: string;
  mezcla: MezclaRef;
  tipo: "entrada" | "salida" | "anulacion";
  tipo_label: string;
  referencia: string;
  orden_produccion: { id: number; numero: string } | null;
  /** Negativo en las salidas. */
  kg: string;
  costo_kg: string | null;
  importe_bs: string | null;
  saldo_kg: string;
  saldo_bs: string | null;
  anulada: boolean;
  usuario: string | null;
  observaciones: string;
}

export interface Kardex extends Permisos {
  existencias: Existencia[];
  total: number;
  por_pagina: number;
  kg_entradas: string;
  kg_salidas: string;
  movimientos: Movimiento[];
}

export interface FiltroKardex {
  mezcla?: number;
  desde?: string;
  hasta?: string;
  pagina?: number;
}
