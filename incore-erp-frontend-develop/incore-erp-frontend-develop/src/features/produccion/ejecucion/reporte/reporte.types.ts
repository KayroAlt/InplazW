/** Tipos de la API /produccion/ejecucion/{id}/reporte/. Los kg llegan como texto con dos decimales. */
import type { IdBasico, Maquina } from "../../programacion/programacion.types";
import type { Entrega } from "../../wip/wip.types";
import type { Operacion, PasoId } from "../ejecucion.types";

/** Lo de una jornada, un turno y un operador. Turno y operador van vacíos si se anotó desde Ejecución. */
export interface Renglon {
  fecha: string;
  turno: string;
  operadores: string;
  bultos: number;
  unidades: string | null;
  /** null si hay registros en unidades sin peso. Incluye lo no conforme. */
  kg: string | null;
  no_conforme: string | null;
  desperdicio: string | null;
}

export interface Parada {
  id: number;
  motivo: string;
  inicio: string;
  fin: string | null;
  /** null si sigue detenida. */
  minutos: number | null;
  usuario: string;
}

/** Kg de un tipo; «con_defecto» son las bobinas y paquetes no conformes. */
export interface TipoDesperdicio {
  tipo: "color_malo" | "recorte" | "otro" | "con_defecto" | "fuera_de_ruta";
  nombre: string;
  /** null si hay registros en unidades sin peso. */
  kg: string | null;
}

export interface AreaReporte {
  id: number;
  clave: string;
  etapa: string;
  estado: Operacion["estado"];
  equipo: Maquina;
  /** Solo si es distinta de la que se usó. */
  maquina_programada: Maquina | null;
  iniciada_en: string | null;
  finalizada_en: string | null;
  detenida: boolean;
  unidades_producidas: string | null;
  /** El área que sigue o, en la última, Almacenes. */
  destino: string;
  calidad: Operacion["calidad_final"];
  /** En la primera área es la mezcla; null si no se controló. */
  kg_recibido: string | null;
  kg_producido: string | null;
  kg_no_conforme: string | null;
  kg_desperdicio: string | null;
  /** Vacío si no hubo. */
  desperdicio_tipos: TipoDesperdicio[];
  kg_por_entregar: string | null;
  /** null en la primera área. Negativo si se anotó más de lo recibido. */
  kg_por_procesar: string | null;
  produccion: Renglon[];
  traspasos: Entrega[];
  paradas: Parada[];
  notas: string[];
}

export type ClaveParte = "almacenes" | "camino_almacenes" | "por_aclarar" | "area" | "camino" | "de_paso" | "desperdicio" | "diferencias" | "sobrante";

export interface Cuadre {
  /** Kg que entraron a la primera área. */
  entrada: string;
  /** false: no se controló la mezcla y se parte de lo anotado. */
  es_mezcla: boolean;
  partes: Array<{ clave: ClaveParte; nombre: string; kg: string }>;
  /** Negativo si se anotó más de lo recibido. */
  sin_cuadrar: string;
}

export interface ReporteId extends Pick<IdBasico, "orden_produccion" | "pedido" | "producto" | "objetivo" | "kg_objetivo" | "ruta"> {
  paso: PasoId;
  paso_label: string;
  generado_en: string;
  /** Conforme de la última área; null si no tiene peso. */
  kg_terminado: string | null;
  kg_falta: string | null;
  porcentaje: number | null;
  /** Lo que Almacenes aceptó. */
  kg_almacenes: string | null;
  /** null si no entró nada o si hay registros sin peso. */
  cuadre: Cuadre | null;
  /** Mezcla que salió de un lado y no llegó entera al otro: no entró a Extrusión, así que no está en el cuadre. */
  mezcla_faltante?: Array<{ kg: string; referencia: string; destino: string; motivo: string }>;
  /** De todas las áreas: suma lo mismo que «Desperdicio» en el cuadre. */
  desperdicio_tipos: TipoDesperdicio[];
  areas: AreaReporte[];
}
