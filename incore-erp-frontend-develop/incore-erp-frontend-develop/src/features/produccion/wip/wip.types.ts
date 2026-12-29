/** Tipos de la API /produccion/wip/, que usan las pantallas WIP y NEPA. Los kg llegan como texto con dos decimales. */
import type { IdBasico } from "../programacion/programacion.types";

export type EstadoEntrega = "en_transito" | "recibida" | "devuelta" | "baja";
/** Kg que faltaron en una NEPA; vacío si no faltó nada. */
export type EstadoDiferencia = "" | "pendiente" | "retornada" | "baja";

export interface Area {
  id: number;
  nombre: string;
}

/** Una bobina o un paquete pesado. */
export interface Bobina {
  id: number;
  numero: string;
  kg: string;
}

/** Lo que una etapa tiene conforme y todavía no entregó. */
export interface Listo {
  operacion: number;
  orden_produccion: { id: number; numero: string };
  origen: string;
  /** Lo que sigue en la ruta. Vacío: hay que elegir entre `destinos`. */
  destino: string;
  /** Otras áreas adonde se puede mover, con motivo. */
  destinos?: Area[];
  /** Área de paso de la que sale; null si sale de su propia etapa. */
  area_origen?: number | null;
  /** Recibido por la etapa y todavía sin trabajar. */
  sin_procesar?: boolean;
  /** null solo hacia Almacenes, si el producto no tiene peso por unidad: se pesa al entregar. */
  kg: string | null;
  /** false cuando la etapa ya tiene la calidad final aprobada. */
  requiere_visto_bueno: boolean;
  /** Las que hay para elegir. Vacío: se entrega por kilos. */
  bobinas?: Bobina[];
}

export interface BobinaEntregada extends Bobina {
  /** false en las que faltaron al recibir. */
  llego: boolean;
}

export interface Entrega {
  id: number;
  numero: string;
  orden_produccion: { id: number; numero: string };
  cliente: string;
  pedido?: string;
  origen: string;
  destino: string;
  /** Entrega de producto terminado a Almacenes. */
  es_nepa: boolean;
  producto: string;
  sin_procesar: boolean;
  /** Por qué se movió fuera de la ruta. */
  motivo_desvio: string;
  kg: string;
  /** Rollos o paquetes; null si no se anotó. */
  bultos: number | null;
  /** Solo en una NEPA: su nota y las bolsas o bobinas; null en las de antes, que no las anotaban. */
  nota?: number | null;
  unidades?: number | null;
  /** Las que van. Vacío: se entregó por kilos. */
  bobinas?: BobinaEntregada[];
  kg_recibidos: string | null;
  kg_diferencia: string | null;
  estado: EstadoEntrega;
  estado_label: string;
  /** Creada al activar el WIP para un ID que ya estaba en curso. */
  es_apertura: boolean;
  calidad_por: string;
  observaciones: string;
  motivo: string;
  entregada_por: string;
  entregada_en: string;
  cerrada_por: string;
  cerrada_en: string | null;
  diferencia_estado: EstadoDiferencia;
  diferencia_label: string;
  diferencia_nota: string;
  diferencia_por: string;
}

export interface Comprobante extends Entrega {
  /** A dónde va después de su destino. Vacío si el destino es Almacenes o es una merma. */
  sigue: string;
}

/** Nota de entrega a Almacenes: uno o más ID de una misma área, que se entregan y se reciben juntos. */
export interface NotaNepa extends Pick<Entrega, "origen" | "estado" | "es_apertura" | "calidad_por" | "observaciones" | "motivo" | "entregada_por" | "entregada_en" | "cerrada_por" | "cerrada_en"> {
  id: number;
  numero: string;
  turno: string;
  /** Quién la recibió, como referencia. La autorizó `cerrada_por`. */
  recibio: string;
  kg: string;
  bultos: number | null;
  lineas: Entrega[];
}

export interface Notas {
  total: number;
  por_pagina: number;
  notas: NotaNepa[];
}

export interface DatosNota {
  lineas: Array<{ operacion: number; area_origen?: number; unidades: number; kg: string; bultos: number }>;
  calidad_por: string;
  observaciones: string;
}

export interface ListoArea extends Listo {
  cliente: string;
  producto: string;
  /** Por qué está fuera de la ruta. */
  motivo: string;
}

export interface Entregas {
  puede_ejecutar: boolean;
  areas: Area[];
  listos: ListoArea[];
  /** Material que está en un área fuera de su ruta. */
  de_paso: ListoArea[];
  /** Producto terminado y material sin trabajar, que también se pueden mover a otra área. */
  otros: ListoArea[];
  en_transito: Entrega[];
}

export interface ListoNepa extends Listo {
  /** Por qué está fuera de la ruta; vacío si sale de la última área. */
  motivo: string;
  cliente: string;
  producto: string;
  pedido: string;
  fecha_entrega: string | null;
  kg_objetivo: string | null;
  kg_aceptados: string;
  kg_en_transito: string;
  /** Bolsas o bobinas, y bultos, que faltan entregar según lo anotado; null si no se sabe. */
  unidades: number | null;
  bultos: number | null;
  /** Ya no se produce más: lo que queda sale completo. */
  terminado: boolean;
}

