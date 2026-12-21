//=================================
//DEFINE LA ESTRUCTURA DE LOS DATOS
//================================

//=================================
//Tipos Generales
//================================
export interface PaginatedResponse<T> {
  count: number;
  next: string | null;
  previous: string | null;
  results: T[];
}
// ============================================================
// EJECUTIVO COMERCIAL
// ============================================================
export interface EjecutivoComercial {
  id: number;
  username: string;
  first_name: string;
  last_name: string;
}

export type EstadoDashboardComercial =
  | "todos"
  | "recibida"
  | "abierta"
  | "aceptada"
  | "rechazada"
  | "cerrada_sin_respuesta"
  | "descartada_viabilidad";

export interface DashboardComercialFiltros extends Record<string, string | number | undefined> {
  desde?: string;
  hasta?: string;
  ejecutivo?: number | "";
  estado?: EstadoDashboardComercial;
  moneda?: "BOB" | "USD" | "";
}

export interface DashboardComercialData {
  filtros: Required<Pick<DashboardComercialFiltros, "desde" | "hasta" | "estado" | "moneda">> & { ejecutivo: number | "" };
  resumen: {
    recibidas: number;
    abiertas: number;
    aceptadas: number;
    rechazadas: number;
    cerradas_sin_respuesta: number;
    descartadas_viabilidad: number;
    inconsistentes: number;
    tasa_aceptacion: number;
  };
  importes_aceptados: Partial<Record<"BOB" | "USD", string>>;
  ofertas_aceptadas: number;
  importe_aceptado_por_periodo: Array<{ periodo: string; BOB: string; USD: string }>;
  importes_por_ejecutivo: Array<{ ejecutivo: number | null; ejecutivo_nombre: string; BOB: string; USD: string }>;
  evolucion: Array<{
    periodo: string;
    recibida: number;
    abierta: number;
    aceptada: number;
    rechazada: number;
    cerrada_sin_respuesta: number;
  }>;
  motivos_rechazo: Array<{ motivo: string; oportunidades: number }>;
  rendimiento_economico: {
    bs_ofertados: string;
    bs_aceptados: string;
    bs_en_negociacion: string;
    bs_cerrados_sin_respuesta: string;
    bs_rechazados: string;
  };
  tasas_aceptacion: {
    por_importe: number;
    por_numero: number;
  };
  oportunidades_no_concretadas: Array<{
    motivo: string;
    cantidad: number;
    importe_bob: string;
    porcentaje: number;
  }>;
  dias_promedio_aceptacion: number | null;
  versiones_promedio_hasta_aceptar: number | null;
  calidad_datos: Record<string, number>;
}
//================================
//Cuentas comerciales
//================================
export type TipoPersona = "natural" | "juridica";

export type EstadoCuenta =
  | "prospecto"
  | "cliente"
  | "inactivo";

export type TipoRelacion =
  | "cliente"
  | "proveedor"
  | "ambos";

export type DocumentoIdentidad =
  | "ci"
  | "nit"
  | "ruce"
  | "otro";

export type EtapaCRM = "contacto" | "lead" | "oportunidad" | "cliente" | "";

export interface CuentaComercial {
  id: number;
  usuario: number | null;
  ejecutivo_asignado: number | null;
  ejecutivo_nombre: string | null;

  nombres: string;
  apellido_paterno: string;
  apellido_materno: string;

  tipo_persona: TipoPersona;
  razon_social: string
  nombre_comercial: string;
  alias: string;
  etapa_crm: EtapaCRM;

  codigo_cliente: number | null;
  documento_identidad: DocumentoIdentidad | null;
  numero_documento: string;

  telefono: string;
  correo: string;
  direccion: string;

  estado: EstadoCuenta;
  tipo_relacion: TipoRelacion | null;

  fecha_alta: string;

  created_at: string;
  updated_at: string;
  contacto_principal: ContactoComercial | null;
  contactos: ContactoComercial[];
  contactos_count: number;

}

export interface CuentaComercialCreate {
  usuario?: number | null;
  ejecutivo_asignado?: number | null;

  nombres?: string;
  apellido_paterno?: string;
  apellido_materno?: string;

  tipo_persona: TipoPersona;
  razon_social?: string;
  nombre_comercial?: string;
  alias?: string;
  etapa_crm?: EtapaCRM;

  documento_identidad?: DocumentoIdentidad | null;
  numero_documento?: string | null;

  telefono?: string;
  correo?: string;
  direccion?: string;

  estado?: EstadoCuenta;
  tipo_relacion?: TipoRelacion | null;

  fecha_alta: string;
  codigo_cliente?: number | null;

}

export type CuentaComercialUpdate = Partial<CuentaComercialCreate>

export interface ContactoComercial {
  id: number;
  cuenta_comercial: number;
  nombres: string;
  apellido_paterno: string;
  apellido_materno: string;
  cargo: string;
  area: string;
  telefono: string;
  correo: string;
  direccion: string;
  es_principal: boolean;
  activo: boolean;
  created_at: string;
  updated_at: string;
}

export type ContactoComercialCreate = Omit<
  ContactoComercial,
  "id" | "created_at" | "updated_at"
>;

export type ContactoComercialUpdate = Partial<
  Omit<
    ContactoComercial,
    "id" | "cuenta_comercial" | "created_at" | "updated_at"
  >
>;

export type DepartamentoBolivia = "LP" | "CB" | "SC" | "OR" | "PT" | "CH" | "TJ" | "BN" | "PD";

export interface UbicacionCuentaComercial {
  id: number;
  cuenta_comercial: number;
  alias: string;
  departamento: DepartamentoBolivia;
  ciudad: string;
  direccion: string;
  latitud: string | null;
  longitud: string | null;
  principal: boolean;
  activo: boolean;
  created_at: string;
  updated_at: string;
}

export type UbicacionCuentaComercialCreate = Omit<UbicacionCuentaComercial, "id" | "created_at" | "updated_at">;
export type UbicacionCuentaComercialUpdate = Partial<Omit<UbicacionCuentaComercial, "id" | "cuenta_comercial" | "created_at" | "updated_at">>;

export type TipoDocumentoCuentaComercial = "contrato" | "orden_compra" | "licitacion" | "otro";

export interface DocumentoCuentaComercial {
  id: number;
  cuenta_comercial: number;
  tipo: TipoDocumentoCuentaComercial;
  referencia: string;
  vigencia_hasta: string | null;
  activo: boolean;
  nombre_archivo: string;
  tiene_archivo: boolean;
  creado_por_nombre: string;
  created_at: string;
  updated_at: string;
}

export interface DocumentoCuentaComercialCreate {
  cuenta_comercial: number;
  tipo: TipoDocumentoCuentaComercial;
  referencia?: string;
  vigencia_hasta?: string | null;
  activo: boolean;
  archivo: File;
}

