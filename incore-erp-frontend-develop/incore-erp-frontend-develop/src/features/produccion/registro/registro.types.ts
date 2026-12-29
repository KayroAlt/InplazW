/** Tipos de la API /produccion/registro/{etapa}/. Pesos en kg como texto decimal. */
import type { OperacionDetalle } from "../ejecucion/ejecucion.types";
import type { FaseKg, IdBasico } from "../programacion/programacion.types";

export type AreaRegistro = "extrusion" | "flexografia" | "refilado" | "confeccion";

/** «Otro» se guarda como merma normal. */
export type TipoDesperdicio = "color_malo" | "recorte" | "merma_normal";

interface Renglon {
  id: number;
  operadores: string;
  hora_inicio: string | null;
  hora_fin: string;
  scrap_kg: string | null;
  /** null si no hubo desperdicio. */
  scrap_tipo: TipoDesperdicio | null;
  scrap_motivo: string;
  observaciones: string;
  usuario: string;
  anulada: boolean;
  motivo_anulacion: string;
}

/** Bobina o paquete que sale de la etapa. */
export interface Pieza extends Renglon {
  codigo: string;
  numero: number;
  turno: string;
  peso_bruto: string;
  peso_cono: string;
  peso_forro: string;
  peso_neto: string;
  unidades: number | null;
  etiquetado: boolean;
  conforme: boolean;
  defecto: string;
  bobina_entrada: string;
  peso_entrada: string | null;
  metros: string | null;
}

/** Confección: bobina convertida en bolsas. `peso` null: saldo de una bobina ya pesada. */
export interface BobinaConfeccionada extends Renglon {
  bobina: string;
  peso: string | null;
  unidades: number;
}

/** Refilado: bobina que entra y las que salen cortadas. `scrap_kg` lo calcula el servidor. */
export interface Corte extends Renglon {
  bobina: string;
  peso: string;
  piezas: Pieza[];
}

export interface DatosInsumo {
  camara: number;
  color: string;
  lpi_bcm: string;
  viscosidad: string;
  tinta_tipo: string;
  tinta_estado: string;
  tinta_inicial: string | null;
  tinta_final: string | null;
  solvente_tipo: string;
  solvente_inicial: string | null;
  solvente_final: string | null;
  tesa_metros: string | null;
  raclas_metros: string | null;
  obturadores: number | null;
  otros: string;
  /** Pesos iniciales que mostraba la pantalla al abrir la cámara. */
  tinta_vista?: string | null;
  solvente_vista?: string | null;
}

/** `guardada` false: propuesta con los colores de la OT. */
export type Insumo = DatosInsumo & { guardada: boolean };

export interface BobinaDisponible {
  bobina: string;
  peso: string;
  usada: boolean;
}

/** Desperdicio que no es de una bobina. Anulado queda en 0 y sus observaciones dicen cuánto era. */
export interface DesperdicioAparte {
  id: number;
  clasificacion: string;
  cantidad: string;
  unidad: string;
  fecha: string;
  usuario: string;
  observaciones: string;
  anulado: boolean;
  /** En una etapa terminada, solo lo que sobró y se anotó después. */
  se_anula: boolean;
}

export interface Hoja extends Pick<IdBasico, "orden_produccion" | "pedido" | "producto" | "kg_objetivo"> {
  puede_gestionar: boolean;
  puede_ejecutar: boolean;
  bloqueo: string | null;
  ruta_aprobada: boolean;
  objetivo: string | null;
  fase: FaseKg | null;
  operacion: OperacionDetalle;
  /** El paquete se cuenta en bolsas; false si el ID se vende por kilo. */
  exige_unidades: boolean;
  instrucciones: Array<{ label: string; valor: string }>;
  bobinas_disponibles: BobinaDisponible[];
  insumos: Insumo[];
  sugerido: {
    operadores: string;
    hora_inicio: string | null;
    hora_inicio_bobina: string | null;
    peso_cono: string;
    peso_forro: string;
    unidades: number | null;
  };
  totales: {
    piezas: number;
    kg_neto: string;
    kg_no_conforme: string;
    kg_scrap: string;
    /** null en Extrusión. */
    kg_entrada: string | null;
    kg_diferencia: string | null;
    metros: string;
    unidades: number;
    unidades_confeccionadas: number;
  };
  piezas: Pieza[];
  bobinas: BobinaConfeccionada[];
  cortes: Corte[];
  desperdicios: DesperdicioAparte[];
  paradas: Array<{ id: number; motivo: string; inicio: string; fin: string | null; minutos: number | null; usuario: string }>;
}

export interface DatosRenglon {
  operadores: string;
  hora_inicio: string | null;
  hora_fin: string | null;
  scrap_kg: string | null;
  scrap_tipo: TipoDesperdicio;
  scrap_motivo: string;
  observaciones: string;
  /** Último renglón que mostraba la hoja, para notar si otra persona anotó lo mismo a la vez. */
  visto?: number;
}

export interface DatosPieza extends DatosRenglon {
  peso_bruto: string;
  peso_cono: string;
  peso_forro: string;
  unidades: number | null;
  etiquetado: boolean;
  conforme: boolean;
  defecto: string;
  bobina_entrada: string;
  peso_entrada: string | null;
  metros: string | null;
}

export type DatosSalida = Pick<DatosPieza, "peso_bruto" | "peso_cono" | "peso_forro" | "etiquetado" | "conforme" | "defecto">;

export interface DatosCorte extends Omit<DatosRenglon, "scrap_kg"> {
  bobina: string;
  peso: string;
  salidas: DatosSalida[];
}

export interface DatosBobina extends DatosRenglon {
  bobina: string;
  peso: string | null;
  unidades: number;
}