/** Dónde están los kg de un ID. */
export interface AvanceNepa {
  orden_produccion: { id: number; numero: string; estado: string };
  pedido: string;
  cliente: string;
  producto: string;
  fecha_entrega: string | null;
  /** null si el producto no tiene peso por unidad. */
  kg_objetivo: string | null;
  kg_aceptados: string;
  kg_en_camino: string;
  kg_por_aclarar: string;
  /** Terminados y sin entregar; null si hay registros en unidades sin peso. */
  kg_listos: string | null;
  /** Ya salieron de la primera área y siguen en planta sin terminar. */
  kg_en_proceso: string;
  /** La primera área terminó: lo que no llegó al objetivo no se va a producir. */
  sin_mas_material: boolean;
  /** Producción terminó y Almacenes aceptó todo. */
  completo: boolean;
  notas: number;
}

export interface NepaPendientes {
  puede_ejecutar: boolean;
  listos: ListoNepa[];
  en_transito: NotaNepa[];
  diferencias: Entrega[];
  avance: AvanceNepa[];
}

export interface FiltroMovimientos {
  tipo?: "areas" | "nepa";
  estado?: EstadoEntrega;
  desde?: string;
  hasta?: string;
  busqueda?: string;
  con_diferencia?: 1;
  pagina?: number;
}

export interface Movimientos {
  total: number;
  por_pagina: number;
  movimientos: Entrega[];
}

export interface AreaKardex {
  operacion: number;
  etapa: string;
  es_primera: boolean;
  /** null en la primera etapa: su mezcla se controla en Materiales. */
  recibido: string | null;
  /** null si hay registros en unidades sin peso. */
  producido: string | null;
  no_conforme: string | null;
  merma: string | null;
  entregado: string;
  en_transito: string;
  por_procesar: string | null;
  saldo: string | null;
  lineas: LineaKardex[];
}

export interface LineaKardex {
  fecha: string;
  tipo: string;
  referencia: string;
  nota: string;
  entrada: string | null;
  salida: string | null;
  sin_peso: boolean;
  saldo: string | null;
  /** Para abrir su comprobante; null si no es un traspaso. */
  entrega: number | null;
  /** El área del otro lado del traspaso. */
  otra_area: string;
}

interface TotalesKardex {
  inicial: string;
  entradas: string;
  salidas: string;
  saldo: string;
  /** Hay registros en unidades sin peso, que no suman kg. */
  sin_peso: boolean;
}

/** Entradas y salidas de un área entre dos fechas. */
export interface KardexArea extends TotalesKardex {
  /** Con lo que hay ahora en cada una, sin importar las fechas. */
  areas: Array<Area & { kg: string; ids: number }>;
  area: Area | null;
  desde: string;
  hasta: string;
  ids: Array<TotalesKardex & {
    orden_produccion: { id: number; numero: string };
    producto: string;
    cliente: string;
    /** Lo que tiene ahora, sin importar las fechas. */
    por_trabajar: string;
    listo: string;
  }>;
  lineas: Array<LineaKardex & { orden_produccion: { id: number; numero: string } }>;
}

export interface FiltroKardexArea {
  area?: number;
  desde?: string;
  hasta?: string;
}

export interface Traspaso {
  entrega: number;
  numero: string;
  kg: string;
  kg_diferencia: string | null;
  estado: EstadoEntrega;
  es_nepa: boolean;
  es_apertura: boolean;
  origen: string;
  destino: string;
  bobinas?: BobinaEntregada[];
}

/** Un área en el recorrido de un ID. Los totales son null si hay registros en unidades sin peso. */
export interface Parada {
  area: string;
  /** Fuera de la ruta. */
  de_paso: boolean;
  saldo: string | null;
  kg_recibio: string | null;
  recibio: Traspaso[];
  kg_produjo: string | null;
  produjo: Array<{ lote: string; kg: string | null }>;
  kg_perdio: string | null;
  perdio: Array<{ tipo: string; kg: string | null }>;
  kg_entrego: string | null;
  entrego: Traspaso[];
  /** Bobinas que siguen en el área, listas para entregar. */
  quedan?: Bobina[];
}

export interface KardexId extends IdBasico {
  recorrido: Parada[];
  areas: AreaKardex[];
  /** Áreas fuera de la ruta por las que pasó. */
  de_paso: Array<{ area: string; saldo: string | null; lineas: LineaKardex[] }>;
  /** Producto terminado aceptado; null si el ID no tiene ruta. */
  almacenes: Pick<AreaKardex, "lineas"> & { aceptado: string; por_recibir: string; por_aclarar: string } | null;
}

export interface DatosEntrega {
  operacion: number;
  kg: string;
  calidad_por: string;
  observaciones: string;
  bultos?: number;
  bobinas?: number[];
  /** Solo si no va adonde indica la ruta. */
  destino?: number;
  motivo?: string;
  area_origen?: number;
  sin_procesar?: boolean;
  kg_merma?: string;
}

export interface DatosMermaDePaso {
  operacion: number;
  area_origen: number;
  sin_procesar: boolean;
  kg: string;
  motivo: string;
}