export interface HistorialCuentaComercial {
  id: number;
  cuenta_comercial: number;
  usuario_nombre: string;
  accion: string;
  detalle: string;
  fecha: string;
}

export type ContactoCRMInicial = Omit<ContactoComercialCreate, "cuenta_comercial" | "activo">;
export type UbicacionCRMInicial = Omit<UbicacionCuentaComercialCreate, "cuenta_comercial" | "activo">;

export interface CrearCuentaCRMRequest {
  cuenta: CuentaComercialCreate;
  contactos: ContactoCRMInicial[];
  ubicaciones: UbicacionCRMInicial[];
}

export interface CrearCuentaCRMResponse {
  cuenta: CuentaComercial;
  contactos: ContactoComercial[];
  ubicaciones: UbicacionCuentaComercial[];
}
// ============================================================
// ACTIVIDADES COMERCIALES
// ============================================================

export type TipoActividad =
  | "llamada"
  | "whatsapp"
  | "correo"
  | "reunion"
  | "visita";

export type EstadoActividad =
  | "pendiente"
  | "en_proceso"
  | "completada"
  | "cancelada";

export interface ActividadComercial {
  id: number;

  cuenta_comercial: number;
  solicitud_comercial: number | null;
  cotizacion_version: number | null;
  cotizaciones_relacionadas: number[];

  usuario: number;
  ejecutivo_asignado: string;

  tipo: TipoActividad;
  descripcion: string;

  fecha_programada: string;
  fecha_proxima: string | null;
  fecha_completada: string | null;

  estado: EstadoActividad;
  resultado: string | null;
  observaciones_privadas: string;

  created_at: string;
  updated_at: string;
}

export interface ActividadComercialCreate {
  cuenta_comercial: number;
  solicitud_comercial?: number | null;
  cotizacion_version?: number | null;
  cotizaciones_relacionadas?: number[];
  tipo: TipoActividad;
  descripcion: string;
  fecha_programada: string;
  fecha_proxima?: string | null;
  resultado?: string | null;
  observaciones_privadas?: string;
}

export type ActividadComercialUpdate = {
  cuenta_comercial?: number;
  solicitud_comercial?: number | null;
  cotizacion_version?: number | null;
  cotizaciones_relacionadas?: number[];
  tipo?: TipoActividad;
  descripcion?: string;
  fecha_programada?: string;
  fecha_proxima?: string | null;
  fecha_completada?: string | null;
  estado?: EstadoActividad;
  resultado?: string | null;
  observaciones_privadas?: string;
}

export interface RequerimientoDetalle {
  solicitud: SolicitudComercial;
  cuentaComercial: CuentaComercial;
  especificacionProducto: EspecificacionProductoSolicitado | null;
  especificacionBolsa: EspecificacionBolsaSolicitada | null;
  especificacionBobina: EspecificacionBobinaSolicitada | null;
  productosCotizados: ProductoCotizadoEnSolicitud[];
}

export interface ProductoCotizadoEnSolicitud {
  cotizacion: Cotizacion;
  cotizacionVersion: CotizacionVersion;
  resultado_viabilidad: string | null;
  cotizacionDetalle: Pick<
    CotizacionDetalle,
    | "id"
    | "cantidad"
    | "costo_estimado"
    | "precio_lista"
    | "descuento_porcentaje"
    | "precio_unitario"
    | "precio_total"
    | "precio_por_kg"
    | "unidad_comercial"
    | "peso_unitario_kg"
    | "peso_kg"
  >;
  producto: {
    id: number;
    categoria: number;
    codigo: string;
    nombre: string;
    descripcion: string;
    unidad_medida: string;
    pais_origen: string;
    estado: string;
    created_at: string;
    updated_at: string;
  } | null;
  categoria: ProductoCategoria | null;
  productoVersion: {
    id: number;
    producto: number;
    material: string;
    capas: string | null;
    cara_impresion: string | null;
    tratamiento_impresion: string | null;
    diseno: number | null;
    apto_alimento: boolean;
    micraje: string | null;
    color_bolsa: string;
    impresion: boolean;
    color_impresion: string[];
    tipo_impresion: string;
    numero_version: number;
    estado: string;
    observaciones: string;
    created_at: string;
    updated_at: string;
  } | null;
  especificacionBolsa: EspecificacionBolsaCatalogo | null;
  especificacionBobina: EspecificacionBobinaCatalogo | null;
  especificacionProductoSolicitadoVersion: {
    id: number;
    version: number;
    especificacion_producto_solicitado: number;
    categoria_producto: number;
    material: string;
    capas: string;
    apto_alimento: boolean;
    micraje: string | null;
    color_bolsa: string;
    impresion: boolean;
    color_impresion: string[];
    archivo_color_impresion: string | null;
    tipo_impresion: string;
    tratamiento_impresion: string;
    cara_impresion: string;
    posicion_impresion: string | null;
    distancia_impresion_superior: string | number | null;
    distancia_impresion_inferior: string | number | null;
    distancia_impresion_izquierda: string | number | null;
    distancia_impresion_derecha: string | number | null;
    opacidad: string;
    tratamientos_acabados_especiales: string[];
    otras_caracteristicas: string;
    especificacionBolsa: {
      ancho_doblado: string | number;
      ancho_desdoblado: string | number | null;
      largo_doblado: string | number;
      largo_desdoblado: string | number | null;
      fuelle: boolean;
      fuelle_izquierdo: string | number | null;
      fuelle_derecho: string | number | null;
      fuelle_inferior: string | number | null;
      fuelle_superior: string | number | null;
      tipo_troquel: string;
      tipo_sello: string;
      pestana: string;
      acabado_especial: string;
      otras_caracteristicas: string;
    } | null;
    especificacionBobina: {
      ancho_doblado: string | number | null;
      ancho_desdoblado: string | number | null;
      configuracion_pelicula: ConfiguracionPelicula;
      fuelle_izquierdo: string | number | null;
      fuelle_derecho: string | number | null;
      diametro: string | number | null;
      diametro_nucleo: string | number | null;
      tipo_nucleo: string;
      peso: string | number | null;
      longitud: string | number | null;
      otras_caracteristicas: string;
    } | null;
  } | null;
}

// ============================================================
// SOLICITUDES COMERCIALES
// ============================================================

export type PrioridadSolicitud =
  | "baja"
  | "normal"
  | "alta"
  | "urgente";

export type EstadoSolicitud =
  | "recibida"
  | "en_negociacion"
  | "en_viabilidad"
  | "aprobada"
  | "esperando_respuesta"
  | "confirmada"
  | "rechazada"
  | "cerrada_sin_respuesta"
  | "vencida"
  | "convertida"
  | "cancelada";


