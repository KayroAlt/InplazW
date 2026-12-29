/** Tipos de la API /produccion/cronogramas/ (módulo Programación). */

export type EstadoCronograma = "borrador" | "publicado" | "cerrado" | "cancelado";
export type EstadoVisual = "borrador" | "vigente" | "publicado_futuro" | "pendiente_cierre" | "cerrado" | "cancelado";

export interface Maquina {
  id: number;
  codigo: string;
  nombre: string;
  estado: string;
}

/** Máquina de un área con sus kg por hora según el material. Solo las extrusoras los tienen registrados. */
export interface MaquinaArea extends Maquina {
  kg_h?: Record<string, string>;
}

export interface AreaConMaquinas {
  id: number;
  nombre: string;
  maquinas: MaquinaArea[];
}

export interface AreasResponse {
  areas: AreaConMaquinas[];
  jornada_operativa: string;
  puede_programar: boolean;
}

export interface Cronograma {
  id: number;
  numero: number | null;
  area: { id: number; nombre: string } | null;
  fecha_inicio: string | null;
  fecha_fin: string | null;
  semana_iso: number | null;
  corte_inicio: string | null;
  corte_fin: string | null;
  version: number;
  estado: EstadoCronograma;
  estado_visual: EstadoVisual;
  estado_visual_label: string;
  observaciones: string;
  motivo_ultimo_cambio: string;
  origen: { id: number; numero: number | null } | null;
  creado_por: string | null;
  /** Último cambio; al guardar un borrador se devuelve para no borrar el de otra persona. */
  actualizado_en?: string;
  publicado_por: string | null;
  publicado_en: string | null;
  cerrado_por: string | null;
  cerrado_en: string | null;
  /** Lo cerró el corte del lunes 07:00, no una persona. */
  cierre_automatico?: boolean;
  puede_cerrar: boolean;
  puede_reprogramar: boolean;
  puede_editar: boolean;
}

export interface CronogramaListado extends Cronograma {
  ids: number;
  kg_plan: string;
}

export interface PedidoRef {
  id: number;
  numero: string;
  cliente: string;
  fecha_entrega: string | null;
}

export interface ProductoRef {
  detalle_id: number | null;
  nombre: string | null;
  medida: string;
  material: string;
  unidad: string | null;
}

/** Avance de una etapa de la ruta del ID, en kg. */
export interface FaseKg {
  etapa: string;
  objetivo_kg: string | null;
  hecho_kg: string | null;
  pendiente_kg: string | null;
  /** null: falta el peso del producto para calcularlo. */
  avance: number | null;
  estado: string;
}

export interface IdBasico {
  orden_produccion: { id: number; numero: string; estado: string | null };
  pedido: PedidoRef | null;
  producto: ProductoRef | null;
  avance_id: number | null;
  importe_bs: string | null;
  kg_objetivo: string | null;
  sin_kg_objetivo: boolean;
  /** "comercial": el ID aún no tiene ruta de producción; se usa la prevista por tipo de producto. */
  ruta_origen?: "orden" | "comercial";
  /** Cantidad del ID en su unidad comercial. */
  objetivo?: string | null;
  ruta?: string[];
  fases?: FaseKg[];
  /** Producto terminado aceptado (kg). */
  kg_pt?: string | null;
}

export interface LineaTablero extends IdBasico {
  linea_id: number;
  posicion: number;
  fecha_programada: string | null;
  equipo: Maquina | null;
  kg_plan: string;
  kg_procesados: string;
  /** Procesado menos lo que rechazó Calidad: es lo que cumple el plan. */
  kg_conformes: string;
  kg_saldo: string;
  avance_plan: number | null;
  observaciones: string;
  fuera_de_cartera: boolean;
  /** El área ya terminó con el ID: al reprogramar no cambian sus kg ni su máquina. */
  terminado: boolean;
}

export interface Totales {
  ids: number;
  kg_plan: string;
  kg_procesados: string;
  kg_conformes: string;
  kg_saldo: string;
  cumplimiento: number | null;
  monto_bs: string;
  monto_parcial: boolean;
}

