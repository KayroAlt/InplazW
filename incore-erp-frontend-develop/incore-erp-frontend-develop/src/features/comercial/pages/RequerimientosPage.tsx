//////////////////////////
//COMPONENTE PADRE
//Guarda todos los datos del formulario
//Decide que paso mostrar step1, ....
/////////////////////////
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Search, UserPlus } from "lucide-react";
import { useNavigate, useSearchParams } from "react-router-dom";
import Toast from "@/components/ui/Toast";
import { api } from "@/api/api.config";
import { especificacionesProductoApi, cotizacionesVersionesApi, cotizacionesDetallesApi } from "@/features/comercial/comercial.api";
import {
  useCuentasComerciales,
  useFormalizarCotizacionDesdeWizard,
  useCotizacionVersion,
  useCotizacion,
  useSolicitudComercial,
  useUbicacionesCuentaComercial,
  useUpdateCotizacionVersion,
  useCrearCotizacionVersion,
} from "@/features/comercial/comercial.hooks";

import CotizacionModal, {
  type CotizacionFormData,
} from "@/features/comercial/cotizaciones/CotizacionModal";

import type {
  CuentaComercial,
  MaterialProducto,
  Opacidad,
  PrioridadSolicitud,
  TipoImpresion,
  TratamientoAcabadoEspecial,
  TratamientoImpresion,
  TipoSello,
  TipoTroquel,
  PosicionImpresion,
  VarianteColorSolicitadaCreate,
  TipoCapa,
  CaraImpresion,
  TipoPestana,
  TipoLugarEntrega,
  DepartamentoBolivia,
  SucursalEntrega,
} from "../comercial.types";
import {
  useProductosCategorias,
} from "@/features/productos/productos.hooks";
import {
  useMaterialesCotizador,
  useTarifasImpresion,
  useMargenesComerciales,
  useParametrosCotizador,
} from "@/features/cotizador/cotizador.hooks";
import type { MaterialCotizador, TarifaImpresion } from "@/features/cotizador/cotizador.types";
import type { ProductType } from "@/features/comercial/comercial.types";
import RequerimientoStepBusquedaProducto from "../components/requerimientos/RequerimientoStepBusquedaProducto";
import RequerimientoStepDetalles from "../components/requerimientos/RequerimientoStepDetalles";
import RequerimientoStepEntrega from "../components/requerimientos/RequerimientoStepEntrega";
import RequerimientoStepConfirmacion from "../components/requerimientos/RequerimientoStepConfirmacion";
import RequerimientoNavigation from "../components/requerimientos/RequerimientoNavigation";
import ProductoConfirmacionModal from "../components/requerimientos/ProductoConfirmacionModal";

import type {
  ProductoBusquedaResultado,
  FormalizarCotizacionWizardPayload,
} from "@/features/comercial/comercial.types";

import type { EvaluarViabilidadPayload, EvaluarViabilidadResponse } from "@/features/viabilidad/viabilidad.types";
import { useEvaluarViabilidad } from "@/features/viabilidad/viabilidad.hook";
import { viabilidadApi } from "@/features/viabilidad/viabilidad.api";

import ViabilidadAnalizando from "@/features/viabilidad/requerimientos/ViabilidadAnalizando";
import ViabilidadResultado from "@/features/viabilidad/requerimientos/ViabilidadResultado";
import RequerimientoStepProducto from "@/features/comercial/components/requerimientos/RequerimientoStepProducto";
import ProductoComercialWizardModal from "@/features/productos/ProductoComercialWizardModal";
import NuevaCuentaComercialWizard from "../components/NuevaCuentaComercialWizard";
import OfertaComercialDetalle from "../components/ofertas/OfertaComercialDetalle";
import CatalogoOfertaModal from "../components/ofertas/CatalogoOfertaModal";
import RegistrarEnvioComercialModal, { type MedioEnvioComercial } from "../components/ofertas/RegistrarEnvioComercialModal";
import OfertaCondicionesForm, { type OfertaCondiciones } from "../components/ofertas/OfertaCondicionesForm";
import OfertaSeguimientoTimeline from "../components/ofertas/OfertaSeguimientoTimeline";
import RegistrarComunicacionModal from "../components/RegistrarComunicacionModal";
import NuevaActividadModal from "../components/actividades/NuevaActividadModal";
import NuevaOfertaModal from "../components/ofertas/NuevaOfertaModal";
export type RequirementStep = 1 | 2 | 3 | 4 | 5;

type CotizacionLineaBorrador = NonNullable<FormalizarCotizacionWizardPayload["detalles"]>[number] & {
  key: string;
  nombre: string;
  codigo: string;
  archivo_color_impresion?: File | null;
  persistida?: boolean;
  backendDetailId?: number;
  // Resultado de la preevaluación local. Solo se usa para controlar acciones
  // antes de persistir la línea; nunca se envía como dato del backend.
  resultado_viabilidad?: "viable" | "no_viable" | "pendiente" | string | null;
  // Motivos técnicos concretos de la preevaluación, solo para informar al usuario.
  detalle_viabilidad?: string[];
  // Parámetros de cotización configurados por línea.
  cotizador_margen_id?: string;
  cotizador_mano_obra_kg?: string;
  cotizador_costos_indirectos_kg?: string;
  cotizador_factura?: boolean;
  peso_unitario_kg?: string | null;
  peso_total_kg?: string | null;
};

const nombresProcesosViabilidad: Record<string, string> = {
  extrusion: "Extrusión",
  flexografia: "Flexografía",
  confeccion: "Confección",
};

function formatearValorViabilidad(valor: unknown): string {
  if (valor == null || valor === "") return "No especificado";
  if (typeof valor === "object") {
    const rango = valor as { min?: unknown; max?: unknown };
    if ("min" in rango || "max" in rango) {
      return `${rango.min ?? "—"} a ${rango.max ?? "—"}`;
    }
    return JSON.stringify(valor);
  }
  return String(valor);
}

function obtenerDetalleProblemasViabilidad(
  resultado: EvaluarViabilidadResponse | null,
): string[] {
  if (!resultado || (resultado.estado_global ?? (resultado.viable_global ? "viable" : "no_viable")) !== "no_viable") return [];

  const problemas: string[] = [];
  for (const proceso of resultado.procesos_no_viables ?? []) {
    const detalle = resultado.resultados_por_proceso?.[proceso];
    const maquinas = [
      ...(detalle?.resultados_evaluacion ?? detalle?.resultados ?? []),
      ...(detalle?.no_viables ?? []),
    ];
    let encontroCriterio = false;

    for (const maquina of maquinas) {
      const criterios = maquina.criterios ?? maquina.criterios_evaluados ?? [];
      for (const criterio of criterios) {
        if (criterio.cumple !== false) continue;
        encontroCriterio = true;
        const nombreCriterio = criterio.criterio
          .replaceAll("_", " ")
          .replace(/^./, (letra) => letra.toUpperCase());
        const valores = criterio.valor_solicitado != null || criterio.valor_capacidad != null
          ? ` (solicitado: ${formatearValorViabilidad(criterio.valor_solicitado)}; capacidad: ${formatearValorViabilidad(criterio.valor_capacidad)})`
          : "";
        const equipo = maquina.equipo ? `${maquina.equipo} · ` : "";
        problemas.push(`${nombresProcesosViabilidad[proceso.toLowerCase()] ?? proceso}: ${equipo}${nombreCriterio}. ${criterio.mensaje ?? "No cumple la capacidad técnica registrada."}${valores}`);
      }
    }

    if (!encontroCriterio) {
      problemas.push(`${nombresProcesosViabilidad[proceso.toLowerCase()] ?? proceso}: no se encontró una máquina con capacidad compatible para este proceso.`);
    }
  }

  return [...new Set(problemas)];
}

function extraerMaterialesCotizador(data: unknown): MaterialCotizador[] {
  if (Array.isArray(data)) return data as MaterialCotizador[];
  if (
    data &&
    typeof data === "object" &&
    "results" in data &&
    Array.isArray(data.results)
  ) {
    return data.results as MaterialCotizador[];
  }
  return [];
}

function normalizarClaveCotizador(valor: unknown): string {
  return String(valor ?? "")
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .trim()
    .toLocaleLowerCase("es");
}

function resolverMaterialCotizador(
  especificacion: Record<string, unknown> | undefined,
  materiales: MaterialCotizador[],
): MaterialCotizador | undefined {
  const materialId = Number(especificacion?.material_cotizador ?? 0);
  const vinculado = materiales.find((item) => item.id === materialId && item.activo);
  if (vinculado) return vinculado;

  // Algunas versiones históricas no tienen material_cotizador_id. En ese caso
  // se usa el material de color solo si color y tipo de polímero coinciden de
  // forma exacta y el resultado es único; nunca se elige una tarifa ambigua.
  const color = normalizarClaveCotizador(especificacion?.color_bolsa);
  const tipoMaterial = normalizarClaveCotizador(especificacion?.material);
  if (!color) return undefined;

  const coincidencias = materiales.filter((item) =>
    item.activo &&
    item.categoria === "COLOR" &&
    normalizarClaveCotizador(item.nombre) === color &&
    (!tipoMaterial || normalizarClaveCotizador(item.tipo_material) === tipoMaterial),
  );
  return coincidencias.length === 1 ? coincidencias[0] : undefined;
}

interface PesosProductoResponse {
  peso_unitario_kg: string | null;
  peso_total_kg: string | null;
}

interface CotizacionMetaBorrador extends CotizacionFormData {
  prioridad: PrioridadSolicitud;
  fechaEntrega: string;
  lugarEntrega: string;
  tipoLugarEntrega: TipoLugarEntrega;
  departamentoEntrega: DepartamentoBolivia | "";
  empresaTransporte: string;
  sucursalEntrega: SucursalEntrega | "";
}

function importeLineaCotizacion(linea: CotizacionLineaBorrador) {
  return Number(linea.peso_kg || 0) * Number(linea.precio_lista || 0) * (1 - Number(linea.descuento_porcentaje || 0) / 100);
}

function numeroOfertaDesdeSolicitud(solicitudId: number) {
  return `REQ-${String(solicitudId).padStart(3, "0")}`;
}

const condicionesVacias = (): OfertaCondiciones => ({
  forma_pago: "Contado", validez_dias: "10", plazo_entrega_dias: "15",
  tipo_dias: "calendario", inicio_plazo: "confirmacion",
  fecha_entrega_comprometida: "", tipo_lugar_entrega: "casa_matriz",
  departamento_destino: "LP", ciudad_destino: "", ubicacion_cliente: "",
  sucursal_inplaz: "", observaciones_comerciales: "",
});

function fechaMasDias(fecha: Date, dias: number) {
  const resultado = new Date(fecha);
  resultado.setDate(resultado.getDate() + dias);
  return `${resultado.getFullYear()}-${String(resultado.getMonth() + 1).padStart(2, "0")}-${String(resultado.getDate()).padStart(2, "0")}`;
}

function recordatorioInicial() {
  const fecha = new Date();
  fecha.setDate(fecha.getDate() + 1);
  fecha.setHours(9, 0, 0, 0);
  return {
    fecha: `${fecha.getFullYear()}-${String(fecha.getMonth() + 1).padStart(2, "0")}-${String(fecha.getDate()).padStart(2, "0")}`,
    hora: "09:00",
  };
}