export type TipoLugarEntrega =
  | "casa_matriz"
  | "cliente"
  | "envio_interior"
  | "sucursal";


export type SucursalEntrega =
  | "montes"
  | "sucursal_santa_cruz";


export interface SolicitudComercial {
  id: number;

  cuenta_comercial: number;
  usuario: number;

  codigo_cliente: number | null;
  requiere_codigo_cliente: boolean;

  fecha: string;
  descripcion: string;

  cantidad_unidades: string | null;
  cantidad_kg: string | null;
  fecha_entrega: string | null;

  // Entrega
  lugar_entrega: string;
  tipo_lugar_entrega: TipoLugarEntrega;
  departamento_entrega: DepartamentoBolivia | "";
  empresa_transporte: string;
  sucursal_entrega: SucursalEntrega | "";

  observaciones: string;

  prioridad: PrioridadSolicitud;
  estado: EstadoSolicitud;

  created_at: string;
  updated_at: string;
}

// ============================================================
// CREAR SOLICITUD COMERCIAL
// ============================================================

export interface SolicitudComercialCreate {
  cuenta_comercial: number;

  fecha: string;
  descripcion: string;

  cantidad_unidades?: string | null;
  cantidad_kg?: string | null;
  fecha_entrega?: string | null;

  // Entrega
  lugar_entrega?: string;
  tipo_lugar_entrega?: TipoLugarEntrega;
  departamento_entrega?: DepartamentoBolivia | "";
  empresa_transporte?: string;
  sucursal_entrega?: SucursalEntrega | "";

  observaciones?: string;

  prioridad?: PrioridadSolicitud;

  estado?: EstadoSolicitud;
}

// ============================================================
// ACTUALIZAR SOLICITUD COMERCIAL
// ============================================================

export type SolicitudComercialUpdate =
  Partial<SolicitudComercialCreate>;

// ============================================================
// VARIANTE DE COLOR SOLICITADA
// ============================================================

export interface VarianteColorSolicitada {
  id: number;
  especificacion_producto_solicitado: number;
  color: string;
  cantidad: string;
  created_at: string;
  updated_at: string;
}
export interface VarianteColorSolicitadaCreate {
  id?: number;
  especificacion_producto_solicitado?: number;
  color: string;
  cantidad: string;
  created_at?: string;
  updated_at?: string;
}
export type VarianteColorSolicitadaUpdate =
  Partial<VarianteColorSolicitadaCreate>;
// ============================================================
// Categoria Producto 
// ============================================================
export type ProductType =
  | "bag"
  | "roll"
  | "other"
  | null;

// ============================================================
// ESPECIFICACIÓN DE PRODUCTO SOLICITADO
// ============================================================
export type TipoCapa =
  | "monocapa"
  | "bicapa"
  | "tricapa";

export type MaterialProducto =
  | "PEAD"
  | "PEBD"
  | "PP"
  | "BOPP"
  | "OTRO";

export type Opacidad =
  | "alta"
  | "media"
  | "baja";

export type TipoImpresion =
  | "corrida"
  | "dimensionada";

export type CaraImpresion =
  | "una_cara"
  | "dos_caras";

export type TratamientoImpresion =
  | "solido"
  | "degradado"
  | "trameado";

export type PosicionImpresion =
  | "centrada"
  | "personalizada";

export type TratamientoAcabadoEspecial =
  | "film_aromatizado"
  | "oxobiodegradable"
  | "perforada"
  | "precorte"
  | "antideslizante"
  | "proteccion_uv";

export interface CamposImpresionPorCara {
  tipo_impresion_cara_a: TipoImpresion | null;
  tipo_impresion_cara_b: TipoImpresion | null;
  numero_rodillo_cara_a: number | null;
  numero_rodillo_cara_b: number | null;
  denominacion_arte_cara_a: string;
  denominacion_arte_cara_b: string;
  referencia_diseno: string;
}
export interface EspecificacionProductoSolicitado
  extends CamposImpresionPorCara {
  id: number;
  solicitud_comercial: number;
  categoria_producto: number;
  cara_impresion: CaraImpresion | "";
  colores_cara_a: number | null;
  colores_cara_b: number | null;
  material: MaterialProducto;
  material_cotizador: number | null;
  apto_alimento: boolean;
  micraje: string | null;
  color_bolsa: string;
  impresion: boolean;
  color_impresion: string[];
  archivo_color_impresion: string | null;
  tratamiento_impresion: TratamientoImpresion;
  posicion_impresion: PosicionImpresion;
  distancia_impresion_superior: string | null;
  distancia_impresion_inferior: string | null;
  distancia_impresion_izquierda: string | null;
  distancia_impresion_derecha: string | null;
  otras_caracteristicas: string;
  variantes_color: VarianteColorSolicitada[];
  opacidad: Opacidad;
  tratamientos_acabados_especiales: TratamientoAcabadoEspecial[];
  capas: TipoCapa;
  created_at: string;
  updated_at: string;
}

export interface EspecificacionProductoSolicitadoCreate
  extends Partial<CamposImpresionPorCara> {
  solicitud_comercial: number;
  categoria_producto: number;
  material: MaterialProducto;
  material_cotizador?: number | null;
  capas: TipoCapa;
  apto_alimento: boolean;
  micraje?: string | null;
  color_bolsa: string;
  impresion: boolean;
  color_impresion: string[];
  archivo_color_impresion?: string | null;
  tratamiento_impresion: TratamientoImpresion;
  posicion_impresion?: PosicionImpresion;
  distancia_impresion_superior?: string | null;
  distancia_impresion_inferior?: string | null;
  distancia_impresion_izquierda?: string | null;
  distancia_impresion_derecha?: string | null;
  otras_caracteristicas?: string;
  cara_impresion?: CaraImpresion | "";
  colores_cara_a?: number | null;
  colores_cara_b?: number | null;
  opacidad?: Opacidad;
  tratamientos_acabados_especiales?: TratamientoAcabadoEspecial[];
  variantes_color?: VarianteColorSolicitadaCreate[];
}

export type EspecificacionProductoSolicitadoUpdate =
  Partial<EspecificacionProductoSolicitadoCreate>;

// ============================================================
// VERSIONES DE ESPECIFICACIÓN DE PRODUCTO SOLICITADO
// ============================================================