export interface ResumenTablero extends Totales {
  ids_pendientes_area?: number;
  kg_objetivo_cartera?: string;
  kg_pendientes_area?: string;
  kg_libres?: string;
}

export interface GrupoMaquina {
  equipo: Maquina | null;
  lineas: LineaTablero[];
  totales: Totales;
}

export interface Tablero {
  cronograma: Cronograma;
  resumen: ResumenTablero;
  maquinas: GrupoMaquina[];
  totales: Totales;
}

export interface TableroIntegral {
  semana: { fecha_inicio: string; fecha_fin: string; semana_iso: number };
  resumen: Totales;
  areas: Tablero[];
  /** Lo que cada área tiene sin programar, tenga o no cronograma esa semana. */
  cartera: Array<{ area: number; kg_libres: string; entregas_sin_programar: string[] }>;
}

/** Lo que el ID dejó sin terminar en su último cronograma cerrado del área. */
export interface SaldoArrastre {
  cronograma: { id: number; numero: number | null };
  semana_iso: number;
  /** Máquina en la que estaba programado. */
  equipo: number | null;
  kg_plan: string;
  kg_procesados: string;
  kg_no_conformes: string;
  kg_saldo: string;
}

export interface IdPendiente extends IdBasico {
  kg_hechos_area: string | null;
  kg_saldo_area: string | null;
  kg_reservado_otros: string;
  kg_libre: string | null;
  en_cronograma: boolean;
  arrastre?: SaldoArrastre | null;
  ruta: string[];
}

export interface VersionLinea {
  orden_produccion: number;
  numero: string;
  equipo: number | null;
  equipo_codigo: string | null;
  cantidad_programada: string;
  fecha_programada: string | null;
  posicion: number;
}

export interface VersionCronograma {
  version: number;
  motivo: string;
  usuario: string | null;
  fecha: string;
  fecha_inicio: string | null;
  fecha_fin: string | null;
  lineas: VersionLinea[];
}

/** Línea que se envía al backend al guardar. */
export interface LineaInput {
  orden_produccion: number;
  equipo: number;
  cantidad_programada: string;
  fecha_programada?: string | null;
  posicion?: number;
  observaciones?: string;
}

export interface ErrorProgramacion {
  detail?: string;
  campo?: string;
}

/* ------------------------------------------------------------ Documento */

export interface LineaDocumento {
  posicion: number | null;
  fecha_programada: string | null;
  orden_produccion: IdBasico["orden_produccion"];
  pedido: PedidoRef | null;
  producto: ProductoRef | null;
  kg_plan: string | null;
  kg_procesados: string | null;
  kg_no_conformes: string | null;
  kg_saldo: string | null;
}

export interface TotalesDocumento {
  kg_plan: string | null;
  kg_procesados: string | null;
  kg_saldo: string | null;
}

export interface DocumentoCronograma {
  cronograma: Cronograma;
  version: number;
  historico: boolean;
  estado_label: string;
  motivo: string;
  sustituido_en?: string;
  sustituido_por?: string | null;
  maquinas: Array<{ equipo: Maquina | null; lineas: LineaDocumento[]; totales: TotalesDocumento }>;
  totales: TotalesDocumento;
}

/* ------------------------------------------------------------ Evaluación */

export interface FilaEvaluacion {
  equipo: Maquina | null;
  orden_produccion: IdBasico["orden_produccion"];
  pedido: PedidoRef | null;
  producto: ProductoRef | null;
  kg_inicial: string;
  kg_final: string;
  kg_procesados: string;
  kg_conformes: string;
  /** Lo rechazado se produjo, pero sigue pendiente. */
  kg_no_conformes: string;
  kg_pendiente: string;
  /** Conforme ÷ programado. */
  cumplimiento: number | null;
  /** Lo que entró al área y lo que salió de ella por WIP o NEPA, desde que empezó el ID. */
  kg_entrado: string;
  kg_salido: string;
  /** Salió ÷ entró. */
  avance_id_area: number | null;
  /** Parte del pendiente que no se pudo hacer por falta de material. */
  kg_falta_material: string;
  origen_material: string | null;
  kg_habilitados: string;
  kg_saldo_area: string | null;
  retirado_del_plan: boolean;
}

