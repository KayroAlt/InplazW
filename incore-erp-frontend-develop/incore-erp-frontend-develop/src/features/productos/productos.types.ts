import type { 
    EspecificacionBolsaCatalogo, 
    EspecificacionBobinaCatalogo } from "../comercial/comercial.types";

export interface ProductoCategoria {
    id: number;
    nombre: string;
    descripcion: string;
    activo: boolean;
    created_at: string;
    updated_at:string;
}

export interface ProductoSubcategoria {
  id: number;
  categoria: number;
  nombre: string;
  descripcion: string;
  activo: boolean;
}

export interface ProductoComercialCreate {
  /** Producto del que se copian los datos que el formulario no pide. */
  a_partir_de?: number;
  producto: {
    categoria: number;
    subcategoria?: number | null;
    nombre: string;
    descripcion?: string;
    unidad_medida: Producto["unidad_medida"];
    pais_origen?: string;
  };
  version: {
    material: string;
    material_cotizador?: number | null;
    capas: string;
    cara_impresion?: string | null;
    tratamiento_impresion?: string;
    diseno?: number | null;
    apto_alimento: boolean;
    micraje?: string | number | null;
    color_bolsa?: string;
    impresion: boolean;
    color_impresion?: string[];
    tipo_impresion?: string;
    colores_cara_a?: number | null;
    colores_cara_b?: number | null;
    numero_rodillo_cara_a?: string;
    numero_rodillo_cara_b?: string;
    tipo_impresion_cara_a?: "corrida" | "dimensionada" | "";
    tipo_impresion_cara_b?: "corrida" | "dimensionada" | "";
    denominacion_arte_cara_a?: string;
    denominacion_arte_cara_b?: string;
    metros?: string | number | null;
    observaciones?: string;
  };
  especificacion_bolsa?: {
    ancho_doblado: string | number;
    ancho_desdoblado?: string | number | null;
    largo_doblado: string | number;
    largo_desdoblado?: string | number | null;
    fuelle: boolean;
    fuelle_izquierdo?: string | number | null;
    fuelle_derecho?: string | number | null;
    fuelle_inferior?: string | number | null;
    fuelle_superior?: string | number | null;
    tipo_troquel: string;
    tipo_sello: string;
    pestana?: string;
    acabado_especial?: string;
    otras_caracteristicas?: string;
  };
  especificacion_bobina?: {
    /** Ancho desarrollado/desdoblado; retained for API compatibility. */
    ancho: string | number;
    fuelle_izquierdo?: string | number | null;
    fuelle_derecho?: string | number | null;
    largo_desdoblado?: string | number | null;
    fuelle_superior?: string | number | null;
    fuelle_inferior?: string | number | null;
    configuracion_pelicula?: "tubular" | "corte_lateral" | "corte_separacion";
    diametro?: string | number | null;
    diametro_nucleo?: string | number | null;
    tipo_nucleo?: string;
    peso?: string | number | null;
    longitud?: string | number | null;
    otras_caracteristicas?: string;
  };
  presentacion?: {
    unidades_por_fajo: number;
    fajos_por_bulto?: number;
    paquetes_por_jaba: number;
    jabas_por_bulto: number;
  };
}