export interface EspecificacionProductoSolicitadoVersion
  extends CamposImpresionPorCara {
  id: number;
  especificacion_producto_solicitado: number;
  version: number;
  categoria_producto: number;
  cara_impresion: CaraImpresion | "";
  colores_cara_a: number | null;
  colores_cara_b: number | null;
  material: MaterialProducto;
  material_cotizador: number | null;
  apto_alimento: boolean;
  micraje: string | null;
  color_bolsa: string;
  impresion: boolean;
  color_impresion: string[];
  archivo_color_impresion: string | null;
  tipo_impresion: TipoImpresion;
  tratamiento_impresion: TratamientoImpresion;
  posicion_impresion: PosicionImpresion;
  distancia_impresion_superior: string | null;
  distancia_impresion_inferior: string | null;
  distancia_impresion_izquierda: string | null;
  distancia_impresion_derecha: string | null;
  otras_caracteristicas: string;
  opacidad: Opacidad;
  tratamientos_acabados_especiales: TratamientoAcabadoEspecial[];
  capas: TipoCapa;
  motivo_cambio: string | null;
  fecha_version: string;
  usuario: number | null;
  created_at: string;
  updated_at: string;
}

export interface EspecificacionProductoSolicitadoVersionCreate
  extends Partial<CamposImpresionPorCara> {
  especificacion_producto_solicitado: number;
  version: number;
  categoria_producto: number;
  material: MaterialProducto;
  material_cotizador?: number | null;
  capas: TipoCapa;
  apto_alimento: boolean;
  micraje?: string | null;
  color_bolsa: string;
  impresion: boolean;
  color_impresion: string[];
  tipo_impresion: TipoImpresion;
  tratamiento_impresion: TratamientoImpresion;
  posicion_impresion?: PosicionImpresion;
  distancia_impresion_superior?: string | null;
  distancia_impresion_inferior?: string | null;
  distancia_impresion_izquierda?: string | null;
  distancia_impresion_derecha?: string | null;
  otras_caracteristicas?: string;
  cara_impresion?: CaraImpresion | "";
  colores_cara_a?: number | null;
  colores_cara_b?: number | null;
  opacidad?: Opacidad;
  tratamientos_acabados_especiales?: TratamientoAcabadoEspecial[];
  motivo_cambio?: string | null;
}

export type EspecificacionProductoSolicitadoVersionUpdate =
  Partial<EspecificacionProductoSolicitadoVersionCreate>;
// ============================================================
// ESPECIFICACIÓN DE BOLSA SOLICITADA
// ============================================================

export type TipoTroquel =
  | "plana"
  | "camiseta"
  | "boutique"
  | "boutique_reforzada"
  | "rinonera"
  | "asa"
  | "solapa"
  | "adhesiva"
  | "cierre_facil"
  | "sello_doble_fondo"

export type TipoSello =
  | "fondo"
  | "lateral"
  | "ninguno";

export type TipoPestana =
  | "sin_pestana"
  | "superior"
  | "inferior"
  | "ambas"
export interface EspecificacionBolsaSolicitada {
  id: number;

  especificacion_producto_solicitado: number;

  ancho_doblado: string;
  ancho_desdoblado: string | null;

  largo_doblado: string;
  largo_desdoblado: string | null;

  fuelle: boolean;

  fuelle_izquierdo: string | null;
  fuelle_derecho: string | null;
  fuelle_inferior: string | null;
  fuelle_superior: string | null;

  tipo_troquel: TipoTroquel;
  tipo_sello: TipoSello;

  pestana: TipoPestana;

  otras_caracteristicas: string;

  created_at: string;
  updated_at: string;
}

export interface EspecificacionBolsaSolicitadaCreate {
  especificacion_producto_solicitado: number;

  ancho_doblado: string;
  ancho_desdoblado?: string | null;

  largo_doblado: string;
  largo_desdoblado?: string | null;

  fuelle: boolean;

  fuelle_izquierdo?: string | null;
  fuelle_derecho?: string | null;
  fuelle_inferior?: string | null;
  fuelle_superior?: string | null;

  tipo_troquel: TipoTroquel;
  tipo_sello: TipoSello;

  pestana: string;
  acabado_especial?: string;

  otras_caracteristicas?: string;
}

export type EspecificacionBolsaSolicitadaUpdate =
  Partial<EspecificacionBolsaSolicitadaCreate>;

// ============================================================
// VERSIONES DE ESPECIFICACIÓN DE BOLSA SOLICITADA
// ============================================================

export interface EspecificacionBolsaSolicitadaVersion {
  id: number;
  especificacion_producto_solicitado_version: number;
  ancho_doblado: string;
  ancho_desdoblado: string | null;
  largo_doblado: string;
  largo_desdoblado: string | null;
  fuelle: boolean;
  fuelle_izquierdo: string | null;
  fuelle_derecho: string | null;
  fuelle_inferior: string | null;
  fuelle_superior: string | null;
  tipo_troquel: TipoTroquel;
  tipo_sello: TipoSello;
  pestana: TipoPestana;
  otras_caracteristicas: string;
  created_at: string;
  updated_at: string;
}

export interface EspecificacionBolsaSolicitadaVersionCreate {
  especificacion_producto_solicitado_version: number;
  ancho_doblado: string;
  ancho_desdoblado?: string | null;
  largo_doblado: string;
  largo_desdoblado?: string | null;
  fuelle: boolean;
  fuelle_izquierdo?: string | null;
  fuelle_derecho?: string | null;
  fuelle_inferior?: string | null;
  fuelle_superior?: string | null;
  tipo_troquel: TipoTroquel;
  tipo_sello: TipoSello;
  pestana: TipoPestana;
  otras_caracteristicas?: string;
}

export type EspecificacionBolsaSolicitadaVersionUpdate =
  Partial<EspecificacionBolsaSolicitadaVersionCreate>;

// ============================================================
// VERSIONES DE ESPECIFICACIÓN DE BOBINA SOLICITADA
// ============================================================

export interface EspecificacionBobinaSolicitadaVersion {
  id: number;
  especificacion_producto_solicitado_version: number;
  ancho_doblado: string | null;
  ancho_desdoblado: string | null;
  largo_doblado: string | null;
  largo_desdoblado: string | null;
  configuracion_pelicula: ConfiguracionPelicula;
  fuelle_izquierdo: string | null;
  fuelle_derecho: string | null;
  fuelle_superior: string | null;
  fuelle_inferior: string | null;
  diametro: string | null;
  diametro_nucleo: string | null;
  longitud: string | null;
  tipo_nucleo: string;
  peso: string | null;
  otras_caracteristicas: string;
  created_at: string;
  updated_at: string;
}

export interface EspecificacionBobinaSolicitadaVersionCreate {
  especificacion_producto_solicitado_version: number;
  ancho_doblado?: string | null;
  ancho_desdoblado?: string | null;
  largo_doblado?: string | null;
  largo_desdoblado?: string | null;
  fuelle_izquierdo?: string | null;
  fuelle_derecho?: string | null;
  fuelle_superior?: string | null;
  fuelle_inferior?: string | null;
  configuracion_pelicula?: ConfiguracionPelicula;
  diametro?: string | null;
  diametro_nucleo?: string | null;
  longitud?: string | null;
  tipo_nucleo: string;
  peso?: string | null;
  otras_caracteristicas?: string;
}