export interface EvaluacionCronograma {
  cronograma: Cronograma;
  versiones: number;
  resumen: {
    kg_plan_inicial: string;
    kg_plan_final: string;
    kg_procesados: string;
    kg_conformes: string;
    kg_no_conformes: string;
    /** Todos los ID con material en el área, estén o no en el cronograma. */
    area_kg_inicial: string;
    area_kg_ingresos: string;
    area_kg_hechos: string;
    avance_area: number | null;
    kg_falta_material: string;
    kg_saldo: string;
    kg_habilitados: string;
    cumplimiento: number | null;
  };
  filas: FilaEvaluacion[];
  cierre: {
    cerrado_en: string | null;
    cerrado_por: string | null;
    siguiente: { id: number; numero: number | null } | null;
  };
}

/* ------------------------------------------------------------ Cola de trabajo */

export type EstadoHabilitacion =
  | "habilitado" | "futuro" | "parcial" | "completado" | "terminado" | "retirado" | "sustituido" | "liberado_cierre";

export interface JornadaCola {
  fecha: string;
  etiqueta: string;
  hoy: boolean;
  pasada: boolean;
}

export interface CandidatoCola {
  linea_id: number;
  equipo: Maquina | null;
  orden_produccion: IdBasico["orden_produccion"];
  pedido: PedidoRef | null;
  producto: ProductoRef | null;
  kg_plan: string;
  kg_procesados: string;
  kg_no_conformes: string;
  kg_en_cola: string;
  kg_habilitable: string;
}

export interface TrabajoCola {
  id: number;
  referencia: string;
  jornada: string;
  version: number;
  equipo: Maquina | null;
  /** Máquina en la que se trabaja, solo si es distinta de la programada. */
  equipo_real: Maquina | null;
  orden_produccion: IdBasico["orden_produccion"];
  pedido: PedidoRef | null;
  producto: ProductoRef | null;
  kg_habilitados: string;
  kg_hechos: string;
  kg_saldo: string;
  estado: EstadoHabilitacion;
  estado_label: string;
  arrastre: boolean;
  /** Lugar en la cola de su máquina (1, 2, …); null si no tiene saldo abierto. */
  posicion: number | null;
  puede_retirar: boolean;
  creado_por: string | null;
  creado_en: string;
  liberado_en: string | null;
  motivo_liberacion: string;
}

export interface ColaTrabajo {
  cronograma: Cronograma;
  version_consultada: number;
  historico: boolean;
  jornada: string;
  jornada_etiqueta: string;
  jornadas: JornadaCola[];
  maquinas: Array<{ equipo: Maquina; dias: Record<string, string>; total: string }>;
  equipo_filtrado: number | null;
  puede_habilitar: boolean;
  motivo_bloqueo: string | null;
  candidatos: CandidatoCola[];
  trabajos: TrabajoCola[];
  /** Solo si se pide con `historial`: todas las habilitaciones de la semana, de la más nueva a la más antigua. */
  historial?: TrabajoCola[];
  resumen: {
    kg_habilitados: string;
    kg_hechos: string;
    kg_saldo: string;
    kg_arrastre: string;
    kg_habilitable: string;
    /** Lo que había en la cola de la jornada, arrastre incluido, y lo que se hizo conforme. */
    kg_cola_dia: string;
    kg_hechos_dia: string;
    cumplimiento_dia: number | null;
  };
  mensaje?: string;
}

export type ColaParams = {
  jornada?: string;
  equipo?: number;
  version?: number;
  historial?: 1;
};

/* ------------------------------------------------------------ Trabajos del día */

type IdDeCola = Pick<TrabajoCola, "orden_produccion" | "pedido" | "producto">;