export interface ProductoComercialDetalle extends Producto {
  versiones: Array<{
    id: number;
    producto: number;
    numero_version: number;
    estado: "activa" | "inactiva";
    material: string;
    capas: string | null;
    cara_impresion: string | null;
    tratamiento_impresion: string;
    diseno: number | null;
    apto_alimento: boolean;
    micraje: string | number | null;
    color_bolsa: string;
    impresion: boolean;
    color_impresion: string[];
    tipo_impresion: string;
    laminado: string;
    colores_cara_a: number | null;
    colores_cara_b: number | null;
    numero_rodillo_cara_a: string;
    numero_rodillo_cara_b: string;
    tipo_impresion_cara_a: "corrida" | "dimensionada" | "";
    tipo_impresion_cara_b: "corrida" | "dimensionada" | "";
    denominacion_arte_cara_a: string;
    denominacion_arte_cara_b: string;
    metros: string | number | null;
    observaciones: string;
    especificacion_bolsa: NonNullable<ProductoComercialCreate["especificacion_bolsa"]> & { id: number } | null;
    especificacion_bobina: NonNullable<ProductoComercialCreate["especificacion_bobina"]> & {
      id: number;
      ancho_doblado: string | number | null;
      largo_desdoblado: string | number | null;
      largo_doblado: string | number | null;
      fuelle_izquierdo: string | number | null;
      fuelle_derecho: string | number | null;
      fuelle_superior: string | number | null;
      fuelle_inferior: string | number | null;
    } | null;
  }>;
  presentacion: (NonNullable<ProductoComercialCreate["presentacion"]> & { id: number }) | null;
  ficha_tecnica: FichaTecnica | null;
  /** Del diseño vigente al original. Vacío: el producto sigue en 1.0. */
  disenos: VersionDiseno[];
}

/** Cambio del diseño impreso, con el mismo número de homologación. */
export interface VersionDiseno {
  id: number;
  version: string;
  arte: string | null;
  cambio: string;
  usuario: string | null;
  fecha: string;
}

/** Textos de la ficha técnica que llegan con el Excel. */
export interface FichaTecnica {
  marca: string;
  area_cobertura: string;
  presentacion: string;
  contenido_base: string;
  diseno_impresion: string;
  area_impresion: string;
  proteccion_uv: string;
  temperatura: string;
  apilamiento: string;
  danos_mecanicos: string;
  limpieza: string;
  usos: string[];
  ventajas: string[];
}

export interface Producto {
  id: number;
  categoria: number;
  subcategoria: number | null;
  subcategoria_nombre: string | null;
  codigo: string;
  nombre: string;
  descripcion: string;
  imagen: string | null;
  unidad_medida: "unidad" | "kg" | "rollos";
  pais_origen: string;
  estado: boolean;
  estado_homologacion: "pendiente" | "homologado" | "rechazado";
  numero_homologacion: string | null;
  observaciones_homologacion?: string;
  imagen_anverso?: string | null;
  imagen_reverso?: string | null;
  created_at: string;
  updated_at: string;
}

/** Respuesta real de crear-comercial: ficha de producto con sus versiones técnicas. */
export interface ProductoComercialCreado extends Producto {
  versiones: Array<{ id: number; numero_version: number }>;
}

export interface PrecioProducto {
  estado: "calculado" | "pendiente";
  /** Por qué está pendiente o por qué no hay precio por unidad. */
  motivo: string;
  costo_nombre: string | null;
  costo_kg: string | null;
  unidad: "bolsa" | "rollo" | "kg" | null;
  unidades_por_fajo: number;
  precios: Array<{
    margen: string;
    porcentaje: string;
    por_kg: string;
    por_unidad: string | null;
    por_fajo: string | null;
  }>;
}

export interface CostoColor {
  nombre: string | null;
  costo_kg: string | null;
}

export interface ResultadoImportacionProductos {
  simulado: boolean;
  total: number;
  nuevo: number;
  actualizado: number;
  sin_cambios: number;
  fotos: number;
  error: number;
  detalle: Array<{
    codigo: string;
    nombre: string;
    estado: "nuevo" | "actualizado" | "sin_cambios" | "error";
    mensajes: string[];
  }>;
}

export interface ProductoCatalogo {
  producto_id: number;
  producto_codigo: string;
  producto_nombre: string;
  producto_descripcion: string;
  categoria: string | null;
  subcategoria_id: number | null;
  subcategoria: string | null;
  version_id: number;
  version_numero: number;
  material: string;
  capas: string | null;
  micraje: number | string | null;
  impresion: boolean;
  color_bolsa: string;
  tipo_impresion: string;
  imagen: string | null;
  especificacion_bolsa?: EspecificacionBolsaCatalogo;
  especificacion_bobina?: EspecificacionBobinaCatalogo;
}

export interface BuscarCatalogoResponse {
  exito: boolean;
  productos: ProductoCatalogo[];
  cantidad: number;
}