export type EspecificacionBobinaSolicitadaVersionUpdate =
  Partial<EspecificacionBobinaSolicitadaVersionCreate>;
// ============================================================
// ESPECIFICACIÓN DE BOBINA SOLICITADA
// ============================================================
export type ConfiguracionPelicula =
  | "tubular"
  | "corte_lateral"
  | "corte_separacion"

export interface EspecificacionBobinaSolicitada {
  id: number;
  especificacion_producto_solicitado: number;
  ancho_doblado: string;
  ancho_desdoblado: string;
  largo_doblado: string | null;
  largo_desdoblado: string | null;
  fuelle_izquierdo: string;
  fuelle_derecho: string;
  fuelle_superior: string | null;
  fuelle_inferior: string | null;
  diametro: string | null;
  diametro_nucleo: string | null;
  longitud: string | null;
  configuracion_pelicula: ConfiguracionPelicula;

  tipo_nucleo: string;

  peso: string | null;

  otras_caracteristicas: string;

  created_at: string;
  updated_at: string;
}

export interface EspecificacionBobinaSolicitadaCreate {
  especificacion_producto_solicitado: number;

  ancho_doblado: string;
  ancho_desdoblado: string;
  largo_doblado?: string | null;
  largo_desdoblado?: string | null;
  fuelle_izquierdo: string;
  fuelle_derecho: string;
  fuelle_superior?: string | null;
  fuelle_inferior?: string | null;

  diametro?: string | null;
  diametro_nucleo?: string | null;
  longitud?: string | null;

  tipo_nucleo: string;

  peso?: string | null;

  otras_caracteristicas?: string;
}

export type EspecificacionBobinaSolicitadaUpdate =
  Partial<EspecificacionBobinaSolicitadaCreate>;


// ============================================================
// COMUNICACIONES
// ============================================================
export type MotivoRechazoCotizacion =
  | "precio"
  | "competencia"
  | "plazo"
  | "caracteristicas"
  | "sin_respuesta"
  | "cancelacion_cliente"
  | "otro";

export type TipoComunicacion =
  | "llamada"
  | "correo"
  | "mensaje"
  | "reunion"
  | "visita"
  | "otro";

export type MedioComunicacion =
  | "telefono"
  | "email"
  | "whatsapp"
  | "presencial"
  | "videollamada"
  | "otro";

export type DireccionComunicacion =
  | "saliente"
  | "entrante";

export interface Comunicacion {
  id: number;
  solicitud_comercial: number;
  usuario: number | null;
  tipo: string;
  medio: string;
  direccion: DireccionComunicacion | null;
  asunto: string | null;
  contenido: string;
  cotizacion_version: number | null;
  evento_oferta: "" | "envio" | "seguimiento" | "negociacion" | "aceptacion" | "rechazo" | "cierre";
  created_at: string;
  updated_at: string;
  motivo_rechazo: MotivoRechazoCotizacion | "";
}

export interface ComunicacionCreate {
  solicitud_comercial: number;
  actividad_comercial_id?: number | null;
  tipo: string;
  medio: string;
  direccion: DireccionComunicacion;
  asunto?: string | null;
  contenido: string;
  cotizacion_version_id?: number | null;
  accion_cotizacion?: "ninguna" | "negociar" | "enviar" | "aceptar" | "rechazar" | "cerrar";
  recordatorio?: boolean;
  fecha_recordatorio?: string | null;
  motivo_rechazo?: MotivoRechazoCotizacion;
  evidencia?: File | null;
  tipo_evidencia?: "deposito" | "contrato" | "licitacion" | "orden_compra" | "email" | "whatsapp" | "otro";
  codigo_erp?: string;
  anticipo_recibido?: string | number;
  dias_credito?: number;
  referencia_comprobante?: string;
  fecha_vencimiento_contrato?: string | null;
  documento_cuenta?: number | null;
}

export type TipoEvidenciaAceptacion = "deposito" | "contrato" | "licitacion" | "orden_compra" | "email" | "whatsapp" | "otro";

export interface OfertaSeguimientoEvent {
  id: string;
  categoria: "version" | "actividad" | "comunicacion" | "envio" | "seguimiento" | "aceptacion" | "rechazo";
  titulo: string;
  fecha: string;
  usuario: string;
  canal: string;
  descripcion: string;
  resultado?: string | null;
  estado?: string;
  fecha_proxima?: string | null;
  version_id: number;
  version_numero: number;
  estado_revision_tecnica?: EstadoRevisionTecnica | null;
  evidencias: Array<{ id: number; nombre: string }>;
}

export type ComunicacionUpdate = {
  solicitud_comercial?: number;
  tipo?: TipoComunicacion;
  medio?: MedioComunicacion;
  direccion?: DireccionComunicacion;
  asunto?: string | null;
  contenido?: string;
}
// ============================================================
// CATEGORÍAS DE PRODUCTOS
// ============================================================

export interface ProductoCategoria {
  id: number;
  nombre: string;
  descripcion: string;
  activo: boolean;
  created_at: string;
  updated_at: string;
}

// ============================================================
// PRODUCTOS DEL CATÁLOGO
// ============================================================


export interface Producto {
  id: number;
  categoria: number;
  subcategoria: number | null;
  codigo: string;
  nombre: string;
  descripcion: string;
  imagen: string | null;
  unidad_medida: "unidad" | "fajo" | "metro";
  pais_origen: string;
  estado: string;
  created_at: string;
  updated_at: string;
}

// ============================================================
// VERSIONES DE PRODUCTO
// ============================================================

export interface ProductoVersion {
  id: number;
  producto: number;
  numero_version: number;
  material: MaterialProducto;
  capas: TipoCapa;
  micraje: string | null;
  impresion: boolean;
  color_bolsa: string;
  color_impresion: string[];
  tipo_impresion: TipoImpresion;
  cara_impresion?: CaraImpresion | null;
  tratamiento_impresion?: TratamientoImpresion | null;
  colores_cara_a: number | null;
  colores_cara_b: number | null;
  numero_rodillo_cara_a: string;
  numero_rodillo_cara_b: string;
  tipo_impresion_cara_a: TipoImpresion | "";
  tipo_impresion_cara_b: TipoImpresion | "";
  denominacion_arte_cara_a: string;
  denominacion_arte_cara_b: string;
  opacidad: Opacidad;
  activo: boolean;
  created_at: string;
  updated_at: string;
}
// ============================================================
// COTIZACIONES
// ============================================================

export type EstadoCotizacion =
  | "borrador"
  | "activa"
  | "cerrada"
  | "anulada";

export interface Cotizacion {
  id: number;

