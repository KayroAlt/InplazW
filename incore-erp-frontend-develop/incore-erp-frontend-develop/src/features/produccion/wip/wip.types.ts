/** Tipos de la API /produccion/wip/. Los kg llegan como texto con dos decimales. */
import type { IdBasico } from "../programacion/programacion.types";

export type EstadoEntrega = "en_transito" | "recibida" | "devuelta";
/** Kg que faltaron en una NEPA; vacío si no faltó nada. */
export type EstadoDiferencia = "" | "pendiente" | "retornada" | "baja";

/** Lo que una etapa tiene conforme y todavía no entregó. */
export interface Listo {
  operacion: number;
  orden_produccion: { id: number; numero: string };
  origen: string;
  destino: string;
  /** null solo hacia Almacenes, si el producto no tiene peso por unidad: se pesa al entregar. */
  kg: string | null;
  /** false cuando la etapa ya tiene la calidad final aprobada. */
  requiere_visto_bueno: boolean;
}

export interface Entrega {
  id: number;
  numero: string;
  orden_produccion: { id: number; numero: string };
  cliente: string;
  origen: string;
  destino: string;
  /** Entrega de producto terminado a Almacenes. */
  es_nepa: boolean;
  kg: string;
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

export interface Entregas {
  puede_ejecutar: boolean;
  listos: Array<Listo & { cliente: string; producto: string }>;
  en_transito: Entrega[];
}

export interface ListoNepa extends Listo {
  cliente: string;
  producto: string;
  pedido: string;
  fecha_entrega: string | null;
  kg_objetivo: string | null;
  kg_aceptados: string;
  kg_en_transito: string;
}

export interface NepaPendientes {
  puede_ejecutar: boolean;
  listos: ListoNepa[];
  en_transito: Entrega[];
  diferencias: Entrega[];
}

export interface FiltroMovimientos {
  tipo?: "areas" | "nepa";
  estado?: EstadoEntrega;
  desde?: string;
  hasta?: string;
  busqueda?: string;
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
  lineas: Array<{
    fecha: string;
    tipo: string;
    referencia: string;
    nota: string;
    entrada: string | null;
    salida: string | null;
    sin_peso: boolean;
    saldo: string | null;
  }>;
}

export interface KardexId extends IdBasico {
  areas: AreaKardex[];
  /** Producto terminado aceptado; null si el ID no tiene ruta. */
  almacenes: Pick<AreaKardex, "lineas"> & { aceptado: string; por_recibir: string; por_aclarar: string } | null;
}

export interface DatosEntrega {
  operacion: number;
  kg: string;
  calidad_por: string;
  observaciones: string;
}