export default function RequerimientosPage() {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const cotizacionVersionId = Number(searchParams.get("cotizacion_version_id") || 0);
  const [vistaOferta, setVistaOferta] = useState<"seleccion_cliente" | "detalle_oferta">(cotizacionVersionId ? "detalle_oferta" : "seleccion_cliente");
  const [pestañaOferta, setPestañaOferta] = useState<"productos" | "condiciones" | "seguimiento">("productos");
  const [condicionesOferta, setCondicionesOferta] = useState<OfertaCondiciones>(condicionesVacias);
  const [fechaRegistroTemporal, setFechaRegistroTemporal] = useState(() => new Date().toISOString());
  const [versionActivaId, setVersionActivaId] = useState<number | null>(cotizacionVersionId || null);
  const [ofertaPersistida, setOfertaPersistida] = useState<{ numero: string; version: number; estado: string; cotizacion: number } | null>(null);
  const [accionComercial, setAccionComercial] = useState<"aceptar" | "rechazar" | "cerrar" | null>(null);
  const [mostrarActividadOferta, setMostrarActividadOferta] = useState(false);
  const [evidenciaRegistrada, setEvidenciaRegistrada] = useState<{ medio: string; detalle: string; archivo?: string | null } | null>(null);
  const idVersionConsultada = cotizacionVersionId || versionActivaId;
  const { data: versionEnEdicion } = useCotizacionVersion(idVersionConsultada || 0);
  const { data: cotizacionEnEdicion } = useCotizacion(versionEnEdicion?.cotizacion || 0);
  const { data: solicitudEnEdicion } = useSolicitudComercial(cotizacionEnEdicion?.solicitud_comercial || 0);
  const actualizarVersion = useUpdateCotizacionVersion();
  const crearVersionCotizacion = useCrearCotizacionVersion();
  const [step, setStep] = useState<RequirementStep>(1);
  const materialesCotizadorQuery = useMaterialesCotizador(true);
  const { data: tarifasImpresion = [] } = useTarifasImpresion();
  const { data: margenesCotizador = [] } = useMargenesComerciales();
  const { data: parametrosCotizador = [] } = useParametrosCotizador();
  const parametroManoObra = parametrosCotizador.find((item) => item.codigo === "mano_obra");
  const parametroCostosIndirectos = parametrosCotizador.find((item) => item.codigo === "costos_indirectos");
  /*
   * Cliente
   */
  const [cuentaComercialId, setCuentaComercialId] =
    useState<number | null>(null);
  const { data: ubicacionesCliente = [] } = useUbicacionesCuentaComercial(cuentaComercialId || 0);
  const [buscarCliente, setBuscarCliente] = useState("");
  const [mostrarSugerenciasCliente, setMostrarSugerenciasCliente] = useState(false);
  const [mostrarNuevoCliente, setMostrarNuevoCliente] = useState(false);
  const [mostrarCatalogo, setMostrarCatalogo] = useState(false);

  /**
   * Viabilidad
   */
  const [resultadoViabilidad, setResultadoViabilidad] =
    useState<EvaluarViabilidadResponse | null>(null)

  const [errorViabilidad, setErrorViabilidad] =
    useState<string | null>(null);
  const [resultadoViabilidadPrevia, setResultadoViabilidadPrevia] =
    useState<EvaluarViabilidadResponse | null>(null);
  const [errorViabilidadPrevia, setErrorViabilidadPrevia] =
    useState<string | null>(null);
  const [evaluandoViabilidadPrevia, setEvaluandoViabilidadPrevia] =
    useState(false);
  const solicitudViabilidadPrevia = useRef(0);
  /**
   * Análisis viabilidad
   */
  const [analizandoViabilidad, setAnalizandoViabilidad] =
    useState(false);

  /*
   * Producto
   */
  const [product, setProduct] =
    useState<ProductType>(null);

  /**
   * Cotizacion
   */
  const [mostrarCotizacion, setMostrarCotizacion] = useState(false);
  const [mostrarEnvioModal, setMostrarEnvioModal] = useState(false);
  const [medioEnvio, setMedioEnvio] = useState<MedioEnvioComercial>("whatsapp");
  const [detalleEnvio, setDetalleEnvio] = useState("");
  const [archivoEnvio, setArchivoEnvio] = useState<File | null>(null);
  const [recordatorioEnvio, setRecordatorioEnvio] = useState(true);
  const [fechaRecordatorioEnvio, setFechaRecordatorioEnvio] = useState(() => recordatorioInicial().fecha);
  const [horaRecordatorioEnvio, setHoraRecordatorioEnvio] = useState(() => recordatorioInicial().hora);
  const [errorEnvio, setErrorEnvio] = useState("");
  const [ultimaVersionCotizacion, setUltimaVersionCotizacion] = useState<number | null>(null);
  const [lineasCotizacion, setLineasCotizacion] = useState<CotizacionLineaBorrador[]>([]);
  const actualizarPesosLinea = useCallback(
    (lineaKey: string, pesos: PesosProductoResponse | null) => {
      setLineasCotizacion((items) =>
        items.map((item) =>
          item.key === lineaKey
            ? {
              ...item,
              peso_unitario_kg: pesos?.peso_unitario_kg ?? null,
              peso_kg: pesos?.peso_total_kg ?? null,
            }
            : item
        )
      );
    },
    []
  );
  // Recalcula el precio unitario con la fórmula del Cotizador. Las versiones
  // históricas sin relación explícita pueden resolver el material por color y
  // polímero únicamente si la coincidencia es exacta y no ambigua.
  useEffect(() => {
    if (!materialesCotizadorQuery.data || !margenesCotizador.length) return;

    setLineasCotizacion((actuales) => {
      let huboCambios = false;
      const nuevas = actuales.map((linea) => {
        const especificacion = linea.especificacion as unknown as Record<string, unknown> | undefined;
        const material = resolverMaterialCotizador(especificacion, materialesCotizadorQuery.data);
        const margen = margenesCotizador.find((item) => String(item.id) === String(linea.cotizador_margen_id));
        const pesoTotal = Number(linea.peso_kg ?? linea.peso_total_kg ?? 0);
        const cantidad = Number(linea.cantidad || 0);
        const unidad = String(linea.unidad_comercial).toLowerCase();
        const kilosCotizados = unidad === "kg" ? cantidad : pesoTotal;

        if (!material || !margen || !kilosCotizados || !cantidad) return linea;

        const impresion = especificacion?.impresion === true;
        const cara = String(especificacion?.cara_impresion ?? "una_cara");
        const coloresA = Number(especificacion?.colores_cara_a ?? 0);
        const coloresB = Number(especificacion?.colores_cara_b ?? 0);
        const tarifaPorColores = (colores: number): number | null => {
          if (!Number.isFinite(colores) || colores < 1) return null;

          const categoria =
            colores <= 2 ? "1" :
              colores === 3 ? "3" :
                colores === 4 ? "4" :
                  "FULL";

          const tarifa = tarifasImpresion.find(
            (item: TarifaImpresion) =>
              item.activo && item.categoria_colores === categoria
          );

          return tarifa ? Number(tarifa.costo_por_kg) : null;
        };
        const tarifaA = impresion ? tarifaPorColores(coloresA) : 0;
        const tarifaB = impresion && cara === "dos_caras" ? tarifaPorColores(coloresB) : 0;

        // No calcular un precio parcial si falta una tarifa configurada.
        if (tarifaA === null || tarifaB === null) return linea;
        const impresionKg = Number(tarifaA) + Number(tarifaB);
        const manoObra = Number(linea.cotizador_mano_obra_kg || parametroManoObra?.valor || 0);
        const indirectos = Number(linea.cotizador_costos_indirectos_kg || parametroCostosIndirectos?.valor || 0);
        const costoBase = Number(material.costo_por_kg) + impresionKg + manoObra + indirectos;

        let precioKg = costoBase * (1 + Number(margen.porcentaje) / 100);
        if (linea.cotizador_factura) {
          const factor = Number(parametrosCotizador.find((item) => item.codigo === "factor_factura")?.valor ?? 1);
          precioKg *= factor;
        }
        // La cotización se expresa por unidad comercial: kg conserva Bs/kg;
        // unidad/bobina convierte usando el peso unitario calculado.
        const pesoUnitario = Number(linea.peso_unitario_kg ?? (pesoTotal / cantidad));
        const precioUnitario = unidad === "kg" ? precioKg : precioKg * pesoUnitario;
        if (!Number.isFinite(precioUnitario) || precioUnitario <= 0) return linea;
        const precioFormateado = precioUnitario.toFixed(2);
        if (linea.precio_lista === precioFormateado) return linea;
        huboCambios = true;
        return { ...linea, precio_lista: precioFormateado };
      });
      return huboCambios ? nuevas : actuales;
    });
  }, [materialesCotizadorQuery.data, tarifasImpresion, margenesCotizador, parametrosCotizador, parametroManoObra?.valor, parametroCostosIndirectos?.valor, lineasCotizacion]);

  const [datosCotizacion, setDatosCotizacion] = useState<CotizacionMetaBorrador | null>(null);

  /*
   * Selección de producto del catálogo
   */
  const [productoSeleccionado, setProductoSeleccionado] =
    useState<ProductoBusquedaResultado | null>(null);
  const [modoCatalogoExistente, setModoCatalogoExistente] = useState(false);

  const [esProductoNuevo, setEsProductoNuevo] =
    useState(false);

  const [showConfirmacionModal, setShowConfirmacionModal] =
    useState(false);
  /*
   * Características generales
   */

  /**
   * Evaluar viabilidad
   */
  const evaluarViabilidad = useEvaluarViabilidad();

  /**
   * Crear Solicitud comercial - cotización
   */
  const formalizarCotizacion = useFormalizarCotizacionDesdeWizard();

  /*CREAR PRODUCTO NUEVO
  */
  const [mostrarNuevoProducto, setMostrarNuevoProducto] = useState(false);
  /*
   * Características generales
   */
  const [descripcion, setDescripcion] =
    useState("");

  const [material, setMaterial] =
    useState<MaterialProducto>("PEBD");

  const [materialCotizadorId, setMaterialCotizadorId] =
    useState<number | null>(null);

  const [micraje, setMicraje] =
    useState("");

  const [colorBolsa, setColorBolsa] =
    useState("");

  const [variantesColor, setVariantesColor] =
    useState<VarianteColorSolicitadaCreate[]>([]);

  const [opacidad, setOpacidad] =
    useState<Opacidad>("media");

  const [
    tratamientosAcabadosEspeciales,
    setTratamientosAcabadosEspeciales,
  ] = useState<TratamientoAcabadoEspecial[]>([]);

  /*
   * Impresión
   */
  const [impresion, setImpresion] =
    useState(false);

  const [colorImpresion, setColorImpresion] =
    useState("");
  const [archivoColorImpresion, setArchivoColorImpresion] = useState<File | null>(null);

  const [tipoImpresion, setTipoImpresion] =
    useState<TipoImpresion>("corrida");

  const [tratamientoImpresion, setTratamientoImpresion] =
    useState<TratamientoImpresion>("solido");

  const [posicionImpresion, setPosicionImpresion] =
    useState<PosicionImpresion>("centrada");

  const [distanciaImpresionSuperior, setDistanciaImpresionSuperior] =
    useState("");

  const [distanciaImpresionInferior, setDistanciaImpresionInferior] =
    useState("");

  const [distanciaImpresionIzquierda, setDistanciaImpresionIzquierda] =
    useState("");

  const [distanciaImpresionDerecha, setDistanciaImpresionDerecha] =
    useState("");

  const [otrasCaracteristicas, setOtrasCaracteristicas] =
    useState("");

  const [caraImpresion, setCaraImpresion] =
    useState<CaraImpresion | "">("");

  const [capas, setCapas] =
    useState<TipoCapa | "">("");

  /*
   * Características de bolsa
   */
  const [anchoDoblado, setAnchoDoblado] =
    useState("");

  const [anchoDesdoblado, setAnchoDesdoblado] =
    useState("");

  const [largoDoblado, setLargoDoblado] =
    useState("");

  const [largoDesdoblado, setLargoDesdoblado] =
    useState("");

  const [fuelle, setFuelle] =
    useState(false);

  const [fuelleIzquierdo, setFuelleIzquierdo] =
    useState("");

  const [fuelleDerecho, setFuelleDerecho] =
    useState("");

  const [fuelleInferior, setFuelleInferior] =
    useState("");

  const [fuelleSuperior, setFuelleSuperior] =
    useState("");

  const [tipoTroquel, setTipoTroquel] =
    useState<TipoTroquel | "">("");

  const [tipoSello, setTipoSello] =
    useState<TipoSello>("fondo");

  const [tipoPestana, setTipoPestana] =
    useState<TipoPestana | "">("sin_pestana")

  const [aptoAlimento, setAptoAlimento] =
    useState(false);

  /**
   * CARACTERISTICAS DE LA BOBINA
   * 
   *  */
  const [anchoBobina, setAnchoBobina] = useState("");
  const [diametro, setDiametro] = useState("");
  const [diametroNucleo, setDiametroNucleo] = useState("");
  const [tipoNucleo, setTipoNucleo] = useState("");
  const [peso, setPeso] = useState("");
  const [longitud, setLongitud] = useState("");
  /*
 * Entrega
 */
  const [cantidadUnidades, setCantidadUnidades] = useState("");
  const [cantidadKg, setCantidadKg] = useState("");

  const [prioridad, setPrioridad] =
    useState<PrioridadSolicitud>("normal");

  const [fechaEntrega, setFechaEntrega] = useState("");
  const [lugarEntrega, setLugarEntrega] = useState("");

  const [tipoLugarEntrega, setTipoLugarEntrega] =
    useState<TipoLugarEntrega>("casa_matriz");

  const [departamentoEntrega, setDepartamentoEntrega] =
    useState<DepartamentoBolivia | "">("");

  const [empresaTransporte, setEmpresaTransporte] =
    useState("");

  const [sucursalEntrega, setSucursalEntrega] =
    useState<SucursalEntrega | "">("");

  const [observaciones, setObservaciones] = useState("");

  //TOAST
  const [toast, setToast] = useState(false);
  const [toastTitle, setToastTitle] = useState("");
  const [toastDescription, setToastDescription] = useState("");

  const mostrarToast = (title: string, description: string) => {
    setToastTitle(title);
    setToastDescription(description);
    setToast(true);
  };

  useEffect(() => {
    if (cotizacionVersionId) setVersionActivaId(cotizacionVersionId);
  }, [cotizacionVersionId]);

  useEffect(() => {
    if (!versionEnEdicion || !cotizacionEnEdicion || !solicitudEnEdicion) return;
    setCuentaComercialId(solicitudEnEdicion.solicitud.cuenta_comercial);
    setOfertaPersistida({ numero: cotizacionEnEdicion.numero || numeroOfertaDesdeSolicitud(solicitudEnEdicion.solicitud.id), version: versionEnEdicion.version, estado: versionEnEdicion.estado, cotizacion: versionEnEdicion.cotizacion });
    setFechaRegistroTemporal(versionEnEdicion.created_at);
    const diasValidezExistentes = cotizacionEnEdicion.fecha_vencimiento
      ? Math.max(1, Math.ceil((new Date(`${cotizacionEnEdicion.fecha_vencimiento}T12:00:00`).getTime() - new Date(versionEnEdicion.created_at).getTime()) / 86400000))
      : null;
    setCondicionesOferta({
      forma_pago: versionEnEdicion.forma_pago || "Contado",
      validez_dias: String(versionEnEdicion.validez_dias ?? diasValidezExistentes ?? 10),
      plazo_entrega_dias: String(versionEnEdicion.plazo_entrega_dias ?? 15),
      tipo_dias: versionEnEdicion.tipo_dias || "calendario",
      inicio_plazo: versionEnEdicion.inicio_plazo || "confirmacion",
      fecha_entrega_comprometida: versionEnEdicion.fecha_entrega_comprometida || solicitudEnEdicion.solicitud.fecha_entrega || "",
      tipo_lugar_entrega: versionEnEdicion.tipo_lugar_entrega || solicitudEnEdicion.solicitud.tipo_lugar_entrega || "casa_matriz",
      departamento_destino: versionEnEdicion.departamento_destino || solicitudEnEdicion.solicitud.departamento_entrega || "LP",
      ciudad_destino: versionEnEdicion.ciudad_destino || "",
      ubicacion_cliente: versionEnEdicion.ubicacion_cliente ? String(versionEnEdicion.ubicacion_cliente) : "",
      sucursal_inplaz: versionEnEdicion.sucursal_inplaz || (solicitudEnEdicion.solicitud.sucursal_entrega === "montes" ? "La Paz · Montes" : solicitudEnEdicion.solicitud.sucursal_entrega === "sucursal_santa_cruz" ? "Santa Cruz · Av. Paragua" : ""),
      observaciones_comerciales: versionEnEdicion.observaciones_comerciales || solicitudEnEdicion.solicitud.observaciones || "",
    });
    setDatosCotizacion((actual) => actual ?? {
      cantidad: "",
      moneda: versionEnEdicion.moneda,
      precioLista: "",
      descuentoPorcentaje: "0",
      precioUnitario: "0.00",
      precioTotal: versionEnEdicion.precio_total,
      fechaVencimiento: cotizacionEnEdicion.fecha_vencimiento || "",
      observaciones: "",

      prioridad: solicitudEnEdicion.solicitud.prioridad,
      fechaEntrega: solicitudEnEdicion.solicitud.fecha_entrega || "",
      lugarEntrega: solicitudEnEdicion.solicitud.lugar_entrega || "",

      tipoLugarEntrega: solicitudEnEdicion.solicitud.tipo_lugar_entrega,
      departamentoEntrega: solicitudEnEdicion.solicitud.departamento_entrega || "CB",
      empresaTransporte: solicitudEnEdicion.solicitud.empresa_transporte || "",
      sucursalEntrega: solicitudEnEdicion.solicitud.sucursal_entrega || "montes",

      observacionesSolicitud: solicitudEnEdicion.solicitud.observaciones,
    });
    const solicitud = solicitudEnEdicion.solicitud;

    setTipoLugarEntrega(solicitud.tipo_lugar_entrega || "casa_matriz");
    setDepartamentoEntrega(solicitud.departamento_entrega || "");
    setEmpresaTransporte(solicitud.empresa_transporte || "");
    setSucursalEntrega(solicitud.sucursal_entrega || "");
    setLugarEntrega(solicitud.lugar_entrega || "");
    setFechaEntrega(solicitud.fecha_entrega || "");
    setPrioridad(solicitud.prioridad);
    setObservaciones(solicitud.observaciones || "");
  }, [versionEnEdicion, cotizacionEnEdicion, solicitudEnEdicion]);

  useEffect(() => {
    if (!versionEnEdicion || !solicitudEnEdicion) return;
    const lines = (solicitudEnEdicion.productosCotizados ?? [])
      .filter((item) => item.cotizacionVersion.id === versionEnEdicion.id)
      .map((item): CotizacionLineaBorrador => {
        const esBobina = Boolean(item.especificacionProductoSolicitadoVersion?.especificacionBobina)
          || (item.categoria?.nombre || "").toLocaleLowerCase().includes("bobina");
        return {
          key: `version-${item.cotizacionDetalle.id}`,
          backendDetailId: item.cotizacionDetalle.id,
          persistida: true,
          tipo_producto: esBobina ? "bobina" : "bolsa",
          producto_version_id: item.productoVersion?.id,
          cantidad: String(item.cotizacionDetalle.cantidad),
          precio_lista: String(item.cotizacionDetalle.precio_lista ?? "0"),
          descuento_porcentaje: String(item.cotizacionDetalle.descuento_porcentaje ?? "0"),
          costo_estimado: item.cotizacionDetalle.costo_estimado,
          unidad_comercial: item.cotizacionDetalle.unidad_comercial || "unidad",
          venta_por: item.cotizacionDetalle.venta_por || (esBobina ? "bobina" : "bolsa"),
          peso_kg: item.cotizacionDetalle.peso_kg,
          peso_unitario_kg: item.cotizacionDetalle.peso_unitario_kg,
          nombre: item.producto?.nombre || `Producto solicitado · ${item.categoria?.nombre || "sin categoría"}`,
          codigo: item.producto?.codigo || "Sin código definitivo",
        };
      });
    if (lines.length) setLineasCotizacion((actual) => actual.length ? actual : lines);
  }, [versionEnEdicion, solicitudEnEdicion]);

  /*
   * Cliente seleccionado
   *
   * React Query reutiliza la información que ya
   * obtuvo RequerimientoStepCliente.
   */
  const { data: cuentas } =
    useCuentasComerciales();

  const cuentaSeleccionada = cuentas?.find(
    (cuenta) =>
      cuenta.id === cuentaComercialId,
  );
  const clientesFiltrados = (cuentas ?? []).filter((cuenta) => {
    const consulta = buscarCliente.trim().toLocaleLowerCase();
    if (!consulta) return true;
    const nombreCompleto = [cuenta.nombres, cuenta.apellido_paterno, cuenta.apellido_materno].filter(Boolean).join(" ");
    return [nombreCompleto, cuenta.razon_social, String(cuenta.codigo_cliente)].some((valor) => valor?.toLocaleLowerCase().includes(consulta));
  });
  const nombreVisibleCliente = (cuenta: CuentaComercial | null | undefined) => {
    if (!cuenta) return "Cliente seleccionado";
    const nombreCompleto = [cuenta.nombres, cuenta.apellido_paterno, cuenta.apellido_materno]
      .filter(Boolean)
      .join(" ")
      .trim();
    return [...new Set([nombreCompleto, cuenta.razon_social.trim()].filter(Boolean))].join(" · ") || `Cliente #${cuenta.codigo_cliente}`;
  };


  const iniciarPreparacionOferta = () => {
    if (!cuentaComercialId) {
      mostrarToast("Cliente requerido", "Selecciona un cliente para continuar.");
      return;
    }

    const datosBase: CotizacionMetaBorrador = {
      cantidad: "",
      moneda: "BOB",
      precioLista: "",
      descuentoPorcentaje: "0",
      precioUnitario: "0.00",
      precioTotal: "0.00",
      fechaVencimiento: "",
      observaciones: "",
      prioridad,
      fechaEntrega,
      lugarEntrega,
      tipoLugarEntrega,
      departamentoEntrega: departamentoEntrega || "CB",
      empresaTransporte,
      sucursalEntrega: sucursalEntrega || "montes",
    };

    setDatosCotizacion(datosBase);
    setCondicionesOferta(condicionesVacias());
    setFechaRegistroTemporal(new Date().toISOString());
    setPestañaOferta("productos");
    setVistaOferta("detalle_oferta");
  };

  const totalOferta = useMemo(
    () => lineasCotizacion.reduce((total, linea) => total + importeLineaCotizacion(linea), 0),
    [lineasCotizacion],
  );
  // Solo se puede registrar el envío directamente cuando todos los productos
  // nuevos tienen una evaluación automática favorable. Los no_viables (o sin
  // resultado) deben guardarse como borrador para revisión de Producción.
  const hayProductoNuevoSinViabilidadFavorable = lineasCotizacion.some((linea) => {
    if (linea.producto_version_id) return false;
    return linea.resultado_viabilidad?.trim().toLowerCase() !== "viable";
  });

  const guardarCondiciones = async () => {
    if (!condicionesOferta.fecha_entrega_comprometida) {
      mostrarToast("Fecha requerida", "Calcula o selecciona la fecha de entrega comprometida.");
      return;
    }
    const idVersion = versionActivaId || cotizacionVersionId;
    if (!idVersion) {
      mostrarToast("Condiciones guardadas", "Quedaron asociadas a la preparación y se persistirán al guardar la oferta con sus productos.");
      return;
    }
    try {
      await actualizarVersion.mutateAsync({
        id: idVersion,
        data: {
          forma_pago: condicionesOferta.forma_pago,
          validez_dias: Number(condicionesOferta.validez_dias) || null,
          plazo_entrega_dias: Number(condicionesOferta.plazo_entrega_dias) || null,
          tipo_dias: condicionesOferta.tipo_dias,
          inicio_plazo: condicionesOferta.inicio_plazo,
          fecha_entrega_comprometida: condicionesOferta.fecha_entrega_comprometida,
          tipo_lugar_entrega: condicionesOferta.tipo_lugar_entrega,
          departamento_destino: condicionesOferta.departamento_destino,
          ciudad_destino: condicionesOferta.ciudad_destino,
          ubicacion_cliente: condicionesOferta.ubicacion_cliente ? Number(condicionesOferta.ubicacion_cliente) : null,
          sucursal_inplaz: condicionesOferta.sucursal_inplaz,
          observaciones_comerciales: condicionesOferta.observaciones_comerciales,
        },
      });
      mostrarToast("Condiciones guardadas", "Las condiciones quedaron guardadas en esta versión de la oferta.");
    } catch (error: unknown) {
      const response = (error as { response?: { data?: Record<string, unknown> } })?.response?.data;
      const detail = response ? Object.values(response).flat().join(" ") : "";
      mostrarToast("Error al guardar", detail || (error instanceof Error ? error.message : "No se pudieron guardar las condiciones."));
    }
  };

  const prepararNuevaVersion = async () => {
    const cotizacionId = versionEnEdicion?.cotizacion || ofertaPersistida?.cotizacion;
    if (!cotizacionId) {
      mostrarToast("Oferta no disponible", "No se puede crear otra versión antes de que la oferta exista en el backend.");
      return;
    }
    const solicitudIdDestino = solicitudEnEdicion?.solicitud.id;
    if (!solicitudIdDestino) {
      mostrarToast("Solicitud no disponible", "No se pudo identificar la solicitud a la que pertenece la oferta.");
      return;
    }
    try {
      const resultado = await crearVersionCotizacion.mutateAsync({ cotizacionId, moneda: versionEnEdicion?.moneda || datosCotizacion?.moneda || "BOB" });
      setLineasCotizacion([]);
      setVersionActivaId(resultado.cotizacion_version);
      setOfertaPersistida((actual) => actual ? { ...actual, version: resultado.version, estado: resultado.estado, cotizacion: resultado.cotizacion } : actual);
      setPestañaOferta("productos");
      navigate(`/requerimientos/${solicitudIdDestino}?version=${resultado.cotizacion_version}`);
    } catch (error: unknown) {
      const response = (error as { response?: { data?: { mensaje?: string; detail?: string } } })?.response?.data;
      mostrarToast("No se pudo crear la versión", response?.mensaje || response?.detail || "La cotización no está disponible para versionado.");
    }
  };

  const { data: categorias = [] } =
    useProductosCategorias();

  const categoriaSeleccionada = categorias.find((categoria) => {
    if (product === "bag") {
      return categoria.nombre.toLowerCase() === "bolsas";
    }

    if (product === "roll") {
      return categoria.nombre.toLowerCase() === "bobinas";
    }

    return false;
  });

  /*
   * Navegación
   */
  const nextStep = () => {
    setStep(
      (current) =>
        Math.min(
          current + 1,
          5,
        ) as RequirementStep,
    );
  };

  const previousStep = () => {
    setStep(
      (current) =>
        Math.max(
          current - 1,
          1,
        ) as RequirementStep,
    );
  };


  /*
   * Manejo de selección de producto
   */
  const handleProductoSelect = (producto: ProductoBusquedaResultado) => {
    setProductoSeleccionado(producto);
  };

  const agregarProductoAlCarrito = (producto: ProductoBusquedaResultado) => {
    if (lineasCotizacion.some((linea) => linea.producto_version_id === producto.version_id)) {
      mostrarToast("Producto ya agregado", `${producto.producto_codigo} ya está en el carrito.`);
      return;
    }
    setModoCatalogoExistente(true);
    setEsProductoNuevo(false);
    setProductoSeleccionado(producto);
    setLineasCotizacion((actuales) => [...actuales, {
      key: `catalogo-${producto.version_id}`,
      tipo_producto: producto.especificacion_bobina ? "bobina" : "bolsa",
      producto_version_id: producto.version_id,
      // El cálculo automático necesita estos datos también para productos
      // agregados directamente desde el catálogo (no solo desde el wizard).
      especificacion: {
        material_cotizador: producto.material_cotizador ?? null,
        material: producto.material,
        color_bolsa: producto.color_bolsa,
        impresion: producto.impresion,
        cara_impresion: producto.cara_impresion ?? "una_cara",
        colores_cara_a: producto.colores_cara_a ?? null,
        colores_cara_b: producto.colores_cara_b ?? null,
      },
      cantidad: "",
      precio_lista: "",
      descuento_porcentaje: "0",
      costo_estimado: null,
      unidad_comercial: producto.unidad_medida,
      venta_por: producto.especificacion_bobina ? "bobina" : "bolsa",
      peso_kg: null,
      cotizador_margen_id: "",
      cotizador_mano_obra_kg: parametroManoObra?.valor ?? "",
      cotizador_costos_indirectos_kg: parametroCostosIndirectos?.valor ?? "",
      cotizador_factura: false,
      nombre: producto.producto_nombre,
      codigo: producto.producto_codigo,
    }]);
  };

  const continuarConfiguracionExistentes = () => {
    setDatosCotizacion((actual) => actual ?? {
      cantidad: "", moneda: "BOB", precioLista: "", descuentoPorcentaje: "0", precioUnitario: "0.00", precioTotal: "0.00",
      fechaVencimiento: "", observaciones: observaciones,
      prioridad, fechaEntrega, lugarEntrega, tipoLugarEntrega, departamentoEntrega: departamentoEntrega || "CB",
      empresaTransporte, sucursalEntrega: sucursalEntrega || "montes", observacionesSolicitud: observaciones,
    });
    setStep(4);
  };

  const cargarProductoExistente = (
    producto: ProductoBusquedaResultado
  ) => {

    setDescripcion(producto.producto_nombre);

    setMaterialCotizadorId(producto.material_cotizador ?? null);
    setMaterial(producto.material);

    setMicraje(
      producto.micraje?.toString() || ""
    );

    setCapas(
      producto.capas || ""
    );

    setImpresion(
      producto.impresion
    );


    // Si es bolsa
    if (
      producto.especificacion_bolsa
    ) {

      const bolsa =
        producto.especificacion_bolsa;

      setAnchoDoblado(
        bolsa.ancho_doblado?.toString() || ""
      );

      setLargoDoblado(
        bolsa.largo_doblado?.toString() || ""
      );

      setTipoTroquel(
        bolsa.tipo_troquel || ""
      );

      setTipoSello(
        bolsa.tipo_sello || "fondo"
      );
    }


    // Si es bobina
    if (
      producto.especificacion_bobina
    ) {

      const bobina =
        producto.especificacion_bobina;

      setAnchoBobina(
        bobina.ancho?.toString() || ""
      );

      setDiametro(
        bobina.diametro?.toString() || ""
      );

      setDiametroNucleo(
        bobina.diametro_nucleo?.toString() || ""
      );

      setPeso(
        bobina.peso?.toString() || ""
      );

      setLongitud(
        bobina.longitud?.toString() || ""
      );
    }
  };



  /*
  * CODIGO PARA NAVEGAR Y CONFIRMAR EL PRODUCTO EXISTENTE SELECCIONADO
  */
  const handleConfirmarProducto = () => {
    if (productoSeleccionado) {
      setEsProductoNuevo(false);
      cargarProductoExistente(productoSeleccionado);
    }

    setShowConfirmacionModal(false);
    setStep(4);
  };

  const handleBuscarOtroProducto = () => {
    setShowConfirmacionModal(false);
    setProductoSeleccionado(null);
  };

  const handleCrearProductoNuevo = () => {
    setMostrarCatalogo(false);
    setMostrarNuevoProducto(true);
  };

  const handleCrearCotizacion = async (
    data: CotizacionFormData
  ) => {
    try {
      if (!cuentaComercialId) {
        throw new Error("Debe seleccionar un cliente.");
      }
      if (!esProductoNuevo && !productoSeleccionado) {
        throw new Error("No se encontró la referencia técnica que se evaluó.");
      }
      if (esProductoNuevo && !categoriaSeleccionada) {
        throw new Error("No se encontró la categoría de producto seleccionada.");
      }
      if (esProductoNuevo && !materialCotizadorId) {
        throw new Error("Debe seleccionar un color o material del catálogo del Cotizador.");
      }

      const tipoProducto = product === "bag" ? "bolsa" : "bobina";
      const especificacion = esProductoNuevo ? {
        categoria_producto: categoriaSeleccionada!.id,
        material,
        material_cotizador: materialCotizadorId,
        capas: capas || "monocapa",
        apto_alimento: aptoAlimento,
        micraje: micraje || null,
        color_bolsa: colorBolsa,
        impresion,
        color_impresion: colorImpresion.split(",").map((color) => color.trim()).filter(Boolean),
        tipo_impresion: tipoImpresion,
        tratamiento_impresion: tratamientoImpresion,
        posicion_impresion: posicionImpresion,
        cara_impresion: caraImpresion,
        distancia_impresion_superior: distanciaImpresionSuperior || null,
        distancia_impresion_inferior: distanciaImpresionInferior || null,
        distancia_impresion_izquierda: distanciaImpresionIzquierda || null,
        distancia_impresion_derecha: distanciaImpresionDerecha || null,
        otras_caracteristicas: otrasCaracteristicas,
        opacidad,
        tratamientos_acabados_especiales: tratamientosAcabadosEspeciales,
      } : undefined;

      const especificacionBolsa = esProductoNuevo && tipoProducto === "bolsa" ? {
        ancho_doblado: anchoDoblado,
        ancho_desdoblado: anchoDesdoblado || null,
        largo_doblado: largoDoblado,
        largo_desdoblado: largoDesdoblado || null,
        fuelle,
        fuelle_izquierdo: fuelleIzquierdo || null,
        fuelle_derecho: fuelleDerecho || null,
        fuelle_inferior: fuelleInferior || null,
        fuelle_superior: fuelleSuperior || null,
        tipo_troquel: tipoTroquel || "normal",
        tipo_sello: tipoSello,
        pestana: tipoPestana || "sin_pestana",
        acabado_especial: tratamientosAcabadosEspeciales.join(","),
        otras_caracteristicas: otrasCaracteristicas,
      } : undefined;
      const especificacionBobina = esProductoNuevo && tipoProducto === "bobina" ? {
        ancho_doblado: anchoBobina,
        diametro: diametro || null,
        diametro_nucleo: diametroNucleo || null,
        longitud: longitud || null,
        tipo_nucleo: tipoNucleo,
        peso: peso || null,
        otras_caracteristicas: otrasCaracteristicas,
      } : undefined;
      const linea: CotizacionLineaBorrador = {
        key: `${Date.now()}-${Math.random()}`,
        tipo_producto: tipoProducto,
        producto_version_id: esProductoNuevo ? undefined : productoSeleccionado!.version_id,
        especificacion: esProductoNuevo ? especificacion : {
          material_cotizador: productoSeleccionado!.material_cotizador ?? null,
          impresion: productoSeleccionado!.impresion,
          cara_impresion: productoSeleccionado!.cara_impresion ?? "una_cara",
          colores_cara_a: productoSeleccionado!.colores_cara_a ?? null,
          colores_cara_b: productoSeleccionado!.colores_cara_b ?? null,
        },
        archivo_color_impresion: esProductoNuevo && impresion ? archivoColorImpresion : null,
        especificacion_bolsa: especificacionBolsa,
        especificacion_bobina: especificacionBobina,
        cantidad: data.cantidad,
        precio_lista: data.precioLista,
        descuento_porcentaje: data.descuentoPorcentaje || "0",
        costo_estimado: null,
        unidad_comercial: esProductoNuevo
          ? (tipoProducto === "bobina" ? "kg" : "unidad")
          : productoSeleccionado!.unidad_medida,
        venta_por: tipoProducto === "bobina" ? "bobina" : "bolsa",
        peso_kg: tipoProducto === "bobina" ? (peso || null) : null,
        cotizador_margen_id: "",
        cotizador_mano_obra_kg: parametroManoObra?.valor ?? "",
        cotizador_costos_indirectos_kg: parametroCostosIndirectos?.valor ?? "",
        cotizador_factura: false,
        nombre: esProductoNuevo
          ? descripcion.trim() || `Producto solicitado (${tipoProducto})`
          : productoSeleccionado!.producto_nombre,
        codigo: esProductoNuevo ? "Sin código definitivo" : productoSeleccionado!.producto_codigo,
        resultado_viabilidad: esProductoNuevo
          ? (resultadoViabilidad?.estado_global ?? (resultadoViabilidad?.viable_global === true ? "viable" : resultadoViabilidad?.viable_global === false ? "no_viable" : "pendiente"))
          : null,
        detalle_viabilidad: esProductoNuevo
          ? obtenerDetalleProblemasViabilidad(resultadoViabilidad)
          : [],
      };
      setLineasCotizacion((actuales) => [...actuales, linea]);
      setDatosCotizacion((actual) => actual ?? {
        ...data,
        prioridad,
        fechaEntrega,
        lugarEntrega,
        tipoLugarEntrega,
        departamentoEntrega: departamentoEntrega || "CB",
        empresaTransporte,
        sucursalEntrega: sucursalEntrega || "montes",
        observacionesSolicitud: observaciones,
      });
      const clienteId = cuentaComercialId;
      setMostrarCotizacion(false);
      resetWizard();
      setCuentaComercialId(clienteId);
    } catch (error: unknown) {
      console.error(
        "Error al crear cotización:",
        error
      );

      const apiMessage = (error as {
        response?: { data?: { mensaje?: string; detail?: string } };
      })?.response?.data?.mensaje || (error as {
        response?: { data?: { detail?: string } };
      })?.response?.data?.detail;

      mostrarToast(
        "Error",
        apiMessage ||
        (error instanceof Error ? error.message : "") ||
        "No se pudo crear la cotización."
      );
    }
  };

  const guardarCotizacion = async (envio?: { medio: "telefono" | "email" | "whatsapp" | "presencial" | "videollamada" | "otro"; detalle: string; recordatorio: boolean; fecha: string; hora: string }, evidencia?: File | null) => {
    let fechaRecordatorioIso: string | null = null;
    if (envio?.recordatorio) {
      if (!envio.fecha || !envio.hora) {
        setErrorEnvio("Completa la fecha y hora del recordatorio.");
        return;
      }
      const fechaProgramada = new Date(`${envio.fecha}T${envio.hora}:00`);
      if (Number.isNaN(fechaProgramada.getTime()) || fechaProgramada <= new Date()) {
        setErrorEnvio("El recordatorio debe programarse para una fecha y hora futuras.");
        return;
      }
      fechaRecordatorioIso = fechaProgramada.toISOString();
    }
    const lineasPendientes = lineasCotizacion.filter((linea) => !linea.persistida);
    if (!cuentaComercialId || !datosCotizacion || (!lineasPendientes.length && !(envio && versionActivaId))) return;
    try {
      const unidades = lineasPendientes
        .filter((linea) => linea.unidad_comercial === "unidad")
        .reduce((total, linea) => total + Number(linea.cantidad || 0), 0);
      const kilos = lineasPendientes
        .filter((linea) => linea.unidad_comercial === "kg")
        .reduce((total, linea) => total + Number(linea.cantidad || 0), 0);
      const condicionesPayload = {
        forma_pago: condicionesOferta.forma_pago,
        validez_dias: Number(condicionesOferta.validez_dias) || null,
        plazo_entrega_dias: Number(condicionesOferta.plazo_entrega_dias) || null,
        tipo_dias: condicionesOferta.tipo_dias,
        inicio_plazo: condicionesOferta.inicio_plazo,
        fecha_entrega_comprometida: condicionesOferta.fecha_entrega_comprometida || null,
        tipo_lugar_entrega: condicionesOferta.tipo_lugar_entrega,
        departamento_destino: condicionesOferta.departamento_destino,
        ciudad_destino: condicionesOferta.ciudad_destino,
        ubicacion_cliente: condicionesOferta.ubicacion_cliente ? Number(condicionesOferta.ubicacion_cliente) : null,
        sucursal_inplaz: condicionesOferta.sucursal_inplaz,
        observaciones_comerciales: condicionesOferta.observaciones_comerciales,
      };
      const fechaVencimiento = condicionesPayload.validez_dias
        ? fechaMasDias(new Date(fechaRegistroTemporal), condicionesPayload.validez_dias)
        : datosCotizacion.fechaVencimiento || null;
      const payload: FormalizarCotizacionWizardPayload = {
        ...(envio ? { envio: { medio: envio.medio, detalle: envio.detalle, recordatorio: envio.recordatorio, fecha_recordatorio: fechaRecordatorioIso } } : {}),
        cotizacion_version_id: versionActivaId || cotizacionVersionId || undefined,
        solicitud: {
          cuenta_comercial: cuentaComercialId,
          fecha: new Date().toISOString(),
          descripcion: `Cotización comercial (${lineasPendientes.length} líneas)`,

          cantidad_unidades: unidades ? String(unidades) : "0",
          cantidad_kg: kilos ? String(kilos) : "0",

          fecha_entrega: condicionesOferta.fecha_entrega_comprometida || datosCotizacion.fechaEntrega || null,
          lugar_entrega: datosCotizacion.lugarEntrega,

          tipo_lugar_entrega: condicionesOferta.tipo_lugar_entrega,
          departamento_entrega: condicionesOferta.departamento_destino || datosCotizacion.departamentoEntrega,
          empresa_transporte: datosCotizacion.empresaTransporte,
          sucursal_entrega: condicionesOferta.sucursal_inplaz === "La Paz · Montes" ? "montes" : condicionesOferta.sucursal_inplaz === "Santa Cruz · Av. Paragua" ? "sucursal_santa_cruz" : datosCotizacion.sucursalEntrega,

          observaciones: condicionesOferta.observaciones_comerciales || datosCotizacion.observaciones,
          prioridad: datosCotizacion.prioridad,
        },
        cotizacion: {
          fecha_vencimiento: fechaVencimiento,
          observaciones: datosCotizacion.observaciones || "",
          moneda: datosCotizacion.moneda,
          condiciones: condicionesPayload,
        },
        detalles: lineasPendientes.map((linea) => {
          const {
            key: _key,
            nombre: _nombre,
            codigo: _codigo,
            archivo_color_impresion: _archivo,
            persistida: _persistida,
            cotizador_margen_id: _margen,
            cotizador_mano_obra_kg: _manoObra,
            cotizador_costos_indirectos_kg: _indirectos,
            cotizador_factura: _factura,
            resultado_viabilidad: _resultadoViabilidad,
            detalle_viabilidad: _detalleViabilidad,
            especificacion,
            especificacion_bolsa,
            especificacion_bobina,
            ...datosLinea
          } = linea;

          // Producto existente: enviar únicamente su versión de catálogo.
          if (linea.producto_version_id) {
            return datosLinea;
          }

          // Producto nuevo: conservar su especificación técnica.
          return {
            ...datosLinea,
            especificacion,
            especificacion_bolsa,
            especificacion_bobina,
          };
        }),
      };
      const resultado = await formalizarCotizacion.mutateAsync(envio ? { data: payload, evidencia } : payload);
      let archivoPendiente = false;
      for (const [index, linea] of lineasPendientes.entries()) {
        const archivo = linea.archivo_color_impresion;
        const versionId = resultado.detalles[index]?.especificacion_version;
        if (archivo && versionId) {
          try {
            await especificacionesProductoApi.subirArchivoColorImpresion(archivo, { versionId });
          } catch {
            archivoPendiente = true;
          }
        }
      }
      setVersionActivaId(resultado.cotizacion_version);
      setOfertaPersistida({ numero: resultado.numero || numeroOfertaDesdeSolicitud(resultado.solicitud_comercial), version: resultado.version, estado: resultado.estado, cotizacion: resultado.cotizacion });
      setLineasCotizacion((actuales) => actuales.map((linea) => {
        if (linea.persistida) return linea;
        const pendingIndex = lineasPendientes.findIndex((pending) => pending.key === linea.key);
        return { ...linea, persistida: true, backendDetailId: resultado.detalles[pendingIndex]?.cotizacion_detalle };
      }));
      setUltimaVersionCotizacion(resultado.cotizacion_version);
      if (envio) {
        setEvidenciaRegistrada(resultado.envio ? { medio: resultado.envio.medio, detalle: resultado.envio.detalle, archivo: resultado.envio.archivo_nombre } : null);
        setMostrarEnvioModal(false);
        setArchivoEnvio(null);
        setDetalleEnvio("");
        setRecordatorioEnvio(true);
        const recordatorioInicialNuevo = recordatorioInicial();
        setFechaRecordatorioEnvio(recordatorioInicialNuevo.fecha);
        setHoraRecordatorioEnvio(recordatorioInicialNuevo.hora);
      }
      const recordatorioRegistrado = envio?.recordatorio && resultado.envio?.fecha_recordatorio
        ? ` Recordatorio: ${new Date(resultado.envio.fecha_recordatorio).toLocaleString("es-BO", { dateStyle: "medium", timeStyle: "short" })}.`
        : "";
      mostrarToast(archivoPendiente ? "Cotización creada; PDF pendiente" : resultado.pendiente_aprobacion_tecnica ? (envio ? "Envío bloqueado por revisión técnica" : "Borrador guardado") : envio ? "Envío comercial registrado" : "Borrador guardado", archivoPendiente ? `Cotización ${resultado.numero} creada, pero no se pudo adjuntar uno o más PDF. Edítala para cargarlos.` : resultado.pendiente_aprobacion_tecnica ? `Cotización ${resultado.numero} V${resultado.version} quedó como borrador. Pendientes: ${(resultado.productos_pendientes_tecnicos ?? []).join(", ") || "productos nuevos"}.` : envio ? `Cotización ${resultado.numero} V${resultado.version} registrada con estado ${resultado.estado}.${recordatorioRegistrado}` : `Cotización ${resultado.numero} V${resultado.version} quedó en estado ${resultado.estado}.`);
      if (resultado.solicitud_comercial && resultado.cotizacion_version) {
        navigate(`/requerimientos/${resultado.solicitud_comercial}?version=${resultado.cotizacion_version}`);
      }
    } catch (error: unknown) {
      const response = (error as { response?: { data?: { mensaje?: string; detail?: string } } })?.response?.data;
      const message = response?.mensaje || response?.detail || (error instanceof Error ? error.message : "");
      if (envio) setErrorEnvio(message || "No se pudo registrar el envío comercial.");
      else mostrarToast("Error", message || "No se pudo guardar la cotización.");
    }
  };

  const descargarPdf = async (versionId: number) => {
    try {
      const pdf = await cotizacionesVersionesApi.pdf(versionId);
      const url = URL.createObjectURL(pdf);
      const link = document.createElement("a");
      link.href = url;
      link.download = `oferta-${ofertaPersistida?.numero ?? versionId}.pdf`;
      link.click();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch {
      mostrarToast("PDF no disponible", "No se pudo descargar el PDF de esta versión.");
    }
  };

  const actualizarLinea = async (linea: CotizacionLineaBorrador) => {
    if (!linea.persistida || !linea.backendDetailId) {
      await guardarCotizacion();
      return;
    }
    try {
      await cotizacionesDetallesApi.update(linea.backendDetailId, {
        cantidad: linea.cantidad,
        precio_lista: linea.precio_lista,
        descuento_porcentaje: linea.descuento_porcentaje,
        unidad_comercial: linea.unidad_comercial,
        venta_por: linea.venta_por,
        peso_unitario_kg: linea.peso_unitario_kg,
        peso_kg: linea.peso_kg,
      });
      mostrarToast("Línea actualizada", "Se guardaron cantidad, venta por, unidad, precio y descuento.");
    } catch (error) {
      const message = (error as { response?: { data?: { mensaje?: string; detail?: string } } })?.response?.data;
      mostrarToast("No se pudo actualizar", message?.mensaje || message?.detail || "Intenta nuevamente.");
    }
  };

  const quitarLinea = async (linea: CotizacionLineaBorrador) => {
    try {
      if (linea.persistida && linea.backendDetailId) await cotizacionesDetallesApi.remove(linea.backendDetailId);
      setLineasCotizacion((actuales) => actuales.filter((item) => item.key !== linea.key));
    } catch (error) {
      const message = (error as { response?: { data?: { mensaje?: string; detail?: string } } })?.response?.data;
      mostrarToast("No se pudo quitar el producto", message?.mensaje || message?.detail || "Intenta nuevamente.");
    }
  };

  /*
   * Por ahora solo reinicia el formulario.
   * Después podemos convertir esto en "Guardar borrador".
   */
  const resetWizard = () => {
    setStep(1);
    setCuentaComercialId(null);
    setModoCatalogoExistente(false);
    setResultadoViabilidad(null);
    setErrorViabilidad(null);
    setAnalizandoViabilidad(false);
    setProductoSeleccionado(null);
    setEsProductoNuevo(false);
    setShowConfirmacionModal(false);
    setMostrarCotizacion(false);

    /*
     * Producto
     */
    setProduct(null);
    /*
     * Características generales
     */
    setDescripcion("");
    setMaterial("PEBD");
    setMaterialCotizadorId(null);
    setMicraje("");
    setColorBolsa("");
    setVariantesColor([]);
    setAptoAlimento(false);
    setOpacidad("media");
    setTratamientosAcabadosEspeciales([]);

    /*
     * Impresión
     */
    setImpresion(false);
    setColorImpresion("");
    setArchivoColorImpresion(null);
    setTipoImpresion("corrida");
    setTratamientoImpresion("solido");

    setPosicionImpresion("centrada");
    setDistanciaImpresionSuperior("");
    setDistanciaImpresionInferior("");
    setDistanciaImpresionIzquierda("");
    setDistanciaImpresionDerecha("");
    setCaraImpresion("");

    setOtrasCaracteristicas("");

    /*
     * Características de bolsa
     */
    setAnchoDoblado("");
    setAnchoDesdoblado("");
    setLargoDoblado("");
    setLargoDesdoblado("");

    setFuelle(false);
    setFuelleIzquierdo("");
    setFuelleDerecho("");
    setFuelleInferior("");
    setFuelleSuperior("");

    setTipoTroquel("");
    setTipoSello("fondo");
    setTipoPestana("sin_pestana");
    setCapas("");

    //Caracteristicas de bobina
    setAnchoBobina("");
    setDiametro("");
    setDiametroNucleo("");
    setTipoNucleo("");
    setPeso("");
    setLongitud("");

    /*
     * Entrega
     */
    setCantidadUnidades("");
    setCantidadKg("");
    setPrioridad("normal");
    setFechaEntrega("");
    setLugarEntrega("");
    setObservaciones("");
  };

  const payloadViabilidadPrevia = useMemo<EvaluarViabilidadPayload | null>(() => {
    if (!esProductoNuevo) {
      return productoSeleccionado
        ? { producto_version: productoSeleccionado.version_id, previsualizar: true }
        : null;
    }
    if (!categoriaSeleccionada || !product || !materialCotizadorId) return null;

    const tipoProducto = product === "bag" ? "bolsa" : "bobina";
    return {
      datos_especificacion: {
        tipo_producto: tipoProducto,
        especificacion: {
          categoria_producto: categoriaSeleccionada.id,
          material,
          capas,
          apto_alimento: aptoAlimento,
          micraje: micraje || null,
          color_bolsa: colorBolsa,
          impresion,
          tipo_impresion: tipoImpresion,
          tratamiento_impresion: tratamientoImpresion,
          posicion_impresion: posicionImpresion,
          cara_impresion: impresion ? caraImpresion : "",
          distancia_impresion_superior: distanciaImpresionSuperior || null,
          distancia_impresion_inferior: distanciaImpresionInferior || null,
          distancia_impresion_izquierda: distanciaImpresionIzquierda || null,
          distancia_impresion_derecha: distanciaImpresionDerecha || null,
          otras_caracteristicas: otrasCaracteristicas,
          opacidad,
          tratamientos_acabados_especiales: tratamientosAcabadosEspeciales,
        },
        ...(tipoProducto === "bolsa" ? {
          especificacion_bolsa: {
            ancho_doblado: anchoDoblado,
            ancho_desdoblado: anchoDesdoblado || null,
            largo_doblado: largoDoblado,
            largo_desdoblado: largoDesdoblado || null,
            fuelle,
            fuelle_izquierdo: fuelleIzquierdo || null,
            fuelle_derecho: fuelleDerecho || null,
            fuelle_inferior: fuelleInferior || null,
            fuelle_superior: fuelleSuperior || null,
            tipo_troquel: tipoTroquel || "",
            tipo_sello: tipoSello,
            pestana: tipoPestana || "",
            acabado_especial: tratamientosAcabadosEspeciales.join(","),
            otras_caracteristicas: otrasCaracteristicas,
          },
        } : {
          especificacion_bobina: {
            ancho: anchoBobina,
            diametro: diametro || null,
            diametro_nucleo: diametroNucleo || null,
            longitud: longitud || null,
            tipo_nucleo: tipoNucleo,
            peso: peso || null,
            otras_caracteristicas: otrasCaracteristicas,
          },
        }),
      },
    };
  }, [
    esProductoNuevo, productoSeleccionado, categoriaSeleccionada?.id, product,
    material, materialCotizadorId, capas, aptoAlimento, micraje, colorBolsa, impresion,
    tipoImpresion, tratamientoImpresion, posicionImpresion, caraImpresion,
    distanciaImpresionSuperior, distanciaImpresionInferior,
    distanciaImpresionIzquierda, distanciaImpresionDerecha, otrasCaracteristicas,
    opacidad, tratamientosAcabadosEspeciales, anchoDoblado, anchoDesdoblado,
    largoDoblado, largoDesdoblado, fuelle, fuelleIzquierdo, fuelleDerecho,
    fuelleInferior, fuelleSuperior, tipoTroquel, tipoSello, tipoPestana,
    anchoBobina, diametro, diametroNucleo, longitud, tipoNucleo, peso,
  ]);

  useEffect(() => {
    const idSolicitud = ++solicitudViabilidadPrevia.current;
    if (step !== 2 || !esProductoNuevo || !payloadViabilidadPrevia?.datos_especificacion) {
      setResultadoViabilidadPrevia(null);
      setErrorViabilidadPrevia(null);
      setEvaluandoViabilidadPrevia(false);
      return;
    }

    const controlador = new AbortController();
    setResultadoViabilidadPrevia(null);
    setErrorViabilidadPrevia(null);
    setEvaluandoViabilidadPrevia(true);
    const temporizador = window.setTimeout(async () => {
      try {
        const resultado = await viabilidadApi.evaluarProducto(payloadViabilidadPrevia, controlador.signal);
        if (idSolicitud === solicitudViabilidadPrevia.current) {
          setResultadoViabilidadPrevia(resultado);
        }
      } catch (error) {
        if (!controlador.signal.aborted && idSolicitud === solicitudViabilidadPrevia.current) {
          const respuesta = (error as { response?: { data?: { mensaje?: string; detail?: string } } })?.response?.data;
          setErrorViabilidadPrevia(respuesta?.mensaje || respuesta?.detail || (error instanceof Error ? error.message : "No se pudo consultar la viabilidad."));
        }
      } finally {
        if (idSolicitud === solicitudViabilidadPrevia.current) setEvaluandoViabilidadPrevia(false);
      }
    }, 500);

    return () => {
      window.clearTimeout(temporizador);
      controlador.abort();
    };
  }, [step, esProductoNuevo, payloadViabilidadPrevia]);

  // La evaluación al avanzar conserva el flujo actual; esta misma carga técnica
  // también alimenta la previsualización en vivo sin crear registros.
  const handleAnalizarViabilidad = async () => {
    try {
      if (!cuentaComercialId) {
        throw new Error("Debe seleccionar un cliente.");
      }
      if (!esProductoNuevo && !productoSeleccionado) {
        mostrarToast(
          "Producto requerido",
          "Seleccione un producto existente o elija crear uno nuevo."
        );
        return;
      }

      // Limpiar resultado anterior y mostrar estado de análisis
      setResultadoViabilidad(null);
      setErrorViabilidad(null);

      //Mostrar pantalla de análisis
      setAnalizandoViabilidad(true);

      const payload = payloadViabilidadPrevia;
      if (!payload) throw new Error("No hay datos técnicos suficientes para preparar la evaluación.");

      const resultado = await evaluarViabilidad.mutateAsync(payload);
      console.groupCollapsed("INCORE · Diagnóstico de viabilidad");
      console.info("Datos técnicos enviados:", payload.datos_especificacion ?? { producto_version: payload.producto_version });
      console.info("Ruta evaluada:", resultado.ruta);
      console.info("Procesos no viables:", resultado.procesos_no_viables);
      for (const [proceso, detalle] of Object.entries(resultado.resultados_por_proceso ?? {})) {
        const maquinas = detalle.resultados_evaluacion ?? detalle.resultados ?? [];
        const criteriosFallidos = maquinas.flatMap((maquina) =>
          (maquina.criterios ?? maquina.criterios_evaluados ?? [])
            .filter((criterio) => !criterio.cumple)
            .map((criterio) => ({ equipo: maquina.equipo ?? "Máquina", criterio: criterio.criterio, mensaje: criterio.mensaje ?? "No cumple", solicitado: criterio.valor_solicitado, capacidad: criterio.valor_capacidad })),
        );
        console.groupCollapsed(`${proceso}: ${detalle.viable ? "viable" : "no viable"}`);
        if (criteriosFallidos.length) console.table(criteriosFallidos);
        else if (!maquinas.length) console.warn("No hay capacidades o máquinas registradas para este proceso.");
        else console.info("No se recibieron criterios fallidos en la respuesta.");
        console.groupEnd();
      }
      console.groupEnd();

      setResultadoViabilidad(resultado);

    } catch (error) {
      console.error(
        "Error al evaluar viabilidad:",
        error
      );
      console.error("Respuesta del servidor al evaluar viabilidad:", (error as { response?: { data?: unknown } })?.response?.data);

      const apiMessage = (error as {
        response?: { data?: { mensaje?: string; detail?: string } };
      })?.response?.data?.mensaje || (error as {
        response?: { data?: { detail?: string } };
      })?.response?.data?.detail;
      const mensaje = apiMessage || (error instanceof Error
        ? error.message
        : "No se pudo evaluar la viabilidad del producto");

      setErrorViabilidad(mensaje);

    } finally {
      setAnalizandoViabilidad(false);
    }
  };

  return (
    <div className="space-y-6">
      {vistaOferta === "seleccion_cliente" && <NuevaOfertaModal open cuentas={cuentas ?? []} cuentaId={cuentaComercialId} onSelect={setCuentaComercialId} onContinue={iniciarPreparacionOferta} onCancel={() => navigate("/requerimientoListPage")} />}
      {vistaOferta === "detalle_oferta" && <OfertaComercialDetalle
        cliente={cuentaSeleccionada ? nombreVisibleCliente(cuentaSeleccionada) : "Cliente seleccionado"}
        numero={cotizacionEnEdicion?.numero ?? ofertaPersistida?.numero ?? (solicitudEnEdicion ? numeroOfertaDesdeSolicitud(solicitudEnEdicion.solicitud.id) : null)}
        version={versionEnEdicion ? String(versionEnEdicion.version).padStart(2, "0") : ofertaPersistida ? String(ofertaPersistida.version).padStart(2, "0") : null}
        estado={versionEnEdicion?.estado ?? ofertaPersistida?.estado ?? "Preparación temporal"}
        cantidad={lineasCotizacion.length}
        total={totalOferta.toLocaleString("es-BO", { minimumFractionDigits: 2 })}
        evidenciaRegistrada={evidenciaRegistrada}
        pestañaActiva={pestañaOferta}
        allowVersionsTab={false}
        onPestaña={(tab) => { if (tab !== "versiones") setPestañaOferta(tab); }}
        seguimiento={idVersionConsultada && solicitudEnEdicion && cuentaComercialId
          ? <OfertaSeguimientoTimeline versionId={idVersionConsultada} solicitudId={solicitudEnEdicion.solicitud.id} />
          : <div className="py-12 text-center text-sm text-slate-500">El seguimiento estará disponible cuando la oferta tenga una versión persistida.</div>}
        accionesSeguimiento={<>
          <button type="button" onClick={() => { if (idVersionConsultada) void descargarPdf(idVersionConsultada); }} disabled={!idVersionConsultada} className="w-full rounded-lg border border-slate-200 px-3 py-2.5 text-xs font-semibold text-slate-700 disabled:opacity-50">↓ Descargar PDF V{versionEnEdicion?.version ?? ofertaPersistida?.version ?? "—"}</button>
          <button type="button" onClick={() => setAccionComercial("aceptar")} disabled={!idVersionConsultada || (versionEnEdicion?.estado ?? ofertaPersistida?.estado) !== "enviada"} className="w-full rounded-lg bg-emerald-700 px-3 py-2.5 text-xs font-semibold text-white disabled:opacity-50">✓ Registrar aceptación del cliente</button>
          <button type="button" onClick={() => void prepararNuevaVersion()} disabled={!idVersionConsultada || !ofertaPersistida?.cotizacion || crearVersionCotizacion.isPending || ["aceptada", "anulada"].includes(cotizacionEnEdicion?.estado || "")} className="w-full rounded-lg border border-slate-200 px-3 py-2.5 text-xs font-semibold text-slate-700 disabled:opacity-50">＋ Nueva versión para negociar</button>
          <button type="button" onClick={() => setAccionComercial("rechazar")} disabled={(versionEnEdicion?.estado ?? ofertaPersistida?.estado) !== "enviada"} className="w-full rounded-lg border border-rose-200 bg-rose-50 px-3 py-2.5 text-xs font-semibold text-rose-700 disabled:opacity-50">Rechazar oferta</button>
          <button type="button" onClick={() => setAccionComercial("cerrar")} disabled={!ofertaPersistida?.cotizacion || cotizacionEnEdicion?.estado === "cerrada" || cotizacionEnEdicion?.estado === "anulada"} className="w-full rounded-lg border border-slate-200 px-3 py-2.5 text-xs font-semibold text-slate-700 disabled:opacity-50">Cerrar oportunidad</button>
          <button type="button" onClick={() => setMostrarActividadOferta(true)} disabled={!idVersionConsultada || !solicitudEnEdicion || !cuentaComercialId} className="w-full rounded-lg border border-slate-200 px-3 py-2.5 text-xs font-semibold text-slate-700 disabled:opacity-50">◉ Registrar seguimiento</button>
          <div className="mt-2 rounded-lg border border-slate-200 p-3"><p className="text-xs font-semibold text-slate-800">Acciones rápidas V3</p><p className="mt-1 text-[10px] leading-4 text-slate-500">La aceptación formal utiliza la versión seleccionada y el pedido se genera una sola vez desde el proceso comercial existente.</p></div>
        </>}
        condiciones={<OfertaCondicionesForm
          cliente={cuentaSeleccionada ? nombreVisibleCliente(cuentaSeleccionada) : "Cliente seleccionado"}
          registroAutomatico={versionEnEdicion?.created_at || fechaRegistroTemporal}
          value={condicionesOferta}
          ubicaciones={ubicacionesCliente.filter((ubicacion) => ubicacion.activo)}
          disabled={Boolean(versionEnEdicion && versionEnEdicion.estado !== "borrador")}
          saving={actualizarVersion.isPending}
          onChange={setCondicionesOferta}
          onSave={() => void guardarCondiciones()}
        />}
        aviso={!lineasCotizacion.length
          ? "Antes de enviar: Agrega al menos un producto"
          : hayProductoNuevoSinViabilidadFavorable
            ? lineasCotizacion
                .filter((linea) => !linea.producto_version_id && linea.resultado_viabilidad?.trim().toLowerCase() !== "viable")
                .map((linea) => {
                  const estado = linea.resultado_viabilidad?.trim().toLowerCase();
                  const encabezado = `${linea.nombre}: ${estado === "no_viable" ? "requiere revisión y aprobación del Jefe de Producción" : "requiere completar la evaluación técnica"}`;
                  const detalle = linea.detalle_viabilidad?.length
                    ? ` — ${linea.detalle_viabilidad.join("; ")}`
                    : "";
                  return `${encabezado}${detalle}`;
                })
                .join("\n")
            : undefined}
        onBack={() => navigate("/requerimientoListPage")}
        onAddProduct={() => setMostrarCatalogo(true)}
        onSend={() => { setErrorEnvio(""); setMostrarEnvioModal(true); }}
        canSend={lineasCotizacion.length > 0 && !hayProductoNuevoSinViabilidadFavorable}
        onSaveDraft={lineasCotizacion.some((linea) => !linea.persistida) ? () => void guardarCotizacion() : undefined}
        onPdf={idVersionConsultada ? () => void descargarPdf(idVersionConsultada) : undefined}
      >
        {!lineasCotizacion.length ? <div className="py-12 text-center text-sm text-slate-500">Agrega un producto homologado o crea uno comercial nuevo.</div> : <div className="space-y-3">
          {lineasCotizacion.map((linea) => {
            const subtotal = importeLineaCotizacion(linea);
            const especificacionCotizador = linea.especificacion as unknown as Record<string, unknown> | undefined;
            const materialCotizadorLinea = resolverMaterialCotizador(especificacionCotizador, materialesCotizadorQuery.data ?? []);
            const margenCotizadorLinea = margenesCotizador.find((item) => String(item.id) === String(linea.cotizador_margen_id));
            const pesoTotalCotizador = Number(linea.peso_kg ?? linea.peso_total_kg ?? 0);
            const cantidadCotizador = Number(linea.cantidad || 0);
            const kilosCotizados = String(linea.unidad_comercial).toLowerCase() === "kg" ? cantidadCotizador : pesoTotalCotizador;
            const coloresA = Number(especificacionCotizador?.colores_cara_a ?? 0);
            const coloresB = Number(especificacionCotizador?.colores_cara_b ?? 0);
            const categoriaTarifaDisponible = (colores: number) => {
              if (!Number.isFinite(colores) || colores < 1) return false;

              const categoria =
                colores <= 2 ? "1" :
                  colores === 3 ? "3" :
                    colores === 4 ? "4" :
                      "FULL";

              return tarifasImpresion.some(
                (tarifa) =>
                  tarifa.activo &&
                  tarifa.categoria_colores === categoria
              );
            };
            const impresion = especificacionCotizador?.impresion === true;
            const caraImpresion = String(especificacionCotizador?.cara_impresion ?? "una_cara");
            const faltaTarifaImpresion = impresion && (
              !categoriaTarifaDisponible(coloresA) ||
              (caraImpresion === "dos_caras" && !categoriaTarifaDisponible(coloresB))
            );
            const motivoPrecioPendiente = !materialCotizadorLinea
              ? "No hay un material de cotización único que coincida con el color y el polímero del producto."
              : !margenCotizadorLinea
                ? "Selecciona un margen comercial para calcular el precio."
                : !kilosCotizados || !cantidadCotizador
                  ? "Ingresa la cantidad y espera el cálculo del peso para obtener el precio."
                  : faltaTarifaImpresion
                    ? "Configura las tarifas de impresión por color para cada cara impresa."
                    : "Precio calculado automáticamente con los parámetros de cotización.";
            const bloqueada = versionEnEdicion
              ? versionEnEdicion.estado !== "borrador"
              : ofertaPersistida?.estado === "enviada" || ofertaPersistida?.estado === "aceptada";
            return <article key={linea.key} className="min-w-0 space-y-4 rounded-lg border border-slate-200 p-3 sm:p-4">
              <div className="min-w-0"><p className="break-words font-semibold text-slate-900">{linea.nombre}</p><p className="break-words text-xs text-slate-500">{linea.codigo} · {linea.tipo_producto === "bolsa" ? "Bolsa" : "Bobina"}</p></div>
              <details className="rounded-lg border border-blue-200 bg-blue-50/50">
                <summary className="cursor-pointer select-none px-3 py-3 text-sm font-semibold text-blue-900">Parámetros de cotización <span className="ml-1 text-xs font-normal text-blue-700">(configurar costos y margen)</span></summary>
                <div className="grid grid-cols-1 gap-3 border-t border-blue-100 p-3 sm:grid-cols-2 xl:grid-cols-4">
                  <label className="text-xs text-slate-600">Margen comercial
                    <select disabled={bloqueada} value={linea.cotizador_margen_id ?? ""} onChange={(event) => setLineasCotizacion((items) => items.map((item) => item.key === linea.key ? { ...item, cotizador_margen_id: event.target.value } : item))} className="mt-1 w-full rounded-lg border border-slate-200 bg-white px-2 py-2 text-sm text-slate-800 disabled:bg-slate-100">
                      <option value="">Seleccionar margen</option>
                      {margenesCotizador.filter((margen) => margen.activo).map((margen) => <option key={margen.id} value={String(margen.id)}>{margen.nombre} · {margen.porcentaje}%</option>)}
                    </select>
                  </label>
                  <label className="text-xs text-slate-600">Mano de obra (Bs/kg)
                    <input type="number" min="0" step="0.0001" disabled={bloqueada} value={linea.cotizador_mano_obra_kg || parametroManoObra?.valor || ""} onChange={(event) => setLineasCotizacion((items) => items.map((item) => item.key === linea.key ? { ...item, cotizador_mano_obra_kg: event.target.value } : item))} className="mt-1 w-full rounded-lg border border-slate-200 bg-white px-2 py-2 text-sm text-slate-800 disabled:bg-slate-100" placeholder="Bs/kg" />
                  </label>
                  <label className="text-xs text-slate-600">Costos indirectos (Bs/kg)
                    <input type="number" min="0" step="0.0001" disabled={bloqueada} value={linea.cotizador_costos_indirectos_kg || parametroCostosIndirectos?.valor || ""} onChange={(event) => setLineasCotizacion((items) => items.map((item) => item.key === linea.key ? { ...item, cotizador_costos_indirectos_kg: event.target.value } : item))} className="mt-1 w-full rounded-lg border border-slate-200 bg-white px-2 py-2 text-sm text-slate-800 disabled:bg-slate-100" placeholder="Bs/kg" />
                  </label>
                  <label className="flex items-center gap-2 self-end rounded-lg border border-slate-200 bg-white px-3 py-2.5 text-xs font-medium text-slate-700">
                    <input type="checkbox" disabled={bloqueada} checked={linea.cotizador_factura ?? false} onChange={(event) => setLineasCotizacion((items) => items.map((item) => item.key === linea.key ? { ...item, cotizador_factura: event.target.checked } : item))} className="h-4 w-4 rounded border-slate-300" />
                    Incluir factura
                  </label>
                </div>
                <p className="px-3 pb-3 text-[11px] text-slate-500">Los valores iniciales de mano de obra y costos indirectos se toman de los parámetros activos del Cotizador; puedes ajustarlos para esta línea.</p>
              </details>
              <div className="grid min-w-0 grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-5">
                <label className="min-w-0 text-xs text-slate-500">Cantidad<input type="number" min="0.01" step="0.01" disabled={bloqueada} value={linea.cantidad} onChange={(event) => setLineasCotizacion((items) => items.map((item) => item.key === linea.key ? { ...item, cantidad: event.target.value } : item))} className="mt-1 w-full min-w-0 rounded-lg border border-slate-200 px-2 py-2 text-sm text-slate-800 disabled:bg-slate-100" /></label>
                <label className="min-w-0 text-xs text-slate-500">Venta por<select disabled={bloqueada} value={linea.venta_por} onChange={(event) => setLineasCotizacion((items) => items.map((item) => item.key === linea.key ? { ...item, venta_por: event.target.value as "bolsa" | "kilo" | "bobina" } : item))} className="mt-1 w-full min-w-0 rounded-lg border border-slate-200 bg-white px-2 py-2 text-sm text-slate-800 disabled:bg-slate-100"><option value="bolsa">Bolsa</option><option value="kilo">Kilo</option><option value="bobina">Bobina</option></select></label>
                <label className="min-w-0 text-xs text-slate-500">Unidad<select disabled={bloqueada} value={linea.unidad_comercial} onChange={(event) => setLineasCotizacion((items) => items.map((item) => item.key === linea.key ? { ...item, unidad_comercial: event.target.value } : item))} className="mt-1 w-full min-w-0 rounded-lg border border-slate-200 bg-white px-2 py-2 text-sm text-slate-800 disabled:bg-slate-100"><option value="unidad">Unidades</option><option value="kg">Kg</option><option value="bobina">Bobina</option><option value="fajo">Fajo</option><option value="metro">Metro</option></select></label>
                <label className="min-w-0 text-xs text-slate-500">Precio Bs<input type="number" min="0" step="0.01" readOnly disabled={bloqueada} value={linea.precio_lista} className="mt-1 w-full min-w-0 rounded-lg border border-slate-200 bg-slate-50 px-2 py-2 text-sm text-slate-800" /><span className="mt-1 block text-[10px] text-slate-500">{motivoPrecioPendiente}</span></label>
                <label className="min-w-0 text-xs text-slate-500">Descuento %<input type="number" min="0" max="100" step="0.01" disabled={bloqueada} value={linea.descuento_porcentaje} onChange={(event) => setLineasCotizacion((items) => items.map((item) => item.key === linea.key ? { ...item, descuento_porcentaje: event.target.value } : item))} className="mt-1 w-full min-w-0 rounded-lg border border-slate-200 px-2 py-2 text-sm text-slate-800 disabled:bg-slate-100" /></label>
              </div>
              <div className="flex min-w-0 flex-wrap items-end justify-between gap-4">
                <div className="min-w-0 flex-1"><p className="text-xs text-slate-500">Importe</p><p className="font-semibold text-slate-900">Bs {subtotal.toLocaleString("es-BO", { minimumFractionDigits: 2 })}</p>{linea.producto_version_id ? <PesoProductoCatalogo
                  productoVersionId={linea.producto_version_id}
                  cantidad={linea.cantidad}
                  lineaKey={linea.key} onPesosChange={actualizarPesosLinea} /> : linea.especificacion ?
                  <PesoProductoNuevo tipoProducto={linea.tipo_producto} cantidad={linea.cantidad} especificacion={linea.especificacion} especificacionBolsa={linea.especificacion_bolsa} especificacionBobina={linea.especificacion_bobina} lineaKey={linea.key} onPesosChange={actualizarPesosLinea} /> : null}</div>
                {/**/}
                <div className="flex shrink-0 flex-wrap gap-2">
                  {linea.persistida && <button type="button" disabled={bloqueada || formalizarCotizacion.isPending} onClick={() => void actualizarLinea(linea)} className="rounded-lg border border-slate-200 px-3 py-2 text-xs font-semibold text-blue-700 disabled:opacity-50">Actualizar</button>}
                  <button type="button" disabled={bloqueada || formalizarCotizacion.isPending} onClick={() => void quitarLinea(linea)} className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs font-semibold text-red-700 disabled:opacity-50">Quitar</button></div>
              </div>
            </article>;
          })}
        </div>}
      </OfertaComercialDetalle>}
      {Boolean(accionComercial && idVersionConsultada && solicitudEnEdicion) && <RegistrarComunicacionModal
        open
        onClose={() => setAccionComercial(null)}
        totalActual={totalOferta}
        monedaActual={datosCotizacion?.moneda === "BOB" ? "Bs" : datosCotizacion?.moneda ?? "Bs"}
        onSuccess={(accion) => {
          const mensajes: Record<string, [string, string]> = {
            aceptar: ["Aceptación registrada", "Se registró la aceptación del cliente y se inició la conversión del pedido."],
            rechazar: ["Rechazo registrado", "Se guardó el motivo de rechazo de la cotización."],
            cerrar: ["Oportunidad cerrada", "Se actualizó el estado de la oportunidad."],
            negociar: ["Negociación registrada", "Se guardó la comunicación y la oferta quedó en negociación."],
            ninguna: ["Comunicación registrada", "La comunicación comercial se guardó correctamente."],
            enviar: ["Cotización enviada", "Se registró el envío al cliente."],
          };
          const [titulo, descripcion] = mensajes[accion] ?? mensajes.ninguna;
          mostrarToast(titulo, descripcion);
        }}
        solicitudInicial={solicitudEnEdicion!.solicitud.id}
        cotizacionVersionInicial={idVersionConsultada}
        accionInicial={accionComercial!}
      />}
      {mostrarActividadOferta && idVersionConsultada && solicitudEnEdicion && cuentaComercialId && <NuevaActividadModal
        open
        onClose={() => setMostrarActividadOferta(false)}
        cuentaComercialInicial={cuentaComercialId}
        solicitudInicial={solicitudEnEdicion.solicitud.id}
        cotizacionVersionInicial={idVersionConsultada}
      />}
      <CatalogoOfertaModal open={mostrarCatalogo && vistaOferta === "detalle_oferta"} product={product} onProductType={setProduct} onClose={() => setMostrarCatalogo(false)} onAdd={(producto) => { agregarProductoAlCarrito(producto); setDatosCotizacion((actual) => actual ?? { cantidad: "", moneda: "BOB", precioLista: "", descuentoPorcentaje: "0", precioUnitario: "0.00", precioTotal: "0.00", fechaVencimiento: "", observaciones: "", prioridad, fechaEntrega, lugarEntrega, tipoLugarEntrega, departamentoEntrega: departamentoEntrega || "CB", empresaTransporte, sucursalEntrega: sucursalEntrega || "montes", observacionesSolicitud: observaciones }); }} onCreate={handleCrearProductoNuevo} versionsInCart={lineasCotizacion.map((linea) => linea.producto_version_id).filter((id): id is number => id !== undefined)} />
      {false && <>
        {/* Encabezado */}
        <div>
          <h1 className="text-2xl font-semibold text-foreground">
            {cotizacionVersionId ? `Agregar productos a ${cotizacionEnEdicion?.numero ?? "la cotización"} · versión ${versionEnEdicion?.version ?? ""}` : "Nueva oferta comercial"}
          </h1>

          <p className="mt-1 text-sm text-muted-foreground">
            Registra la solicitud del cliente, evalúa la viabilidad técnica y genera la cotización económica.
          </p>
        </div>

        <section className="rounded-xl border border-border bg-card p-4">
          <label className="mb-2 block text-sm font-medium">Cliente de esta cotización</label>
          <div className="flex flex-col gap-3 sm:flex-row sm:items-end">
            <div className="w-full max-w-xl">
              <label htmlFor="buscar-cliente-cotizacion" className="mb-1.5 block text-xs text-muted-foreground">Buscar cliente</label>
              <div className="relative" onBlur={(event) => {
                if (!event.currentTarget.contains(event.relatedTarget as Node | null)) {
                  setMostrarSugerenciasCliente(false);
                }
              }}>
                <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
                <input
                  id="buscar-cliente-cotizacion"
                  type="search"
                  role="combobox"
                  aria-autocomplete="list"
                  aria-expanded={mostrarSugerenciasCliente}
                  aria-controls="sugerencias-clientes-cotizacion"
                  value={buscarCliente}
                  onFocus={() => setMostrarSugerenciasCliente(true)}
                  onKeyDown={(event) => {
                    if (event.key === "Escape") setMostrarSugerenciasCliente(false);
                  }}
                  onChange={(event) => {
                    setCuentaComercialId(null);
                    setBuscarCliente(event.target.value);
                    setMostrarSugerenciasCliente(true);
                  }}
                  placeholder="Nombre, razón social o código…"
                  className="w-full rounded-lg border border-border bg-background py-2.5 pl-9 pr-3 text-sm"
                />
                {mostrarSugerenciasCliente && (
                  <div id="sugerencias-clientes-cotizacion" role="listbox" aria-label="Clientes coincidentes" className="absolute z-30 mt-1 max-h-64 w-full overflow-y-auto rounded-lg border border-border bg-card p-1 shadow-lg">
                    {clientesFiltrados.length ? clientesFiltrados.slice(0, 8).map((cuenta) => (
                      <button
                        key={cuenta.id}
                        type="button"
                        role="option"
                        aria-selected={cuenta.id === cuentaComercialId}
                        onClick={() => {
                          setCuentaComercialId(cuenta.id);
                          setBuscarCliente(nombreVisibleCliente(cuenta));
                          setMostrarSugerenciasCliente(false);
                        }}
                        className="flex w-full flex-col items-start rounded-md px-3 py-2 text-left transition hover:bg-muted focus:bg-muted focus:outline-none"
                      >
                        <span className="text-sm font-medium text-foreground">{nombreVisibleCliente(cuenta)}</span>
                        <span className="text-xs text-muted-foreground">Cliente #{cuenta.codigo_cliente}</span>
                      </button>
                    )) : (
                      <p className="px-3 py-2 text-sm text-muted-foreground">No se encontraron clientes.</p>
                    )}
                  </div>
                )}
              </div>
              {cuentaSeleccionada && <p className="mt-1.5 text-xs text-primary">Cliente seleccionado: {nombreVisibleCliente(cuentaSeleccionada)}</p>}
            </div>
            <button
              type="button"
              onClick={() => setMostrarNuevoCliente(true)}
              className="inline-flex shrink-0 items-center justify-center gap-2 rounded-lg border border-primary/30 px-4 py-2.5 text-sm font-medium text-primary hover:bg-primary/5"
            >
              <UserPlus className="h-4 w-4" /> Nuevo cliente
            </button>
          </div>
        </section>

        <section className="rounded-xl border border-border bg-card p-4">
          <label className="mb-3 block text-sm font-medium">
            Producto de esta cotización
          </label>

          <RequerimientoStepProducto
            product={product}
            setProduct={setProduct}
          />
        </section>


        {lineasCotizacion.length > 0 && (
          <div className="grid items-start gap-4 lg:grid-cols-[minmax(0,2fr)_320px]">
            <section className="space-y-4 rounded-xl border border-border bg-card p-5">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <h2 className="text-lg font-semibold">Carrito de productos</h2>
                  <p className="text-sm text-muted-foreground">{lineasCotizacion.length} {lineasCotizacion.length === 1 ? "producto" : "productos"} · Los importes se recalculan al guardar.</p>
                </div>
                <button type="button" onClick={() => document.getElementById("catalogo-productos-oferta")?.scrollIntoView({ behavior: "smooth" })} className="rounded-lg bg-primary px-4 py-2.5 text-sm font-medium text-primary-foreground">＋ Agregar producto</button>
                {modoCatalogoExistente && step === 2 ? <button type="button" onClick={continuarConfiguracionExistentes} className="rounded-lg bg-primary px-4 py-2.5 text-sm font-medium text-primary-foreground">Continuar a cantidades y entrega</button> : !modoCatalogoExistente && !hayProductoNuevoSinViabilidadFavorable && <button
                  type="button"
                  onClick={() => { setErrorEnvio(""); setMostrarEnvioModal(true); }}
                  disabled={formalizarCotizacion.isPending || !cuentaComercialId}
                  className="rounded-lg bg-primary px-4 py-2.5 text-sm font-medium text-primary-foreground disabled:opacity-50"
                >
                  Guardar y registrar envío
                </button>}
              </div>
              <div className="space-y-3">
                {lineasCotizacion.map((linea, index) => {
                  const unitario = Number(linea.precio_lista || 0) * (1 - Number(linea.descuento_porcentaje || 0) / 100);
                  const subtotal = Number(linea.cantidad || 0) * unitario;
                  return (
                    <div key={linea.key} className="grid gap-3 rounded-lg border border-border p-4 lg:grid-cols-[minmax(200px,2fr)_100px_110px_110px_110px_110px_130px_auto] lg:items-end">
                      <div className="min-w-0">
                        <p className="text-xs text-muted-foreground">Línea {index + 1} · {linea.tipo_producto}</p>
                        <p className="truncate font-medium">{linea.nombre}</p>
                        <p className="text-xs text-muted-foreground">{linea.codigo} · {linea.producto_version_id ? "Versión de catálogo conservada" : "Especificación técnica solicitada"}</p>
                      </div>
                      <label className="text-xs text-muted-foreground">Cantidad
                        <input type="number" min="0.01" step="0.01" value={linea.cantidad} onChange={(event) => setLineasCotizacion((items) => items.map((item) => item.key === linea.key ? { ...item, cantidad: event.target.value } : item))} className="mt-1 w-full rounded border border-border bg-background px-2 py-2 text-sm text-foreground" />
                      </label>
                      <label className="text-xs text-muted-foreground">Venta por
                        <select value={linea.venta_por} onChange={(event) => setLineasCotizacion((items) => items.map((item) => item.key === linea.key ? { ...item, venta_por: event.target.value as "bolsa" | "kilo" | "bobina" } : item))} className="mt-1 w-full rounded border border-border bg-background px-2 py-2 text-sm text-foreground">
                          <option value="bolsa">Bolsa</option><option value="kilo">Kilo</option><option value="bobina">Bobina</option>
                        </select>
                      </label>
                      <label className="text-xs text-muted-foreground">Unidad comercial
                        <select value={linea.unidad_comercial} onChange={(event) => setLineasCotizacion((items) => items.map((item) => item.key === linea.key ? { ...item, unidad_comercial: event.target.value } : item))} className="mt-1 w-full rounded border border-border bg-background px-2 py-2 text-sm text-foreground">
                          <option value="unidad">Unidad</option><option value="kg">Kilogramo</option><option value="bobina">Bobina</option><option value="fajo">Fajo</option><option value="metro">Metro</option>
                        </select>
                      </label>
                      <label className="text-xs text-muted-foreground">Precio de lista
                        <input type="number" min="0" step="0.01" value={linea.precio_lista} onChange={(event) => setLineasCotizacion((items) => items.map((item) => item.key === linea.key ? { ...item, precio_lista: event.target.value } : item))} className="mt-1 w-full rounded border border-border bg-background px-2 py-2 text-sm text-foreground" />
                      </label>
                      <label className="text-xs text-muted-foreground">Descuento %
                        <input type="number" min="0" max="100" step="0.01" value={linea.descuento_porcentaje} onChange={(event) => setLineasCotizacion((items) => items.map((item) => item.key === linea.key ? { ...item, descuento_porcentaje: event.target.value } : item))} className="mt-1 w-full rounded border border-border bg-background px-2 py-2 text-sm text-foreground" />
                      </label>
                      <div><p className="text-xs text-muted-foreground">Subtotal preliminar</p><p className="font-semibold">{datosCotizacion?.moneda ?? "BOB"} {subtotal.toFixed(2)}</p></div>
                      <button type="button" onClick={() => { setLineasCotizacion((items) => items.filter((item) => item.key !== linea.key)); if (lineasCotizacion.length === 1) setModoCatalogoExistente(false); }} className="rounded-lg border border-border px-3 py-2 text-sm hover:bg-muted">Quitar</button>
                      {linea.producto_version_id ? (
                        <PesoProductoCatalogo
                          productoVersionId={linea.producto_version_id}
                          cantidad={linea.cantidad}
                          lineaKey={linea.key} onPesosChange={actualizarPesosLinea}
                        />
                      ) : linea.especificacion ? (
                        <PesoProductoNuevo
                          tipoProducto={linea.tipo_producto}
                          cantidad={linea.cantidad}
                          especificacion={linea.especificacion}
                          especificacionBolsa={linea.especificacion_bolsa}
                          especificacionBobina={linea.especificacion_bobina}
                          lineaKey={linea.key} onPesosChange={actualizarPesosLinea}
                        />
                      ) : (
                        <label className="text-xs text-muted-foreground lg:col-start-2">Peso total kg (opcional)
                          <input type="number" min="0.001" step="0.001" value={linea.peso_kg ?? ""} onChange={(event) => setLineasCotizacion((items) => items.map((item) => item.key === linea.key ? { ...item, peso_kg: event.target.value || null } : item))} className="mt-1 w-full rounded border border-border bg-background px-2 py-2 text-sm text-foreground" />
                        </label>
                      )}
                    </div>
                  );
                })}
              </div>
              <div className="flex justify-end border-t border-border pt-3 text-right">
                <div><p className="text-xs text-muted-foreground">Total preliminar · sin impuestos añadidos</p><p className="text-xl font-semibold">{datosCotizacion?.moneda ?? "BOB"} {lineasCotizacion.reduce((sum, linea) => sum + Number(linea.cantidad || 0) * Number(linea.precio_lista || 0) * (1 - Number(linea.descuento_porcentaje || 0) / 100), 0).toFixed(2)}</p></div>
              </div>
            </section>
            <aside className="space-y-4 rounded-xl border border-border bg-card p-5">
              <h2 className="font-semibold">Acciones y estado</h2>
              <p className="text-xs text-muted-foreground">{cuentaSeleccionada ? nombreVisibleCliente(cuentaSeleccionada) : "Selecciona un cliente"} · {lineasCotizacion.length} productos</p>
              <div className="border-t border-border pt-4"><p className="text-xs text-muted-foreground">Valor actual</p><p className="mt-1 text-2xl font-bold">{datosCotizacion?.moneda ?? "BOB"} {lineasCotizacion.reduce((sum, linea) => sum + Number(linea.cantidad || 0) * Number(linea.precio_lista || 0) * (1 - Number(linea.descuento_porcentaje || 0) / 100), 0).toLocaleString("es-BO", { minimumFractionDigits: 2 })}</p><span className="mt-2 inline-block rounded-full bg-amber-100 px-3 py-1 text-xs font-medium text-amber-800">Borrador: aún no enviado al cliente</span></div>
              {!hayProductoNuevoSinViabilidadFavorable && <button type="button" onClick={() => { setErrorEnvio(""); setMostrarEnvioModal(true); }} disabled={formalizarCotizacion.isPending || !cuentaComercialId || !lineasCotizacion.length || lineasCotizacion.some((linea) => !Number(linea.cantidad) || !linea.precio_lista.trim())} className="w-full rounded-lg bg-primary px-4 py-3 text-sm font-semibold text-primary-foreground disabled:opacity-50">✓ Guardar y registrar envío</button>}
              {lineasCotizacion.some((linea) => !linea.persistida) && <button type="button" onClick={() => void guardarCotizacion()} disabled={formalizarCotizacion.isPending || !cuentaComercialId} className="w-full rounded-lg border border-border px-4 py-2.5 text-sm font-medium">Guardar borrador</button>}
              {hayProductoNuevoSinViabilidadFavorable && <p className="rounded-lg border border-amber-300 bg-amber-50 p-3 text-xs text-amber-900">Hay un producto nuevo no viable o sin evaluación favorable. Guarda la oferta como borrador; se solicitará la revisión del jefe de producción cuando corresponda.</p>}
              {(!cuentaComercialId || !lineasCotizacion.length) && <p className="rounded-lg border border-amber-300 bg-amber-50 p-3 text-xs text-amber-800">Selecciona el cliente y completa al menos un producto.</p>}
            </aside>
          </div>
        )}
        {ultimaVersionCotizacion && <button type="button" onClick={async () => { try { const pdf = await cotizacionesVersionesApi.pdf(ultimaVersionCotizacion!); const url = URL.createObjectURL(pdf); const enlace = document.createElement("a"); enlace.href = url; enlace.download = `oferta-${ultimaVersionCotizacion}.pdf`; enlace.click(); window.setTimeout(() => URL.revokeObjectURL(url), 1000); } catch { mostrarToast("PDF no disponible", "No se pudo descargar el PDF de esta versión."); } }} className="rounded-lg border border-border bg-card px-4 py-2.5 text-sm font-medium">↓ PDF de la oferta</button>}

        {/* Contenido del paso */}
        <div id="catalogo-productos-oferta" className="min-h-[500px] rounded-xl border border-border bg-card p-6">
          {analizandoViabilidad ? (
            <ViabilidadAnalizando />

          ) : resultadoViabilidad ? (
            <ViabilidadResultado
              resultado={resultadoViabilidad!}
              onContinuarCotizacion={() => {
                setMostrarCotizacion(true);
              }}
              onCompletarEspecificacion={() => {
                setResultadoViabilidad(null);
                setErrorViabilidad(null);
                setStep(2);
              }}
            />

          ) : errorViabilidad ? (
            <ViabilidadResultado
              error={errorViabilidad!}
              onCompletarEspecificacion={() => {
                setErrorViabilidad(null);
                setStep(2);
              }}
            />

          ) : (
            <>
              {step === 1 && (
                <RequerimientoStepBusquedaProducto
                  product={product}
                  onProductSelect={handleProductoSelect}
                  onAddToCart={agregarProductoAlCarrito}
                  versionesEnCarrito={lineasCotizacion.map((linea) => linea.producto_version_id).filter((id): id is number => id !== undefined)}
                  onCreateNew={handleCrearProductoNuevo}
                />
              )}

              {step === 2 && (
                <RequerimientoStepDetalles
                  product={product}
                  viabilidadPrevia={resultadoViabilidadPrevia}
                  evaluandoViabilidadPrevia={evaluandoViabilidadPrevia}
                  errorViabilidadPrevia={errorViabilidadPrevia}
                  esProductoNuevo={esProductoNuevo}
                  cuentaComercialId={cuentaComercialId}
                  setCuentaComercialId={setCuentaComercialId}
                  cantidadUnidades={cantidadUnidades}

                  material={material}
                  setMaterial={setMaterial}
                  materialCotizadorId={materialCotizadorId}
                  setMaterialCotizadorId={setMaterialCotizadorId}
                  materialesCotizador={extraerMaterialesCotizador(materialesCotizadorQuery.data)}
                  cargandoMaterialesCotizador={materialesCotizadorQuery.isLoading}

                  micraje={micraje}
                  setMicraje={setMicraje}

                  colorBolsa={colorBolsa}
                  setColorBolsa={setColorBolsa}

                  variantesColor={variantesColor}
                  setVariantesColor={setVariantesColor}

                  opacidad={opacidad}
                  setOpacidad={setOpacidad}

                  tratamientosAcabadosEspeciales={
                    tratamientosAcabadosEspeciales
                  }
                  setTratamientosAcabadosEspeciales={
                    setTratamientosAcabadosEspeciales
                  }

                  aptoAlimento={aptoAlimento}
                  setAptoAlimento={setAptoAlimento}

                  impresion={impresion}
                  setImpresion={setImpresion}

                  colorImpresion={colorImpresion}
                  setColorImpresion={setColorImpresion}
                  archivoColorImpresion={archivoColorImpresion}
                  setArchivoColorImpresion={setArchivoColorImpresion}

                  tipoImpresion={tipoImpresion}
                  setTipoImpresion={setTipoImpresion}

                  tratamientoImpresion={tratamientoImpresion}
                  setTratamientoImpresion={setTratamientoImpresion}

                  posicionImpresion={posicionImpresion}
                  setPosicionImpresion={setPosicionImpresion}

                  distanciaImpresionSuperior={
                    distanciaImpresionSuperior
                  }
                  setDistanciaImpresionSuperior={
                    setDistanciaImpresionSuperior
                  }

                  distanciaImpresionInferior={
                    distanciaImpresionInferior
                  }
                  setDistanciaImpresionInferior={
                    setDistanciaImpresionInferior
                  }

                  distanciaImpresionIzquierda={
                    distanciaImpresionIzquierda
                  }
                  setDistanciaImpresionIzquierda={
                    setDistanciaImpresionIzquierda
                  }

                  distanciaImpresionDerecha={
                    distanciaImpresionDerecha
                  }
                  setDistanciaImpresionDerecha={
                    setDistanciaImpresionDerecha
                  }

                  caraImpresion={caraImpresion}
                  setCaraImpresion={setCaraImpresion}

                  otrasCaracteristicas={otrasCaracteristicas}
                  setOtrasCaracteristicas={setOtrasCaracteristicas}

                  anchoDoblado={anchoDoblado}
                  setAnchoDoblado={setAnchoDoblado}

                  anchoDesdoblado={anchoDesdoblado}
                  setAnchoDesdoblado={setAnchoDesdoblado}

                  largoDoblado={largoDoblado}
                  setLargoDoblado={setLargoDoblado}

                  largoDesdoblado={largoDesdoblado}
                  setLargoDesdoblado={setLargoDesdoblado}

                  fuelle={fuelle}
                  setFuelle={setFuelle}

                  fuelleIzquierdo={fuelleIzquierdo}
                  setFuelleIzquierdo={setFuelleIzquierdo}

                  fuelleDerecho={fuelleDerecho}
                  setFuelleDerecho={setFuelleDerecho}

                  fuelleInferior={fuelleInferior}
                  setFuelleInferior={setFuelleInferior}

                  fuelleSuperior={fuelleSuperior}
                  setFuelleSuperior={setFuelleSuperior}

                  capas={capas}
                  setCapas={setCapas}

                  tipoTroquel={tipoTroquel}
                  setTipoTroquel={setTipoTroquel}

                  tipoSello={tipoSello}
                  setTipoSello={setTipoSello}

                  tipoPestana={tipoPestana}
                  setTipoPestana={setTipoPestana}

                  anchoBobina={anchoBobina}
                  setAnchoBobina={setAnchoBobina}

                  diametro={diametro}
                  setDiametro={setDiametro}

                  diametroNucleo={diametroNucleo}
                  setDiametroNucleo={setDiametroNucleo}

                  tipoNucleo={tipoNucleo}
                  setTipoNucleo={setTipoNucleo}

                  peso={peso}
                  setPeso={setPeso}

                  longitud={longitud}
                  setLongitud={setLongitud}
                />
              )}

              {step === 3 && (
                <RequerimientoStepEntrega
                  cuentaComercialId={cuentaComercialId}
                  setCuentaComercialId={setCuentaComercialId}
                  productoSeleccionado={productoSeleccionado}

                  cantidadUnidades={cantidadUnidades}
                  setCantidadUnidades={setCantidadUnidades}

                  prioridad={prioridad}
                  setPrioridad={setPrioridad}
                  fechaEntrega={fechaEntrega}
                  setFechaEntrega={setFechaEntrega}
                  lugarEntrega={lugarEntrega}
                  setLugarEntrega={setLugarEntrega}
                  tipoLugarEntrega={tipoLugarEntrega}
                  setTipoLugarEntrega={setTipoLugarEntrega}
                  departamentoEntrega={departamentoEntrega}
                  setDepartamentoEntrega={setDepartamentoEntrega}
                  empresaTransporte={empresaTransporte}
                  setEmpresaTransporte={setEmpresaTransporte}
                  sucursalEntrega={sucursalEntrega}
                  setSucursalEntrega={setSucursalEntrega}
                  observaciones={observaciones}
                  setObservaciones={setObservaciones}
                  showCantidad={false}
                  showCliente={false}
                />
              )}

              {step === 4 && (
                <RequerimientoStepConfirmacion
                  cuentaSeleccionada={cuentaSeleccionada}
                  product={product}
                  cantidadUnidades={cantidadUnidades}
                  cantidadKg={cantidadKg}
                  prioridad={prioridad}
                  fechaEntrega={fechaEntrega}
                  descripcion={descripcion}
                  observaciones={observaciones}
                  lugarEntrega={lugarEntrega}
                  material={material}
                  aptoAlimento={aptoAlimento}
                  micraje={micraje}
                  colorBolsa={colorBolsa}
                  opacidad={opacidad}
                  capas={capas}
                  variantesColor={variantesColor}
                  tratamientosAcabadosEspeciales={
                    tratamientosAcabadosEspeciales
                  }
                  impresion={impresion}
                  colorImpresion={colorImpresion}
                  tipoImpresion={tipoImpresion}
                  tratamientoImpresion={tratamientoImpresion}
                  caraImpresion={caraImpresion}
                  posicionImpresion={posicionImpresion}
                  distanciaImpresionSuperior={
                    distanciaImpresionSuperior
                  }
                  distanciaImpresionInferior={
                    distanciaImpresionInferior
                  }
                  distanciaImpresionIzquierda={
                    distanciaImpresionIzquierda
                  }
                  distanciaImpresionDerecha={
                    distanciaImpresionDerecha
                  }
                  otrasCaracteristicas={otrasCaracteristicas}
                  anchoDoblado={anchoDoblado}
                  anchoDesdoblado={anchoDesdoblado}
                  largoDoblado={largoDoblado}
                  largoDesdoblado={largoDesdoblado}
                  fuelle={fuelle}
                  fuelleIzquierdo={fuelleIzquierdo}
                  fuelleDerecho={fuelleDerecho}
                  fuelleInferior={fuelleInferior}
                  fuelleSuperior={fuelleSuperior}
                  tipoTroquel={tipoTroquel}
                  tipoSello={tipoSello}
                  tipoPestana={tipoPestana}
                  anchoBobina={anchoBobina}
                  diametro={diametro}
                  diametroNucleo={diametroNucleo}
                  tipoNucleo={tipoNucleo}
                  peso={peso}
                  longitud={longitud}
                />
              )}
            </>
          )}
        </div>

        {/* Navegación */}
        {!analizandoViabilidad &&
          !resultadoViabilidad &&
          !errorViabilidad && (
            modoCatalogoExistente && step === 3 ? <div className="flex justify-between border-t border-border px-6 py-4"><button type="button" onClick={() => setStep(1)} className="rounded-lg px-4 py-2.5 text-sm font-medium hover:bg-secondary">Volver al catálogo</button><button type="button" onClick={() => void guardarCotizacion()} disabled={formalizarCotizacion.isPending || !cuentaComercialId || lineasCotizacion.some((linea) => !Number(linea.cantidad) || !linea.precio_lista.trim() || Number(linea.precio_lista) < 0)} className="rounded-lg bg-primary px-5 py-2.5 text-sm font-medium text-primary-foreground disabled:opacity-50">{formalizarCotizacion.isPending ? "Guardando…" : "Guardar cotización"}</button></div> : !modoCatalogoExistente && (step !== 1 || esProductoNuevo) && <RequerimientoNavigation
              step={step}
              onNext={nextStep}
              onPrevious={previousStep}
              onCancel={resetWizard}
              onSubmit={handleAnalizarViabilidad}
              submitting={evaluarViabilidad.isPending}
            />
          )}

      </>}

      {/* Modal de confirmación de producto */}
      {productoSeleccionado && !modoCatalogoExistente && (
        <ProductoConfirmacionModal
          open={showConfirmacionModal}
          producto={productoSeleccionado}
          productType={product}
          onConfirm={handleConfirmarProducto}
          onSearchAnother={handleBuscarOtroProducto}
          onClose={handleBuscarOtroProducto}
        />
      )}

      <RegistrarEnvioComercialModal open={mostrarEnvioModal} pending={formalizarCotizacion.isPending} medio={medioEnvio} detalle={detalleEnvio} archivo={archivoEnvio} recordatorio={recordatorioEnvio} fechaRecordatorio={fechaRecordatorioEnvio} horaRecordatorio={horaRecordatorioEnvio} error={errorEnvio} onClose={() => setMostrarEnvioModal(false)} onMedio={setMedioEnvio} onDetalle={setDetalleEnvio} onArchivo={setArchivoEnvio} onFileError={setErrorEnvio} onRecordatorio={setRecordatorioEnvio} onFechaRecordatorio={(fecha) => { setFechaRecordatorioEnvio(fecha); setErrorEnvio(""); }} onHoraRecordatorio={(hora) => { setHoraRecordatorioEnvio(hora); setErrorEnvio(""); }} onConfirm={() => void guardarCotizacion({ medio: medioEnvio, detalle: detalleEnvio.trim(), recordatorio: recordatorioEnvio, fecha: fechaRecordatorioEnvio, hora: horaRecordatorioEnvio }, archivoEnvio)} />

      {mostrarCotizacion && <CotizacionModal
        open
        onClose={() => setMostrarCotizacion(false)}
        cuenta={cuentaSeleccionada}
        producto={productoSeleccionado}
        productoNombre={productoSeleccionado?.producto_nombre || descripcion || (product === "bag" ? "Bolsa solicitada" : "Bobina solicitada")}
        productType={product}
        cantidadUnidades={cantidadUnidades}
        cantidadKg={cantidadKg}
        fechaEntrega={fechaEntrega}
        observaciones={observaciones}
        resultadoViabilidad={resultadoViabilidad}
        onCrear={handleCrearCotizacion}
      />}
      <NuevaCuentaComercialWizard open={mostrarNuevoCliente} onClose={() => setMostrarNuevoCliente(false)} onSuccess={(id) => { setCuentaComercialId(id); setMostrarNuevoCliente(false); }} />
      <Toast
        open={toast}
        title={toastTitle}
        description={toastDescription}
        onClose={() => setToast(false)}
      />

      <ProductoComercialWizardModal
        open={mostrarNuevoProducto}
        modo="solicitud_comercial"
        onClose={() => setMostrarNuevoProducto(false)}
        onSolicitudCreada={(request, datosCantidad, evaluacionViabilidad) => {
          const tipoProducto = request.especificacion_bolsa
            ? "bolsa"
            : request.especificacion_bobina
              ? "bobina"
              : null;

          if (!tipoProducto) {
            mostrarToast(
              "Error en la especificación",
              "No se pudo determinar si el producto es una bolsa o una bobina."
            );
            return;
          }

          const nuevaLinea: CotizacionLineaBorrador = {
            key: `solicitud-${Date.now()}`,
            tipo_producto: tipoProducto,

            // Todavía no existe una versión oficial.
            producto_version_id: undefined,

            // Especificación técnica preliminar.
            especificacion: {
              categoria_producto: request.producto.categoria,
              ...request.version,
            },

            // Especificaciones particulares.
            especificacion_bolsa:
              tipoProducto === "bolsa"
                ? request.especificacion_bolsa
                : undefined,

            especificacion_bobina:
              tipoProducto === "bobina"
                ? request.especificacion_bobina
                : undefined,

            cantidad: datosCantidad.cantidad,
            precio_lista: "",
            descuento_porcentaje: "0",
            costo_estimado: null,
            unidad_comercial: datosCantidad.unidad_comercial,
            venta_por: tipoProducto === "bobina" ? "bobina" : "bolsa",

            peso_kg:
              tipoProducto === "bobina"
                ? String(request.especificacion_bobina?.peso ?? "") || null
                : null,

            nombre: request.producto.nombre,
            codigo: "Pendiente de confirmación",
            resultado_viabilidad: (() => {
              const estado = evaluacionViabilidad?.estado_global
                ?.trim()
                .toLowerCase();

              if (estado === "viable" || evaluacionViabilidad?.viable_global === true) {
                return "viable";
              }
              if (estado === "no_viable" || evaluacionViabilidad?.viable_global === false) {
                return "no_viable";
              }
              return "pendiente";
            })(),
            detalle_viabilidad: obtenerDetalleProblemasViabilidad(evaluacionViabilidad),
          };

          setLineasCotizacion((actuales) => [
            ...actuales,
            nuevaLinea,
          ]);

          // Es un producto nuevo, no uno del catálogo.
          setModoCatalogoExistente(false);
          setEsProductoNuevo(true);
          setProductoSeleccionado(null);

          mostrarToast(
            "Producto solicitado",
            evaluacionViabilidad?.viable_global === true
              ? `${request.producto.nombre} se añadió a la cotización con evaluación viable.`
              : evaluacionViabilidad?.viable_global === false
                ? `${request.producto.nombre} se añadió a la cotización como no viable; deberá guardarse como borrador para revisión técnica.`
                : `${request.producto.nombre} se añadió a la cotización sin evaluación de viabilidad confirmada; deberá guardarse como borrador.`
          );

          setMostrarNuevoProducto(false);
        }}
      />

    </div>
  );
}

function PesoProductoCatalogo({
  productoVersionId,
  cantidad,
  lineaKey,
  onPesosChange,
}: {
  productoVersionId: number;
  cantidad: string;
  lineaKey: string;
  onPesosChange: (lineaKey: string, pesos: PesosProductoResponse | null) => void;
}) {
  const [pesos, setPesos] = useState<PesosProductoResponse | null>(null);
  const [calculando, setCalculando] = useState(false);
  const cantidadNumerica = Number(cantidad);

  useEffect(() => {
    let vigente = true;
    const temporizador = window.setTimeout(async () => {
      if (!cantidad.trim() || !Number.isFinite(cantidadNumerica) || cantidadNumerica <= 0) {
        setPesos(null);
        onPesosChange(lineaKey, null);
        setCalculando(false);
        return;
      }
      setCalculando(true);
      try {
        const resultado = await api.post<PesosProductoResponse>(
          "/comercial/cotizaciones/calcular-peso/",
          { producto_version_id: productoVersionId, cantidad },
        );
        if (vigente) {
          setPesos(resultado);
          onPesosChange(lineaKey, resultado);
        }
      } catch (error) {
        if (vigente) {
          console.error("No se pudo calcular el peso del producto", error);
          setPesos(null);
          onPesosChange(lineaKey, null);
        }
      } finally {
        if (vigente) setCalculando(false);
      }
    }, 250);

    return () => {
      vigente = false;
      window.clearTimeout(temporizador);
    };
  }, [productoVersionId, cantidad, cantidadNumerica, lineaKey, onPesosChange]);

  return (
    <div className="grid grid-cols-2 gap-2 lg:col-span-2 lg:col-start-2" aria-live="polite">
      <label className="text-xs text-muted-foreground">Peso por unidad (kg)
        <input type="text" readOnly value={pesos?.peso_unitario_kg ?? ""} placeholder={calculando ? "Calculando…" : "—"} className="mt-1 w-full rounded border border-border bg-muted px-2 py-2 text-sm text-foreground" />
      </label>
      <label className="text-xs text-muted-foreground">Peso total (kg)
        <input type="text" readOnly value={pesos?.peso_total_kg ?? ""} placeholder={calculando ? "Calculando…" : "—"} className="mt-1 w-full rounded border border-border bg-muted px-2 py-2 text-sm font-medium text-foreground" />
      </label>
    </div>
  );
}

function PesoProductoNuevo({
  tipoProducto,
  cantidad,
  especificacion,
  especificacionBolsa,
  especificacionBobina,
  lineaKey,
  onPesosChange,
}: {
  tipoProducto: "bolsa" | "bobina";
  cantidad: string;
  especificacion: Record<string, unknown>;
  especificacionBolsa?: Record<string, unknown>;
  especificacionBobina?: Record<string, unknown>;
  lineaKey: string;
  onPesosChange: (lineaKey: string, pesos: PesosProductoResponse | null) => void;
}) {
  const [pesos, setPesos] = useState<PesosProductoResponse | null>(null);
  const [calculando, setCalculando] = useState(false);
  const especificacionPayload = {
    tipo_producto: tipoProducto,
    especificacion,
    especificacion_bolsa: especificacionBolsa,
    especificacion_bobina: especificacionBobina,
  };

  useEffect(() => {
    let vigente = true;
    const temporizador = window.setTimeout(async () => {
      const cantidadNumerica = Number(cantidad);
      if (!cantidad.trim() || !Number.isFinite(cantidadNumerica) || cantidadNumerica <= 0) {
        setPesos(null);
        onPesosChange(lineaKey, null);
        setCalculando(false);
        return;
      }
      setCalculando(true);
      try {
        const resultado = await api.post<PesosProductoResponse>(
          "/comercial/cotizaciones/calcular-peso/",
          { cantidad, datos_especificacion: especificacionPayload },
        );
        if (vigente) {
          setPesos(resultado);
          onPesosChange(lineaKey, resultado);
        }
      } catch (error) {
        if (vigente) {
          console.error("No se pudo calcular el peso de la especificación nueva", error);
          setPesos(null);
          onPesosChange(lineaKey, null);
        }
      } finally {
        if (vigente) setCalculando(false);
      }
    }, 250);
    return () => {
      vigente = false;
      window.clearTimeout(temporizador);
    };
  }, [cantidad, tipoProducto, especificacion, especificacionBolsa, especificacionBobina, lineaKey, onPesosChange]);

  return (
    <div className="grid grid-cols-2 gap-2 lg:col-span-2 lg:col-start-2" aria-live="polite">
      <label className="text-xs text-muted-foreground">Peso por unidad (kg)
        <input type="text" readOnly value={pesos?.peso_unitario_kg ?? ""} placeholder={calculando ? "Calculando…" : "Complete material y medidas"} className="mt-1 w-full rounded border border-border bg-muted px-2 py-2 text-sm text-foreground" />
      </label>
      <label className="text-xs text-muted-foreground">Peso total (kg)
        <input type="text" readOnly value={pesos?.peso_total_kg ?? ""} placeholder={calculando ? "Calculando…" : "—"} className="mt-1 w-full rounded border border-border bg-muted px-2 py-2 text-sm font-medium text-foreground" />
      </label>
    </div>
  );
}