  solicitud_comercial: number;

  numero: string;

  fecha_emision: string;
  fecha_vencimiento: string | null;

  estado: EstadoCotizacion;

  created_at: string;
  updated_at: string;
}

export interface CotizacionCreate {
  solicitud_comercial: number;

  numero: string;

  fecha_emision: string;
  fecha_vencimiento?: string | null;

  estado?: EstadoCotizacion;
}

export type CotizacionUpdate =
  Partial<CotizacionCreate>;


// ============================================================
// VERSIONES DE COTIZACIÓN
// ============================================================

export type Moneda =
  | "BOB"
  | "USD";

export type EstadoCotizacionVersion =
  | "borrador"
  | "enviada"
  | "aceptada"
  | "rechazada"
  | "anulada";

export interface CotizacionVersion {
  id: number;
  cotizacion: number;
  version: number;
  moneda: Moneda;
  precio_total: string;
  precio_promedio_por_kg: string | null;
  estado: EstadoCotizacionVersion;
  forma_pago: string;
  validez_dias: number | null;
  plazo_entrega_dias: number | null;
  tipo_dias: "calendario" | "habiles";
  inicio_plazo: "confirmacion" | "anticipo" | "emision";
  fecha_entrega_comprometida: string | null;
  tipo_lugar_entrega: TipoLugarEntrega;
  departamento_destino: DepartamentoBolivia | "";
  ciudad_destino: string;
  ubicacion_cliente: number | null;
  sucursal_inplaz: string;
  observaciones_comerciales: string;
  created_at: string;
  updated_at: string;
  detalles?: Array<
    Pick<CotizacionDetalle, "id" | "precio_por_kg" | "peso_unitario_kg">
  >;
}

export interface CotizacionVersionCreate {
  cotizacion: number;

  version: number;

  moneda: Moneda;

  precio_total: string;

  estado?: EstadoCotizacionVersion;
  forma_pago?: string;
  validez_dias?: number | null;
  plazo_entrega_dias?: number | null;
  tipo_dias?: "calendario" | "habiles";
  inicio_plazo?: "confirmacion" | "anticipo" | "emision";
  fecha_entrega_comprometida?: string | null;
  tipo_lugar_entrega?: TipoLugarEntrega;
  departamento_destino?: DepartamentoBolivia | "";
  ciudad_destino?: string;
  ubicacion_cliente?: number | null;
  sucursal_inplaz?: string;
  observaciones_comerciales?: string;
}

export type CotizacionVersionUpdate =
  Partial<CotizacionVersionCreate>;


// ============================================================
// DETALLE DE COTIZACIÓN
// ============================================================

export interface CotizacionDetalle {
  id: number;
  cotizacion_version: number;
  especificacion_producto_solicitado_version: number | null;
  producto_version: number | null;
  cantidad: string;
  costo_estimado: string | null;
  precio_lista: string;
  descuento_porcentaje: string;
  precio_unitario: string;
  precio_total: string;
  unidad_comercial: string;
  venta_por: "bolsa" | "kilo" | "bobina";
  peso_unitario_kg: string | null;
  peso_kg: string | null;
  precio_por_kg: string | null;
  created_at: string;
  updated_at: string;
}

export interface CotizacionDetalleCreate {
  cotizacion_version: number;
  especificacion_producto_solicitado_version?: number | null;
  producto_version?: number | null;
  cantidad: string;
  costo_estimado?: string | null;
  precio_lista: string;
  descuento_porcentaje?: string;
  unidad_comercial?: string;
  venta_por?: "bolsa" | "kilo" | "bobina";
  peso_unitario_kg?: string | null;
  peso_kg?: string | null;
}

export type CotizacionDetalleUpdate =
  Partial<CotizacionDetalleCreate>;


// ============================================================
// PEDIDOS
// ============================================================

export type EstadoPedido =
  | "borrador"
  | "confirmado"
  | "habilitado_produccion"
  | "en_produccion"
  | "finalizado"
  | "cancelado";

export interface Pedido {
  id: number;
  cotizacion_version: number;
  cuenta_comercial: number;
  numero: string;
  fecha_pedido: string;
  estado: EstadoPedido;
  fecha_entrega_comprometida: string;
  observaciones: string;
  codigo_erp: string;
  anticipo_recibido: string;
  dias_credito: number;
  referencia_comprobante: string;
  fecha_vencimiento_contrato: string | null;
  documento_cuenta: number | null;
  cliente_nombre: string;
  cliente_alias: string;
  cotizacion_numero: string;
  version_numero: number;
  moneda: "BOB" | "USD";
  subtotal: string;
  estado_revision_tecnica?: EstadoRevisionTecnica | null;
  excedente_anticipo?: string;
  alerta_excedente_anticipo?: boolean;
  aprobado_comercialmente_por?: number | null;
  fecha_aprobacion_comercial?: string | null;
  habilitado_produccion_por?: number | null;
  fecha_habilitacion_produccion?: string | null;
  productos_count: number;
  puede_confirmar_comercialmente: boolean;
  created_at: string;
  updated_at: string;
}

export interface ConfirmarPedidoResponse {
  exito: boolean;
  mensaje: string;
  pedido: number;
  estado: EstadoPedido;
  notificacion_almacenes_enviada: boolean;
  flujo_directo_produccion?: boolean;
  ordenes_produccion?: Array<{ id: number | null; numero: string | null; pedido_detalle: number }>;
  cantidad_ordenes_produccion?: number;
}

export interface PedidoResumen {
  pedidos_registrados: number;
  por_moneda: Partial<Record<"BOB" | "USD", {
    pedidos: number;
    valor_comprometido: string;
    anticipos_recibidos: string;
    saldo_por_cobrar: string;
    excedente_anticipo?: string;
    alerta_excedente_anticipo?: boolean;
  }>>;
}

export type SnapshotValor = string | number | boolean | null | SnapshotValor[] | { [key: string]: SnapshotValor };

export interface EspecificacionTecnicaSnapshot {
  tipo: "catalogo" | "solicitado" | "sin_referencia";
  codigo?: string | null;
  nombre?: string;
  descripcion?: string;
  unidad_medida?: string;
  estado_homologacion?: string;
  numero_homologacion?: string | null;
  version?: Record<string, SnapshotValor> | null;
  especificacion_bolsa?: Record<string, SnapshotValor> | null;
  especificacion_bobina?: Record<string, SnapshotValor> | null;
}

export type EstadoRevisionTecnica = "pendiente" | "observada" | "aprobada";
export type EstadoEvaluacionTecnica = "pendiente" | "aprobado" | "observado";