/** Un ID en una máquina: junta lo puesto para el día y lo que quedó de los anteriores. */
export interface TrabajoDia extends IdDeCola {
  /** Lo que se puede quitar u ordenar; vacío si ya no le queda nada por hacer. */
  habilitaciones: number[];
  kg_carga: string;
  kg_hechos: string;
  kg_falta: string;
  /** Parte de la carga que viene de los días anteriores. */
  kg_viene: string;
  /** Máquina en la que se hace o se hizo, solo si no es la del plan. */
  equipo_real: Maquina | null;
  en_marcha: boolean;
  /** null: no es el día en curso, ya empezó o no le queda nada por hacer. */
  material: MaterialPanel["estado"] | null;
  /** Área de la que le llega el material; null si es la primera de su ruta. */
  origen: string | null;
}

export interface MaquinaDia {
  equipo: Maquina;
  /** Solo en el día en curso. */
  estado: EstadoMaquina | null;
  parada: string | null;
  /** ID en marcha que no está entre sus trabajos, y la máquina que le daba el plan si es otra. */
  ajeno: { numero: string; equipo: string | null } | null;
  en_plan: boolean;
  /** ID del plan que se le puede poner; null si ya tiene trabajo o el plan no le deja nada. */
  propuesta: number | null;
  trabajos: TrabajoDia[];
}

export interface FaltaPoner extends IdDeCola {
  equipo: Maquina;
  kg_quedan: string;
  kg_rechazados: string;
}

export interface DetalleDia {
  area: { id: number; nombre: string };
  cronograma: { id: number; numero: number | null; version: number };
  /** Por qué no se puede poner trabajo ese día; null si se puede. */
  bloqueo: string | null;
  kg_rechazados: string;
  /** ID que salieron de la cola al cambiar el plan y falta volver a poner. */
  sin_reponer: string[];
  maquinas: MaquinaDia[];
  falta_poner: FaltaPoner[];
}

export interface ResumenAreaDia {
  id: number;
  nombre: string;
  plan: EstadoCronograma | null;
  trabajos: number;
  kg_carga: string;
  kg_hechos: string;
  /** Máquinas sin nada por hacer y con trabajo en el plan. */
  maquinas_libres: number;
}

export interface TrabajosDia {
  jornada: string;
  hoy: string;
  dias: Array<{ fecha: string; kg_hechos: string }>;
  areas: ResumenAreaDia[];
  /** null: no se pidió un área o su plan de la semana no está publicado. */
  detalle: DetalleDia | null;
}

/* ------------------------------------------------------------ Panel aeropuerto */

export interface MaterialPanel {
  estado: "listo" | "parcial" | "en_transito" | "sin_material" | "sin_dato";
  estado_label: string;
  /** null: el sistema no puede conocer los kg de este ID en el área. */
  kg_disponibles: string | null;
  kg_en_transito: string;
}

export type EstadoMaquina = "trabajando" | "detenida" | "espera_material" | "por_empezar" | "libre" | "fuera_servicio";

export interface MaquinaPanel {
  equipo: Maquina;
  estado: EstadoMaquina;
  /** Inicio y último registro de la etapa en marcha; null si no hay ninguna. */
  iniciada_en: string | null;
  ultimo_registro_en: string | null;
  parada: { motivo: string; inicio: string } | null;
  /** El ID en marcha o, si no hay, el primero de su cola. */
  trabajo: (Pick<TrabajoCola, "orden_produccion" | "producto" | "arrastre"> & {
    /** null: el ID no tiene peso registrado. */
    kg_meta: string | null;
    kg_hechos: string | null;
    kg_faltan: string | null;
    destino: string | null;
    /** dias negativo: atrasado. */
    entrega: { fecha: string; dias: number } | null;
    material: MaterialPanel;
  }) | null;
}

export interface SiguientePanel extends Pick<TrabajoCola, "equipo" | "orden_produccion" | "producto"> {
  kg: string;
  /** false: está en la semana y falta habilitarlo en la cola. */
  habilitado: boolean;
  material: MaterialPanel | null;
}

export interface PanelArea {
  area: { id: number; nombre: string };
  jornada: string;
  /** null: el área no tiene un cronograma publicado para la jornada en curso. */
  cronograma: { id: number; numero: number | null; version: number } | null;
  kg_meta: string;
  kg_hechos: string;
  maquinas: MaquinaPanel[];
  siguientes: SiguientePanel[];
}