export interface RevisionTecnicaProducto {
  id: number;
  revision: number;
  cotizacion_detalle: number | null;
  pedido_detalle: number | null;
  producto: EspecificacionTecnicaSnapshot;
  estado: EstadoEvaluacionTecnica;
  observacion_tecnica: string;
  evaluador: number | null;
  fecha_evaluacion: string | null;
  created_at: string;
}

export interface RevisionTecnicaOferta {
  id: number;
  cotizacion_version: number | null;
  pedido_version_aceptada: number | null;
  pedido: {
    id: number;
    numero: string;
    estado: EstadoPedido;
    cliente: string;
  } | null;
  cotizacion: { id: number; numero: string; version_id: number; version: number; cliente: string; moneda: "BOB" | "USD"; precio_total: string; estado: EstadoCotizacionVersion } | null;
  version_aceptada: {
    id: number;
    cotizacion: string;
    numero: number;
    fecha_aceptacion: string | null;
    moneda: "BOB" | "USD";
    precio_total: string;
    vigente: boolean;
  } | null;
  estado: EstadoRevisionTecnica;
  responsable_produccion: number | null;
  observacion_general: string;
  fecha_inicio: string | null;
  fecha_finalizacion: string | null;
  created_at: string;
  updated_at: string;
  productos: RevisionTecnicaProducto[];
}

export interface PedidoDetalleVista {
  id: number;
  version_aceptada_id: number | null;
  es_historico: boolean;
  numero_registro_lote: number | null;
  lote: string | null;
  especificacion_snapshot: EspecificacionTecnicaSnapshot | null;
  estado_revision_tecnica: EstadoEvaluacionTecnica | null;
  observacion_tecnica: string;
  produccion_asociada: boolean;
  orden_produccion_id: number | null;
  orden_produccion_numero: string | null;
  orden_produccion_lote: string | null;
  orden_produccion_estado: string | null;
  producto_version: {
    id: number;
    numero_version: number;
    codigo: string;
    nombre: string;
    descripcion: string;
    unidad_medida: string;
    estado_homologacion: string;
    numero_homologacion: string | null;
    categoria: string;
    material: string;
    capas: string | null;
    micraje: string | null;
    color_bolsa: string;
    impresion: boolean;
    color_impresion: string[];
    metros: string | null;
    medio: string;
    refilado: string;
    laminado: string;
  } | null;
  especificacion_producto_solicitado_version: {
    id: number;
    version: number;
    categoria: string;
    material: string;
    capas: string;
    micraje: string | null;
    apto_alimento: boolean;
    impresion: boolean;
    color_impresion: string[];
    tratamiento_impresion: string;
    otras_caracteristicas: string;
  } | null;
  cantidad: number;
  unidad_comercial: string;
  venta_por: "bolsa" | "kilo" | "bobina";
  peso_kg: number | null;
  peso_unitario_kg?: string | number | null;
  precio_unitario: number;
  precio_total: number;
  fecha_entrega_comprometida: string;
  observaciones: string;
}

export interface PedidoConDetalles {
  pedido: Pick<Pedido,
    | "id"
    | "numero"
    | "fecha_pedido"
    | "estado"
    | "fecha_entrega_comprometida"
    | "observaciones"
    | "anticipo_recibido"
  > & {
    saldo_por_cobrar: string;
    cuenta_comercial: { id: number; razon_social: string; nombre: string; alias: string };
    cotizacion_version: { id: number; version: number; cotizacion_numero: string; moneda: "BOB" | "USD"; precio_total: string };
    version_cotizacion_vigente: { id: number; numero: number; moneda: "BOB" | "USD"; precio_total: string } | null;
    excedente_anticipo: string;
    alerta_excedente_anticipo: boolean;
    aprobado_comercialmente_por: number | null;
    fecha_aprobacion_comercial: string | null;
    habilitado_produccion_por: number | null;
    fecha_habilitacion_produccion: string | null;
  };
  detalles: PedidoDetalleVista[];
  cantidad_detalles: number;
  historial_versiones: Array<{
    id: number;
    cotizacion_version_id: number;
    numero: number;
    moneda: "BOB" | "USD";
    precio_total: string;
    condiciones_comerciales: Record<string, SnapshotValor>;
    vigente: boolean;
    fecha_aceptacion: string | null;
    revision_tecnica: {
      id: number;
      estado: EstadoRevisionTecnica;
      fecha_inicio: string | null;
      fecha_finalizacion: string | null;
      productos: Array<{
        id: number;
        pedido_detalle_id: number;
        estado: EstadoEvaluacionTecnica;
        observacion_tecnica: string;
        evaluador: string | null;
        fecha_evaluacion: string | null;
      }>;
    } | null;
    detalles: PedidoDetalleVista[];
  }>;
}

export interface PedidoCreate {
  cotizacion_version: number;
  cuenta_comercial: number;

  numero: string;

  fecha_pedido: string;

  estado?: EstadoPedido;

  fecha_entrega_comprometida: string;

  observaciones?: string;
  codigo_erp?: string;
  anticipo_recibido?: string | number;
  dias_credito?: number;
  referencia_comprobante?: string;
  fecha_vencimiento_contrato?: string | null;
  documento_cuenta?: number | null;
}

export type PedidoUpdate =
  Partial<PedidoCreate>;


// ============================================================
// DETALLE DE PEDIDO
// ============================================================

export interface PedidoDetalle {
  id: number;
  pedido: number;
  especificacion_producto_solicitado_version: number | null;
  producto_version: number | null;
  cantidad: string;
  precio_unitario: string;
  precio_total: string;
  unidad_comercial: string;
  numero_registro_lote: number | null;
  lote: string | null;
  peso_kg: string | null;
  fecha_entrega_comprometida: string;
  observaciones: string;
  created_at: string;
  updated_at: string;
}

export interface PedidoDetalleCreate {
  pedido: number;
  producto_version: number;
  especificacion_producto_solicitado_version?: number | null;
  cantidad: string;
  precio_unitario: string;
  precio_total: string;
  fecha_entrega_comprometida: string;
  observaciones?: string;
}

export type PedidoDetalleUpdate =
  Partial<PedidoDetalleCreate>;

/// ============================================================
// RESULTADO DE BÚSQUEDA DE PRODUCTOS
// ============================================================


export interface ProductoBusquedaResultado {
  producto_id: number;
  producto_codigo: string;
  producto_nombre: string;
  producto_descripcion: string;
  unidad_medida: "unidad" | "fajo" | "metro";
  categoria: string | null;
  subcategoria_id: number | null;
  subcategoria: string | null;
  version_id: number;
  version_numero: number;
  material: MaterialProducto;
  material_cotizador?: number | null;
  capas: TipoCapa | null;
  micraje: string | number | null;
  impresion: boolean;
  cara_impresion?: CaraImpresion | null;
  colores_cara_a?: number | null;
  colores_cara_b?: number | null;
  color_bolsa: string;
  tipo_impresion: TipoImpresion | "";
  imagen: string | null;
  especificacion_bolsa?: EspecificacionBolsaCatalogo;
  especificacion_bobina?: EspecificacionBobinaCatalogo;
}


export interface EspecificacionBobinaCatalogo {
  id: number;
  /** Legacy API field, now consistently interpreted as developed width. */
  ancho: string | number;
  ancho_doblado?: string | number | null;
  largo_desdoblado?: string | number | null;
  largo_doblado?: string | number | null;
  fuelle_izquierdo?: string | number | null;
  fuelle_derecho?: string | number | null;
  fuelle_superior?: string | number | null;
  fuelle_inferior?: string | number | null;
  configuracion_pelicula?: "tubular" | "corte_lateral" | "corte_separacion";
  diametro: string | number | null;
  diametro_nucleo: string | number | null;
  tipo_nucleo: string;
  peso: string | number | null;
  longitud?: string | number | null;
  otras_caracteristicas?: string;
}

export interface EspecificacionBolsaCatalogo {
  id: number;
  ancho_doblado: string | number;
  ancho_desdoblado: string | number | null;
  largo_doblado: string | number;
  largo_desdoblado: string | number | null;

  fuelle: boolean;

  fuelle_izquierdo: string | number | null;
  fuelle_derecho: string | number | null;
  fuelle_inferior: string | number | null;
  fuelle_superior: string | number | null;

  tipo_troquel: TipoTroquel | "";
  tipo_sello: TipoSello | "";
  pestana: TipoPestana | "";

  acabado_especial?: string;
  otras_caracteristicas?: string;
}

// ============================================================
// RESPUESTA DE BÚSQUEDA DE CATÁLOGO
// ============================================================

export interface BuscarCatalogoResponse {
  exito: boolean;
  productos: ProductoBusquedaResultado[];
  cantidad: number;
  pagina: number;
  por_pagina: number;
  total_paginas: number;
}

// ============================================================
// PRODUCTOS SIMILARES
// ============================================================

export interface DiferenciaProductoSimilar {
  campo: string;
  especificacion: string | number | null;
  version: string | number | null;
}

export interface ProductoSimilar {
  producto_id: number;
  producto_codigo: string;
  producto_nombre: string;

  version_id: number;
  version_numero: number;

  porcentaje_coincidencia: number;

  diferencias: DiferenciaProductoSimilar[];
}

// ============================================================
// RESPUESTA DE BÚSQUEDA DE PRODUCTOS SIMILARES
// ============================================================

export interface BuscarSimilaresResponse {
  exito: boolean;
  productos_similares: ProductoSimilar[];
  cantidad: number;
}

export interface CrearCotizacionResponse {
  exito: boolean;
  mensaje: string;
  cotizacion: number;
  numero: string;
  solicitud_comercial: number;
  estado_solicitud: string;
}

export interface CrearCotizacionVersionResponse {
  exito: boolean;
  mensaje: string;
  cotizacion_version: number;
  version: number;
  cotizacion: number;
  moneda: Moneda;
  estado: string;
  precio_total: number;
  reutilizada?: boolean;
}

export interface AgregarDetalleCotizacionResponse {
  exito: boolean;
  mensaje: string;
  cotizacion_detalle: number;
  cotizacion_version: number;
  producto_version: number | null;
  especificacion_version: number | null;
  cantidad: number;
  costo_estimado: number | null;
  precio_lista: number;
  descuento_porcentaje: number;
  precio_unitario: number;
  precio_total_detalle: number;
  precio_total_version: number;
}

export interface FormalizarCotizacionWizardPayload {
  envio?: { medio: "telefono" | "email" | "whatsapp" | "presencial" | "videollamada" | "otro"; detalle: string; recordatorio: boolean; fecha_recordatorio?: string | null };
  cotizacion_version_id?: number;
  solicitud: Omit<SolicitudComercialCreate, "estado">;
  tipo_producto?: "bolsa" | "bobina";
  producto_version_id?: number;
  especificacion?: Record<string, unknown>;
  especificacion_bolsa?: Record<string, unknown>;
  especificacion_bobina?: Record<string, unknown>;
  cotizacion: {
    fecha_vencimiento?: string | null;
    observaciones?: string;
    moneda: Moneda;
    condiciones?: {
      forma_pago: string;
      validez_dias: number | null;
      plazo_entrega_dias: number | null;
      tipo_dias: "calendario" | "habiles";
      inicio_plazo: "confirmacion" | "anticipo" | "emision";
      fecha_entrega_comprometida: string | null;
      tipo_lugar_entrega: TipoLugarEntrega;
      departamento_destino: DepartamentoBolivia | "";
      ciudad_destino: string;
      ubicacion_cliente: number | null;
      sucursal_inplaz: string;
      observaciones_comerciales: string;
    };
  };
  detalle?: {
    cantidad: string;
    precio_lista: string;
    descuento_porcentaje: string;
    costo_estimado?: string | null;
  };
  detalles?: Array<{
    tipo_producto: "bolsa" | "bobina";
    producto_version_id?: number;
    especificacion?: Record<string, unknown>;
    especificacion_bolsa?: Record<string, unknown>;
    especificacion_bobina?: Record<string, unknown>;
    cantidad: string;
    precio_lista: string;
    descuento_porcentaje: string;
    costo_estimado?: string | null;
    unidad_comercial: string;
    venta_por: "bolsa" | "kilo" | "bobina";
    peso_unitario_kg?: string | null;
    peso_kg?: string | null;
  }>;
}

export interface FormalizarCotizacionWizardResponse {
  exito: boolean;
  mensaje?: string;
  pendiente_aprobacion_tecnica?: boolean;
  revision_tecnica?: number;
  productos_pendientes_tecnicos?: string[];
  solicitud_comercial: number;
  actividad_creada: boolean;
  cotizacion: number;
  numero: string;
  cotizacion_version: number;
  version: number;
  estado: EstadoCotizacionVersion;
  detalles: AgregarDetalleCotizacionResponse[];
  precio_total: string;
  envio?: { comunicacion: number; evidencia: number; medio: string; detalle: string; archivo_nombre: string | null; actividad_recordatorio?: number; fecha_recordatorio?: string; estado?: EstadoCotizacionVersion } | null;
}

export interface EspecificacionProductoSolicitadoVersionCreateRequest {
  especificacion_producto_solicitado_id: number;
  motivo_cambio: string;
  datos_especificacion?: Record<string, unknown>;
}

export interface CrearVersionEspecificacionResponse {
  exito: boolean;
  mensaje: string;
  version_id: number;
  version_numero: number;
  especificacion_producto_solicitado_id: number;
  requiere_nueva_viabilidad: boolean;
  cambios_tecnicos: boolean;
}
