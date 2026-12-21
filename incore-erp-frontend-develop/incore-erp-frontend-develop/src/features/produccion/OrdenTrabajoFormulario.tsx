import { useEffect, useMemo, useRef, useState } from "react";
import { ArrowLeft, Eye, FileText, X } from "lucide-react";
import Button from "@/components/ui/Button";
import OrdenTrabajoStepper, { type OrdenTrabajoStep } from "./components/OrdenTrabajoStepper";
import OrdenTrabajoStepPanel from "./components/OrdenTrabajoStepPanel";
import OrdenTrabajoStepFooter from "./components/OrdenTrabajoStepFooter";
import type { PedidoDetalleVista, SnapshotValor } from "@/features/comercial/comercial.types";
import PdfPreviewModal from "@/features/productos/PDFPreViewModal";
import ConfirmDialog from "@/components/feedback/ConfirmDialog";
import type { PedidoHabilitadoConDetalles } from "./ordenes-trabajo-api";
import { ordenesTrabajoApi } from "./ordenes-trabajo-api";
import { useActualizarParametrosOT, useParametrosOT } from "./ordenes-trabajo.hooks";
import type {
  ParametrosExtrusionOT,
  ParametrosFlexografiaOT,
  ColorParametroFlexografiaOT,
  ParametrosConfeccionOT,
} from "./ordenes-trabajo-api";
import { ExtrusionOTFields, FlexografiaOTFields, ConfeccionOTFields } from "./steps/ParametrosOTFields";

type DatosRevisionOT = Record<string, any>;

const valorSnapshot = (value: SnapshotValor | undefined): string | boolean => {
  if (value === null || value === undefined) return "";
  if (typeof value === "boolean") return value;
  if (Array.isArray(value)) return value.map(String).join(", ");
  if (typeof value === "object") return JSON.stringify(value);
  return String(value);
};

type Props = {
  pedido: PedidoHabilitadoConDetalles;
  line: PedidoDetalleVista;
  onClose: () => void;
  modo?: "revision" | "edicion";
  ordenProduccionId?: number;
};

type FieldDefinition = {
  key: string;
  label: string;
  type?: "text" | "number" | "boolean";
  suffix?: string;
};

type SectionDefinition = {
  title: string;
  description?: string;
  fields: FieldDefinition[];
};

const bobinaFields: FieldDefinition[] = [
  { key: "ancho_bobina", label: "Ancho", type: "number", suffix: "cm" },
  { key: "ancho_doblado_bobina", label: "Ancho doblado", type: "number", suffix: "cm" },
  { key: "largo_desdoblado_bobina", label: "Largo desdoblado", type: "number", suffix: "cm" },
  { key: "largo_doblado_bobina", label: "Largo doblado", type: "number", suffix: "cm" },
  { key: "fuelle_izquierdo_bobina", label: "Fuelle izquierdo", type: "number", suffix: "cm" },
  { key: "fuelle_derecho_bobina", label: "Fuelle derecho", type: "number", suffix: "cm" },
  { key: "fuelle_superior_bobina", label: "Fuelle superior", type: "number", suffix: "cm" },
  { key: "fuelle_inferior_bobina", label: "Fuelle inferior", type: "number", suffix: "cm" },
  { key: "configuracion_pelicula", label: "Configuración de película" },
  { key: "diametro", label: "Diámetro", type: "number", suffix: "cm" },
  { key: "diametro_nucleo", label: "Diámetro del núcleo", type: "number", suffix: "cm" },
  { key: "tipo_nucleo", label: "Tipo de núcleo" },
  { key: "peso_bobina", label: "Peso", type: "number", suffix: "kg" },
  { key: "longitud", label: "Longitud", type: "number", suffix: "m" },
  { key: "otras_caracteristicas_bobina", label: "Otras características" },
];

function snapshotValue(source: Record<string, SnapshotValor> | null | undefined, key: string) {
  return source?.[key];
}

function buildInitialValues(line: PedidoDetalleVista): DatosRevisionOT {
  const snapshot = line.especificacion_snapshot;
  const version = snapshot?.version ?? {};
  const product = line.producto_version;
  const bag = snapshot?.especificacion_bolsa ?? {};
  const roll = snapshot?.especificacion_bobina ?? {};
  const requested = line.especificacion_producto_solicitado_version;
  const getVersion = (key: string, fallback?: SnapshotValor) =>
    valorSnapshot(snapshotValue(version, key) ?? fallback);

  const values: DatosRevisionOT = {
    material: getVersion("material", product?.material ?? requested?.material),
    color_bolsa: getVersion("color_bolsa", product?.color_bolsa),
    metros: getVersion("metros", product?.metros),
    capas: getVersion("capas", product?.capas ?? requested?.capas),
    micraje: getVersion("micraje", product?.micraje ?? requested?.micraje),
    medio: getVersion("medio", product?.medio),
    refilado: getVersion("refilado", product?.refilado),
    laminado: getVersion("laminado", product?.laminado),
    impresion: valorSnapshot(
      snapshotValue(version, "impresion") ??
      product?.impresion ??
      requested?.impresion
    ),
    cara_impresion: getVersion("cara_impresion"),
    tipo_impresion: getVersion("tipo_impresion"),
    tratamiento_impresion: getVersion("tratamiento_impresion", requested?.tratamiento_impresion),
    colores_cara_a: getVersion("colores_cara_a"),
    colores_cara_b: getVersion("colores_cara_b"),
    tipo_impresion_cara_a: getVersion("tipo_impresion_cara_a"),
    tipo_impresion_cara_b: getVersion("tipo_impresion_cara_b"),
    numero_rodillo_cara_a: getVersion("numero_rodillo_cara_a"),
    numero_rodillo_cara_b: getVersion("numero_rodillo_cara_b"),
    denominacion_arte_cara_a: getVersion("denominacion_arte_cara_a"),
    denominacion_arte_cara_b: getVersion("denominacion_arte_cara_b"),
    color_impresion: getVersion("color_impresion", product?.color_impresion ?? requested?.color_impresion),
    ancho_desdoblado: valorSnapshot(snapshotValue(bag, "ancho_desdoblado")),
    ancho_doblado: valorSnapshot(snapshotValue(bag, "ancho_doblado")),
    largo_desdoblado: valorSnapshot(snapshotValue(bag, "largo_desdoblado")),
    largo_doblado: valorSnapshot(snapshotValue(bag, "largo_doblado")),
    fuelle: valorSnapshot(snapshotValue(bag, "fuelle")),
    fuelle_izquierdo: valorSnapshot(snapshotValue(bag, "fuelle_izquierdo")),
    fuelle_derecho: valorSnapshot(snapshotValue(bag, "fuelle_derecho")),
    fuelle_superior: valorSnapshot(snapshotValue(bag, "fuelle_superior")),
    fuelle_inferior: valorSnapshot(snapshotValue(bag, "fuelle_inferior")),
    tipo_sello: valorSnapshot(snapshotValue(bag, "tipo_sello")),
    tipo_troquel: valorSnapshot(snapshotValue(bag, "tipo_troquel")),
    pestana: valorSnapshot(snapshotValue(bag, "pestana")),
    acabado_especial: valorSnapshot(snapshotValue(bag, "acabado_especial")),
    otras_caracteristicas: valorSnapshot(snapshotValue(bag, "otras_caracteristicas")),
    ancho_bobina: valorSnapshot(snapshotValue(roll, "ancho")),
    ancho_doblado_bobina: valorSnapshot(snapshotValue(roll, "ancho_doblado")),
    largo_desdoblado_bobina: valorSnapshot(snapshotValue(roll, "largo_desdoblado")),
    largo_doblado_bobina: valorSnapshot(snapshotValue(roll, "largo_doblado")),
    fuelle_izquierdo_bobina: valorSnapshot(snapshotValue(roll, "fuelle_izquierdo")),
    fuelle_derecho_bobina: valorSnapshot(snapshotValue(roll, "fuelle_derecho")),
    fuelle_superior_bobina: valorSnapshot(snapshotValue(roll, "fuelle_superior")),
    fuelle_inferior_bobina: valorSnapshot(snapshotValue(roll, "fuelle_inferior")),
    configuracion_pelicula: valorSnapshot(snapshotValue(roll, "configuracion_pelicula")),
    diametro: valorSnapshot(snapshotValue(roll, "diametro")),
    diametro_nucleo: valorSnapshot(snapshotValue(roll, "diametro_nucleo")),
    tipo_nucleo: valorSnapshot(snapshotValue(roll, "tipo_nucleo")),
    peso_bobina: valorSnapshot(snapshotValue(roll, "peso")),
    longitud: valorSnapshot(snapshotValue(roll, "longitud")),
    otras_caracteristicas_bobina: valorSnapshot(snapshotValue(roll, "otras_caracteristicas")),
  };

  const hasBag = Boolean(snapshot?.especificacion_bolsa);
  const extrusionWidth = hasBag
    ? (values.fuelle
      ? (values.ancho_doblado || values.ancho_desdoblado)
      : (values.ancho_desdoblado || values.ancho_doblado))
    : values.ancho_bobina;
  values.ancho_requerido_extrusion = extrusionWidth || "";
  return values;
}

function Section({ title, description, fields, values, onChange }: SectionDefinition & {
  values: DatosRevisionOT;
  onChange: (key: string, value: string | boolean) => void;
}) {
  const visibleFields = fields.filter((field) => {
    if (
      field.key.startsWith("fuelle_") &&
      !field.key.endsWith("_bobina") &&
      values.fuelle === false
    ) {
      return false;
    }
    return field.type === "boolean" || values[field.key] !== undefined;
  });
  return (
    <section className="space-y-3">
      {(title || description) && (
        <div>
          {title && <h3 className="font-semibold text-foreground">{title}</h3>}
          {description && <p className="mt-1 text-xs text-muted-foreground">{description}</p>}
        </div>
      )}
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {visibleFields.map((field) => (
          <label key={field.key} className="block min-w-0 space-y-1.5 text-sm">
            <span className="font-medium text-foreground">{field.label}</span>
            {field.type === "boolean" ? (
              <select
                value={
                  values[field.key] === true
                    ? "true"
                    : values[field.key] === false
                      ? "false"
                      : ""
                }
                onChange={(event) => {
                  const value = event.target.value;
                  onChange(
                    field.key,
                    value === "true" ? true : value === "false" ? false : ""
                  );
                }}
                className="h-10 w-full rounded-md border border-border bg-background px-3 text-sm"
              >
                <option value="">Sin información</option>
                <option value="true">Sí</option>
                <option value="false">No</option>
              </select>
            ) : (
              <span className="flex h-10 items-center rounded-md border border-border bg-background focus-within:border-primary">
                <input
                  type={field.type === "number" ? "number" : "text"}
                  step={field.type === "number" ? "any" : undefined}
                  value={String(values[field.key] ?? "")}
                  onChange={(event) => onChange(field.key, event.target.value)}
                  className="h-full min-w-0 flex-1 rounded-md bg-transparent px-3 text-sm outline-none"
                />
                {field.suffix && <span className="px-3 text-xs text-muted-foreground">{field.suffix}</span>}
              </span>
            )}
          </label>
        ))}
      </div>
    </section>
  );
}


const textoOT = (value: string | boolean | undefined): string =>
  value === undefined || value === null ? "" : String(value);

const listaColoresOT = (value: string | boolean | undefined): string[] => {
  if (typeof value !== "string" || !value.trim()) return [];

  return value
    .split(",")
    .map((color) => color.trim())
    .filter(Boolean);
};

const contarColoresUnicosOT = (colores: string[]): number =>
  new Set(
    colores
      .map((color) => color.trim().toLowerCase())
      .filter(Boolean),
  ).size;

function crearParametrosInicialesRevision(values: DatosRevisionOT) {
  return {
    extrusion: {
      id: 0, orden_produccion: 0, material: textoOT(values.material),
      ancho_extrusion: textoOT(values.ancho_doblado || values.ancho_requerido_extrusion) || null,
      ancho_desdoblado: textoOT(values.ancho_desdoblado) || null,
      micraje: textoOT(values.micraje) || null, metros: textoOT(values.metros) || null,
      rodillo: null, tratado: tratadoSegunCaras(values), refilado: textoOT(values.refilado),
      laminado: textoOT(values.laminado), medio: textoOT(values.medio),
      fuelle: typeof values.fuelle === "boolean" ? values.fuelle : null,
      fuelle_izquierdo: textoOT(values.fuelle_izquierdo) || null,
      fuelle_derecho: textoOT(values.fuelle_derecho) || null,
      fuelle_superior: textoOT(values.fuelle_superior) || null,
      fuelle_inferior: textoOT(values.fuelle_inferior) || null,
      configuracion_pelicula: textoOT(values.configuracion_pelicula),
      diametro_nucleo: textoOT(values.diametro_nucleo) || null,
      tipo_nucleo: textoOT(values.tipo_nucleo), created_at: "", updated_at: "",
    } as ParametrosExtrusionOT,
    flexografia: {
      id: 0, orden_produccion: 0, arte_a: null, arte_b: null,
      colores_impresion: listaColoresOT(values.color_impresion),
      detalles_color: ["cara_a", ...(values.cara_impresion === "dos_caras" ? ["cara_b"] : [])]
        .flatMap((cara) => Array.from({ length: 6 }, (_, index) => ({
          cara: cara as "cara_a" | "cara_b",
          numero_color: index + 1,
          color: listaColoresOT(values.color_impresion)[index] ?? "",
          lpi: null,
          bcm: null,
          peso_inicial: null,
          peso_final: null,
          aplicacion: "",
          viscosidad: null,
        }))),
      cantidad_colores: contarColoresUnicosOT(listaColoresOT(values.color_impresion)),
      tratamiento: textoOT(values.tratamiento_impresion),
      metros_min: null,
      tipo_tratado: "",
      tipo_trabajo: "",
      modalidad_impresion: "",
      peso_inicial: null,
      peso_final: null,
      observaciones: "",
      rodillo_cara_a: null, rodillo_cara_b: null, tesa: "", tesa_catalogo: null,
      espesor_tesa: null, pintura: null, alcohol: null, solvente: null, acetato: null,
      espesor_cliche: null, pz: null, lpi: null, bcm: null, aplicacion_placa: "",
      viscosidad: null, created_at: "", updated_at: "",
    } as ParametrosFlexografiaOT,
    confeccion: {
      id: 0, orden_produccion: 0, tipo_troquel: textoOT(values.tipo_troquel),
      tipo_sello: textoOT(values.tipo_sello), ancho_confeccion: textoOT(values.ancho_desdoblado) || null,
      largo_confeccion: textoOT(values.largo_desdoblado) || null, asa: null,
      numero_troquel: "", created_at: "", updated_at: "",
    } as ParametrosConfeccionOT,
  };
}

function tratadoSegunCaras(values: DatosRevisionOT): "1 CARA" | "2 CARAS" | "NO" {
  if (values.cara_impresion === "una_cara") return "1 CARA";
  if (values.cara_impresion === "dos_caras") return "2 CARAS";
  return "NO";
}

const valorCaraImpresion = (values: DatosRevisionOT): "una_cara" | "dos_caras" | "" =>
  values.cara_impresion === "una_cara" || values.cara_impresion === "dos_caras"
    ? values.cara_impresion
    : "";

function parametrosFlexografiaPorCaras(
  parametros: ParametrosFlexografiaOT | null,
  caras: "una_cara" | "dos_caras" | "",
): ParametrosFlexografiaOT | null {
  if (!parametros) return null;
  const carasVisibles: Array<"cara_a" | "cara_b"> = caras === "dos_caras"
    ? ["cara_a", "cara_b"]
    : ["cara_a"];
  const detalles = [...(parametros.detalles_color ?? [])];
  for (const cara of carasVisibles) {
    for (let numero = 1; numero <= 6; numero += 1) {
      if (detalles.some((row) => row.cara === cara && row.numero_color === numero)) continue;
      detalles.push({
        cara,
        numero_color: numero,
        color: cara === "cara_a" ? parametros.colores_impresion?.[numero - 1] ?? "" : "",
        lpi: null,
        bcm: null,
        peso_inicial: null,
        peso_final: null,
        aplicacion: "",
        viscosidad: null,
      });
    }
  }
  const completo = {
    ...parametros,
    detalles_color: detalles.sort(
      (a, b) => a.cara.localeCompare(b.cara) || a.numero_color - b.numero_color,
    ),
  };
  if (caras !== "una_cara") return completo;
  return {
    ...completo,
    arte_b: null,
    rodillo_cara_b: null,
  };
}

function valoresRevisionPorCaras(values: DatosRevisionOT) {
  if (valorCaraImpresion(values) !== "una_cara") return values;
  return {
    ...values,
    colores_cara_b: "",
    tipo_impresion_cara_b: "",
    numero_rodillo_cara_b: "",
    denominacion_arte_cara_b: "",
  };
}


export default function OrdenTrabajoFormulario({
  pedido,
  line,
  onClose,
  modo = "revision",
  ordenProduccionId,
}: Props) {
  const esModoEdicion = modo === "edicion";

  const {
    data: parametrosOT,
    isLoading: cargandoParametros,
    isError: errorParametros,
    error: detalleErrorParametros,
  } = useParametrosOT(
    esModoEdicion ? (ordenProduccionId ?? null) : null,
  );
  const actualizarParametros = useActualizarParametrosOT();

  const initialValues = useMemo(() => buildInitialValues(line), [line]);
  const [values, setValues] = useState<DatosRevisionOT>(initialValues);
  const [observaciones, setObservaciones] = useState("");
  const [loteActual, setLoteActual] = useState<string | null>(line.orden_produccion_lote);
  const [previewPdf, setPreviewPdf] = useState<Blob | null>(null);
  const [error, setError] = useState("");
  const [guardadoExitoso, setGuardadoExitoso] = useState(false);
  const [previewLoading, setPreviewLoading] = useState(false);
  const [generandoOT, setGenerandoOT] = useState(false);
  const [confirmarGeneracionOT, setConfirmarGeneracionOT] = useState(false);
  const generacionOTEnCurso = useRef(false);
  const [guardandoBorrador, setGuardandoBorrador] = useState(false);
  const [cargandoBorrador, setCargandoBorrador] = useState(!esModoEdicion);
  const [fechaGuardadoBorrador, setFechaGuardadoBorrador] = useState<string | null>(null);
  const [currentStep, setCurrentStep] = useState(0);

  // Los parámetros planificados de la OT se mantienen separados
  // de la especificación técnica original utilizada para el PDF.
  const [parametrosExtrusion, setParametrosExtrusion] =
    useState<ParametrosExtrusionOT | null>(null);
  const [parametrosFlexografia, setParametrosFlexografia] =
    useState<ParametrosFlexografiaOT | null>(null);
  const [cantidadColoresManual, setCantidadColoresManual] = useState(false);
  const [parametrosConfeccion, setParametrosConfeccion] =
    useState<ParametrosConfeccionOT | null>(null);

  useEffect(() => {
    setLoteActual(line.orden_produccion_lote ?? null);
  }, [line.id, line.orden_produccion_lote]);

  useEffect(() => {
    if (!esModoEdicion || !parametrosOT) return;

    setParametrosExtrusion(parametrosOT.extrusion
      ? { ...parametrosOT.extrusion, tratado: tratadoSegunCaras(initialValues) }
      : null);
    setParametrosFlexografia(parametrosOT.flexografia);
    setCantidadColoresManual(true);
    setParametrosConfeccion(parametrosOT.confeccion);
  }, [esModoEdicion, parametrosOT, initialValues]);

  useEffect(() => {
    if (esModoEdicion) return;
    const iniciales = crearParametrosInicialesRevision(initialValues);
    setParametrosExtrusion(iniciales.extrusion);
    setParametrosFlexografia(iniciales.flexografia);
    setCantidadColoresManual(false);
    setParametrosConfeccion(iniciales.confeccion);
  }, [esModoEdicion, initialValues]);

  // Recuperar el avance guardado al volver a abrir la revisión del pedido.
  useEffect(() => {
    if (esModoEdicion) return;
    let activo = true;
    setCargandoBorrador(true);
    ordenesTrabajoApi.obtenerBorradorRevision(line.id)
      .then((borrador) => {
        if (!activo || !borrador.existe) return;
        setLoteActual(borrador.lote ?? null);
        const datos = borrador.datos_revision as Record<string, any>;
        setValues((actuales) => ({
          ...actuales,
          ...datos,
          // La cantidad de caras pertenece a la versión aceptada del producto;
          // un borrador antiguo no debe ocultar Flexografía con un valor obsoleto.
          impresion: initialValues.impresion,
          cara_impresion: initialValues.cara_impresion,
        }));
        if (datos.__parametros_ot) {
          setParametrosExtrusion(datos.__parametros_ot.extrusion
            ? {
              ...datos.__parametros_ot.extrusion,
              tratado: tratadoSegunCaras(initialValues),
            }
            : null);
          setParametrosFlexografia(datos.__parametros_ot.flexografia ?? null);
          setCantidadColoresManual(
            Boolean(datos.__parametros_ot.cantidad_colores_manual),
          );
          setParametrosConfeccion(datos.__parametros_ot.confeccion ?? null);
        }
        setObservaciones(borrador.observaciones || "");
        setFechaGuardadoBorrador(borrador.actualizado_en ?? null);
        setGuardadoExitoso(true);
      })
      .catch((loadError) => {
        if (activo) setError(loadError instanceof Error ? `No se pudo recuperar el avance guardado: ${loadError.message}` : "No se pudo recuperar el avance guardado.");
      })
      .finally(() => { if (activo) setCargandoBorrador(false); });
    return () => { activo = false; };
  }, [esModoEdicion, line.id, initialValues]);

  const snapshot = line.especificacion_snapshot;
  const isBag = Boolean(snapshot?.especificacion_bolsa);
  const isRoll = Boolean(snapshot?.especificacion_bobina);
  const carasImpresion = valorCaraImpresion(values);
  const showFlexografia =
    values.impresion === true ||
    values.impresion === "true" ||
    carasImpresion === "una_cara" ||
    carasImpresion === "dos_caras";
  const etiquetaPasoFlexografia = carasImpresion === "una_cara"
    ? "Flexografía · 1 Cara"
    : carasImpresion === "dos_caras"
      ? "Flexografía · 2 Caras"
      : "Flexografía";
  const carasParametrosFlexografia = carasImpresion || (
    parametrosFlexografia?.arte_b || parametrosFlexografia?.rodillo_cara_b ||
      parametrosFlexografia?.detalles_color?.some((row) => row.cara === "cara_b")
      ? "dos_caras"
      : ""
  );
  const stepItems = useMemo<OrdenTrabajoStep[]>(() => {
    if (esModoEdicion) {
      const steps: OrdenTrabajoStep[] = [];
      if (parametrosExtrusion) {
        steps.push({ id: "extrusion", label: "Extrusión", description: "Parámetros de extrusión" });
      }
      if (showFlexografia) {
        steps.push({ id: "flexografia", label: etiquetaPasoFlexografia, description: "Parámetros de impresión" });
      }
      if (parametrosConfeccion) {
        steps.push({ id: "confeccion", label: "Confección", description: "Dimensiones y acabados" });
      }
      return steps;
    }

    const steps: OrdenTrabajoStep[] = [
      { id: "extrusion", label: "Extrusión", description: "Material y dimensiones" },
    ];
    if (showFlexografia) {
      steps.push({ id: "flexografia", label: etiquetaPasoFlexografia, description: "Parámetros de impresión" });
    }
    if (isBag) {
      steps.push({ id: "confeccion", label: "Confección", description: "Dimensiones y acabados" });
    }
    return steps;
  }, [esModoEdicion, parametrosExtrusion, parametrosFlexografia, parametrosConfeccion, showFlexografia, isBag, etiquetaPasoFlexografia]);
  useEffect(() => {
    if (currentStep >= stepItems.length) {
      setCurrentStep(Math.max(0, stepItems.length - 1));
    }
  }, [currentStep, stepItems.length]);
  const activeStep = stepItems[currentStep];
  const productName = line.producto_version?.nombre || snapshot?.nombre || `Producto #${line.id}`;
  const productCode = line.producto_version?.codigo || snapshot?.codigo || `DET-${line.id}`;
  const filename = `Requerimiento_${pedido.pedido.numero}_${productCode}.pdf`;

  const handleChange = (key: string, value: string | boolean) => {
    setGuardadoExitoso(false);
    setValues((current) => {
      const next = { ...current, [key]: value };
      if (key === "ancho_bobina") {
        next.ancho_requerido_extrusion = value;
      } else if (key === "fuelle" || key === "ancho_doblado" || key === "ancho_desdoblado") {
        const hasFuelle = key === "fuelle" ? Boolean(value) : Boolean(next.fuelle);
        next.ancho_requerido_extrusion = hasFuelle ? next.ancho_doblado : next.ancho_desdoblado;
      }
      return next;
    });
  };

  const handleExtrusionChange = (
    field: keyof ParametrosExtrusionOT,
    value: string | number | boolean | null,
  ) => {
    setParametrosExtrusion((current) =>
      current ? { ...current, [field]: value } : current,
    );
  };

  const handleFlexografiaChange = (
    field: keyof ParametrosFlexografiaOT,
    value: string | number | boolean | string[] | ColorParametroFlexografiaOT[] | null,
  ) => {
    if (field === "cantidad_colores") {
      setCantidadColoresManual(true);
      setParametrosFlexografia((current) =>
        current
          ? {
            ...current,
            cantidad_colores: Math.max(0, Math.trunc(Number(value) || 0)),
          }
          : current,
      );
      return;
    }

    setParametrosFlexografia((current) => {
      if (!current) return current;
      const actualizado = { ...current, [field]: value } as ParametrosFlexografiaOT;
      if (field === "colores_impresion" && !cantidadColoresManual) {
        actualizado.cantidad_colores = contarColoresUnicosOT(
          Array.isArray(value)
            ? value.filter((item): item is string => typeof item === "string")
            : [],
        );
      }
      return actualizado;
    });
  };

  const handleSaveArea = async (area: "extrusion" | "flexografia" | "confeccion") => {
    if (!ordenProduccionId) return;
    const parametros = area === "extrusion" ? parametrosExtrusion : area === "flexografia" ? parametrosFlexografia : parametrosConfeccion;
    if (!parametros) return;
    try {
      setError(""); setGuardadoExitoso(false);
      const parametrosArea = area === "flexografia"
        ? parametrosFlexografiaPorCaras(parametros as ParametrosFlexografiaOT, carasImpresion)
        : parametros;
      const payload = { ...parametrosArea } as Record<string, unknown>;
      delete payload.id; delete payload.orden_produccion; delete payload.created_at; delete payload.updated_at;
      await actualizarParametros.mutateAsync({ ordenId: ordenProduccionId, datos: { area, parametros: payload, observacion: observaciones } });
      setGuardadoExitoso(true);
    } catch (saveError) {
      setError(saveError instanceof Error ? saveError.message : `No se pudieron guardar los parámetros de ${area}.`);
    }
  };

  const handleGuardarAvance = async () => {
    try {
      setError("");
      setGuardadoExitoso(false);
      setGuardandoBorrador(true);
      const respuesta = await ordenesTrabajoApi.guardarBorradorRevision(line.id, {
        ...valoresRevisionPorCaras(values),
        __parametros_ot: {
          extrusion: parametrosExtrusion,
          flexografia: showFlexografia
            ? parametrosFlexografiaPorCaras(parametrosFlexografia, carasImpresion)
            : null,
          confeccion: parametrosConfeccion,
          cantidad_colores_manual: cantidadColoresManual,
        },
      }, observaciones);
      setLoteActual(respuesta.lote ?? null);
      setFechaGuardadoBorrador(respuesta.actualizado_en);
      setGuardadoExitoso(true);
    } catch (saveError) {
      setError(saveError instanceof Error ? saveError.message : "No se pudo guardar el avance de la revisión.");
    } finally {
      setGuardandoBorrador(false);
    }
  };

  const handlePreview = async () => {
    try {
      setError("");
      setPreviewPdf(null);
      setPreviewLoading(true);
      const datosRevisionPdf = {
        ...valoresRevisionPorCaras(values),
        __parametros_ot: {
          extrusion: parametrosExtrusion,
          flexografia: showFlexografia
            ? parametrosFlexografiaPorCaras(parametrosFlexografia, carasImpresion)
            : null,
          confeccion: parametrosConfeccion,
          mostrar_flexografia: showFlexografia && (esModoEdicion
            ? Boolean(parametrosFlexografia)
            : showFlexografia),
          mostrar_confeccion: esModoEdicion
            ? Boolean(parametrosConfeccion)
            : isBag,
        },
      };
      const blob = await ordenesTrabajoApi.previsualizarRequerimiento(
        line.id,
        datosRevisionPdf,
        observaciones,
      );
      setPreviewPdf(blob);
    } catch (previewError) {
      setError(previewError instanceof Error ? previewError.message : "No se pudo generar el PDF.");
    } finally {
      setPreviewLoading(false);
    }
  };

  const handleCrearOT = async () => {
    if (generacionOTEnCurso.current) return;
    generacionOTEnCurso.current = true;
    try {
      setError("");
      setGuardadoExitoso(false);
      setGenerandoOT(true);

      // 1. Crear la OT desde el detalle del pedido.
      const respuesta = await ordenesTrabajoApi.crearDesdePedido(
        line.id,
        observaciones,
      );

      const ordenId = respuesta.orden_produccion_id;
      if (!ordenId) {
        throw new Error(
          respuesta.mensaje || "El servidor no devolvió el identificador de la OT.",
        );
      }

      // 2. El backend crea los parámetros iniciales según la ruta del producto.
      const parametrosIniciales =
        await ordenesTrabajoApi.obtenerParametrosOT(ordenId);

      // Guardar los valores editados en los mismos formularios usados en revisión.
      if (parametrosIniciales.extrusion && parametrosExtrusion) {
        const payload = { ...parametrosExtrusion } as Record<string, unknown>;
        delete payload.id; delete payload.orden_produccion; delete payload.created_at; delete payload.updated_at;
        await ordenesTrabajoApi.actualizarParametrosOT(ordenId, { area: "extrusion", parametros: payload, observacion: observaciones });
      }
      if (showFlexografia && parametrosIniciales.flexografia && parametrosFlexografia) {
        const parametrosFlexografiaOT = parametrosFlexografiaPorCaras(parametrosFlexografia, carasImpresion)!;
        const payload = { ...parametrosFlexografiaOT } as Record<string, unknown>;
        delete payload.id; delete payload.orden_produccion; delete payload.created_at; delete payload.updated_at;
        await ordenesTrabajoApi.actualizarParametrosOT(ordenId, { area: "flexografia", parametros: payload, observacion: observaciones });
      }
      if (parametrosIniciales.confeccion && parametrosConfeccion) {
        const payload = { ...parametrosConfeccion } as Record<string, unknown>;
        delete payload.id; delete payload.orden_produccion; delete payload.created_at; delete payload.updated_at;
        await ordenesTrabajoApi.actualizarParametrosOT(ordenId, { area: "confeccion", parametros: payload, observacion: observaciones });
      }

      // El borrador se limpia cuando la OT y los parámetros ya se guardaron.
      try { await ordenesTrabajoApi.eliminarBorradorRevision(line.id); } catch { /* La OT ya fue generada; no revertir el éxito por limpieza. */ }
      setConfirmarGeneracionOT(false);
      onClose();
    } catch (saveError) {
      setError(
        saveError instanceof Error
          ? saveError.message
          : "No se pudo generar la orden de trabajo.",
      );
    } finally {
      generacionOTEnCurso.current = false;
      setGenerandoOT(false);
    }
  };

  if (esModoEdicion && !ordenProduccionId) {
    return (
      <div className="fixed inset-0 z-[90] flex items-center justify-center bg-black/60 p-4">
        <div className="rounded-xl bg-background p-6">
          <p className="text-sm text-destructive">
            No se recibió el identificador de la orden de producción.
          </p>
          <div className="mt-4">
            <Button variant="outline" onClick={onClose}>
              Cerrar
            </Button>
          </div>
        </div>
      </div>
    );
  }

  if (esModoEdicion && cargandoParametros) {
    return (
      <div className="fixed inset-0 z-[90] flex items-center justify-center bg-black/60 p-4">
        <div className="rounded-xl bg-background p-6">
          Cargando parámetros de la orden de producción...
        </div>
      </div>
    );
  }

  if (esModoEdicion && errorParametros) {
    return (
      <div className="fixed inset-0 z-[90] flex items-center justify-center bg-black/60 p-4">
        <div className="max-w-md rounded-xl bg-background p-6">
          <p className="text-sm text-destructive">
            No se pudieron cargar los parámetros de la OT.
            {detalleErrorParametros instanceof Error
              ? ` ${detalleErrorParametros.message}`
              : ""}
          </p>
          <div className="mt-4">
            <Button variant="outline" onClick={onClose}>
              Cerrar
            </Button>
          </div>
        </div>
      </div>
    );
  }

  return (
    <>
      <div className="fixed inset-0 z-[90] flex items-center justify-center bg-black/60 p-3 sm:p-6">
        <section role="dialog" aria-modal="true" aria-label="Revisión técnica para orden de trabajo" className="flex max-h-[95vh] w-full max-w-6xl flex-col overflow-hidden rounded-2xl border border-border bg-background shadow-2xl">
          <header className="flex items-center justify-between gap-3 border-b border-border px-5 py-4">
            <div className="min-w-0">
              <div className="flex items-center gap-2">
                <FileText className="h-5 w-5 text-primary" />
                <h2 className="font-semibold">{esModoEdicion ? "Edición de parámetros de fabricación" : "Revisión técnica de fabricación"}</h2>
              </div>
              <p className="mt-1 truncate text-sm text-muted-foreground">{pedido.pedido.numero} · {productName} · {productCode}</p>
            </div>
            <button type="button" onClick={onClose} aria-label="Cerrar" className="rounded-md p-2 text-muted-foreground hover:bg-muted"><X className="h-5 w-5" /></button>
          </header>

          <div className="min-h-0 flex-1 space-y-4 overflow-y-auto p-4 sm:p-5">
            {esModoEdicion && (
              <section className="rounded-xl border border-primary/20 bg-primary/5 p-4">
                <h3 className="font-semibold">Parámetros de la OT cargados</h3>
                <p className="mt-1 text-sm text-muted-foreground">
                  Orden: {parametrosOT?.numero ?? ordenProduccionId} · Estado: {parametrosOT?.estado ?? "No disponible"}
                </p>
                <p className="mt-2 text-xs text-muted-foreground">
                  Extrusión: {parametrosExtrusion ? "Disponible" : "No configurada"} · Flexografía: {parametrosFlexografia ? "Disponible" : "No configurada"} · Confección: {parametrosConfeccion ? "Disponible" : "No configurada"}
                </p>
              </section>
            )}


            <section className="rounded-xl border border-border p-4">
              <h3 className="mb-3 text-sm font-semibold">Información General</h3>

              <div className="grid gap-4 md:grid-cols-3">
                {/* Primera columna */}
                <div className="grid gap-3">
                  <Info
                    label="Lote"
                    value={loteActual || (line.orden_produccion_id ? "Sin lote asignado" : "Pendiente de asignación")}
                  />
                  <Info label="Producto" value={productName} />
                  <Info
                    label="Venta por"
                    value={
                      line.venta_por === "kilo"
                        ? "Kilo"
                        : line.venta_por === "bobina"
                          ? "Bobina"
                          : line.venta_por === "bolsa"
                            ? "Bolsa"
                            : "No especificado"
                    }
                  />
                </div>

                {/* Segunda columna */}
                <div className="grid gap-3">
                  <Info label="Doc. autorizado" value={pedido.pedido.numero || "No disponible"} />
                  <Info
                    label="Peso por unidad"
                    value={
                      line.peso_unitario_kg !== null && line.peso_unitario_kg !== undefined
                        ? `${line.peso_unitario_kg} kg`
                        : "No registrado en la cotización"
                    }
                  />
                  <Info
                    label="Peso en kilos"
                    value={
                      line.peso_kg !== null && line.peso_kg !== undefined
                        ? `${line.peso_kg} kg`
                        : "No registrado"
                    }
                  />
                </div>

                {/* Tercera columna */}
                <div className="grid gap-3">
                  <Info
                    label="Fecha de emisión"
                    value={
                      pedido.pedido.fecha_pedido
                        ? new Date(pedido.pedido.fecha_pedido).toLocaleDateString("es-BO")
                        : "No registrada"
                    }
                  />
                  <Info
                    label="Fecha de entrega"
                    value={
                      line.fecha_entrega_comprometida
                        ? new Date(line.fecha_entrega_comprometida).toLocaleDateString("es-BO")
                        : "No registrada"
                    }
                  />
                  <Info label="Cantidad en unidades" value={`${line.cantidad} uds`} />
                </div>
              </div>
            </section>


            <div className="rounded-xl border border-border bg-muted/20 p-4 sm:p-5">
              <OrdenTrabajoStepper
                steps={stepItems}
                currentStep={currentStep}
                onStepChange={setCurrentStep}
              />
            </div>

            {activeStep?.id === "extrusion" && (
              esModoEdicion ? (
                parametrosExtrusion ? (
                  <OrdenTrabajoStepPanel stepNumber={currentStep + 1} title="Parámetros planificados · Extrusión" description="Ancho desdoblado solicitado y ancho plegado calculado/validado para la película.">
                    <ExtrusionOTFields value={parametrosExtrusion} onChange={(field, value) => handleExtrusionChange(field as keyof ParametrosExtrusionOT, value as string | number | boolean | null)} />
                    {parametrosExtrusion.ancho_desdoblado && parametrosExtrusion.fuelle_izquierdo !== null && parametrosExtrusion.fuelle_derecho !== null && <p className="text-xs text-muted-foreground">Referencia: ancho plegado = ancho desdoblado − fuelle izquierdo − fuelle derecho.</p>}
                  </OrdenTrabajoStepPanel>
                ) : <p className="rounded-lg border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900">Esta OT no tiene parámetros planificados de Extrusión.</p>
              ) : (
                <OrdenTrabajoStepPanel stepNumber={currentStep + 1} title="Extrusión" description="Revisa los parámetros de material y dimensiones requeridas para extrusión.">
                  {parametrosExtrusion ? <ExtrusionOTFields value={parametrosExtrusion} onChange={(field, value) => setParametrosExtrusion(current => current ? ({ ...current, [field]: value } as ParametrosExtrusionOT) : current)} /> : <p className="text-sm text-muted-foreground">Cargando parámetros de Extrusión…</p>}
                  {isRoll && <Section title="Bobina" description="Dimensiones y configuración de la bobina." fields={bobinaFields} values={values} onChange={handleChange} />}
                </OrdenTrabajoStepPanel>
              )
            )}

            {esModoEdicion && activeStep?.id === "flexografia" && (
              <OrdenTrabajoStepPanel stepNumber={currentStep + 1} title="Parámetros planificados · Flexografía" description="Datos de impresión, artes, rodillos y consumibles de catálogo.">
                <p className="mb-3 text-sm font-medium text-muted-foreground">{carasImpresion === "una_cara" ? "1 Cara" : carasImpresion === "dos_caras" ? "2 Caras" : "Cantidad de caras no registrada"}</p>
                {parametrosFlexografia
                  ? <FlexografiaOTFields value={parametrosFlexografiaPorCaras(parametrosFlexografia, carasImpresion)!} carasImpresion={carasParametrosFlexografia} tipoImpresionProducto={textoOT(values.tipo_impresion)} onChange={handleFlexografiaChange} />
                  : <p role="alert" className="rounded-lg border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900">El producto requiere Flexografía, pero esta OT no tiene parámetros de Flexografía inicializados.</p>}
              </OrdenTrabajoStepPanel>
            )}

            {esModoEdicion && activeStep?.id === "confeccion" && parametrosConfeccion && (
              <OrdenTrabajoStepPanel stepNumber={currentStep + 1} title="Parámetros planificados · Confección" description="Dimensiones y características de confección de la bolsa.">
                <ConfeccionOTFields value={parametrosConfeccion} onChange={(field, value) => setParametrosConfeccion(current => current ? ({ ...current, [field]: value } as ParametrosConfeccionOT) : current)} />
              </OrdenTrabajoStepPanel>
            )}

            {!esModoEdicion && activeStep?.id === "flexografia" && (
              <OrdenTrabajoStepPanel
                stepNumber={currentStep + 1}
                title="Flexografía"
                description="Parámetros de impresión. Revisa o completa los datos correspondientes a este proceso."
              >
                {parametrosFlexografia ? <><p className="text-sm font-medium text-muted-foreground">{carasImpresion === "una_cara" ? "1 Cara" : carasImpresion === "dos_caras" ? "2 Caras" : "Cantidad de caras no registrada"}</p><FlexografiaOTFields value={parametrosFlexografiaPorCaras(parametrosFlexografia, carasImpresion)!} carasImpresion={carasParametrosFlexografia} tipoImpresionProducto={textoOT(values.tipo_impresion)} onChange={handleFlexografiaChange} /></> : <p className="text-sm text-muted-foreground">Cargando parámetros de Flexografía…</p>}
              </OrdenTrabajoStepPanel>
            )}

            {!esModoEdicion && activeStep?.id === "confeccion" && isBag && (
              <OrdenTrabajoStepPanel
                stepNumber={currentStep + 1}
                title="Confección · Bolsa"
                description="Revisa las dimensiones, fuelles y acabados requeridos para la confección."
              >
                {parametrosConfeccion ? <ConfeccionOTFields value={parametrosConfeccion} onChange={(field, value) => setParametrosConfeccion(current => current ? ({ ...current, [field]: value } as ParametrosConfeccionOT) : current)} /> : <p className="text-sm text-muted-foreground">Cargando parámetros de Confección…</p>}
                {!values.fuelle && (
                  Number(values.ancho_doblado) !== Number(values.ancho_desdoblado) ||
                  Number(values.largo_doblado) !== Number(values.largo_desdoblado)
                ) && (
                    <div role="alert" className="rounded-lg border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900">
                      Las dimensiones dobladas no coinciden con las desdobladas aunque el producto indica que no tiene fuelle. Revisa estos valores antes de generar el PDF.
                    </div>
                  )}
              </OrdenTrabajoStepPanel>
            )}

            {esModoEdicion && !activeStep && (
              <p className="rounded-lg border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900">Esta OT no tiene áreas de fabricación disponibles para editar.</p>
            )}

            <section className="space-y-2 rounded-xl border border-border p-4">
              <label htmlFor="observaciones-jp" className="block text-sm font-semibold">{esModoEdicion ? "Observación del cambio (para el historial)" : "Observaciones"}</label>
              <textarea id="observaciones-jp" value={observaciones} onChange={(event) => { setObservaciones(event.target.value); setGuardadoExitoso(false); }} rows={3} maxLength={2000} placeholder="Indicaciones adicionales para fabricación…" className="w-full rounded-md border border-border bg-background p-3 text-sm outline-none focus:border-primary" />
            </section>

            {cargandoBorrador && !esModoEdicion && (
              <p role="status" className="rounded-md border border-blue-200 bg-blue-50 p-3 text-sm text-blue-800">Recuperando el avance guardado…</p>
            )}
            {error && <p role="alert" className="rounded-md border border-destructive/30 bg-destructive/5 p-3 text-sm text-destructive">{error}</p>}
            {guardadoExitoso && !esModoEdicion && (
              <p role="status" className="rounded-md border border-emerald-200 bg-emerald-50 p-3 text-sm text-emerald-800">
                Avance guardado correctamente{fechaGuardadoBorrador ? ` · ${new Date(fechaGuardadoBorrador).toLocaleString("es-BO")}` : ""}. Puedes cerrar y continuar después.
              </p>
            )}
            {guardadoExitoso && esModoEdicion && (
              <p role="status" className="rounded-md border border-emerald-300 bg-emerald-50 p-3 text-sm text-emerald-800">
                Los parámetros de Extrusión se guardaron correctamente.
              </p>
            )}
            <p className="text-xs text-muted-foreground">
              {esModoEdicion
                ? "Los parámetros planificados de la OT son independientes de la especificación técnica original del cliente."
                : "Los cambios realizados aquí se utilizan para generar el PDF de revisión. No modifican la especificación original del cliente."}
            </p>
          </div>

          <footer className="flex flex-wrap items-center justify-between gap-3 border-t border-border p-4">
            <Button variant="outline" onClick={onClose} disabled={generandoOT || guardandoBorrador || actualizarParametros.isPending}>
              Cancelar
            </Button>

            <div className="flex flex-wrap items-center justify-end gap-2">
              {!esModoEdicion ? (
                <>
                  <Button variant="outline" onClick={() => void handleGuardarAvance()} disabled={cargandoBorrador || guardandoBorrador || generandoOT || previewLoading}>
                    {guardandoBorrador ? "Guardando avance…" : "Guardar avance"}
                  </Button>
                  {currentStep < stepItems.length - 1 ? (
                    <OrdenTrabajoStepFooter
                      currentStep={currentStep}
                      totalSteps={stepItems.length}
                      onPrevious={() => setCurrentStep((step) => Math.max(0, step - 1))}
                      onNext={() => setCurrentStep((step) => Math.min(stepItems.length - 1, step + 1))}
                      disabled={cargandoBorrador || guardandoBorrador || generandoOT || previewLoading}
                    />
                  ) : (
                    <>
                      {currentStep > 0 && (
                        <Button variant="outline" onClick={() => setCurrentStep((step) => Math.max(0, step - 1))}>
                          <ArrowLeft className="h-4 w-4" /> Anterior
                        </Button>
                      )}
                      <Button variant="outline" onClick={() => void handlePreview()} disabled={previewLoading || generandoOT || guardandoBorrador || cargandoBorrador}>
                        <Eye className="h-4 w-4" />
                        {previewLoading ? "Generando PDF…" : "Previsualizar PDF"}
                      </Button>
                      <Button onClick={() => setConfirmarGeneracionOT(true)} disabled={generandoOT || previewLoading || guardandoBorrador || cargandoBorrador}>
                        {generandoOT ? "Generando OT…" : "Generar OT"}
                      </Button>
                    </>
                  )}
                </>
              ) : currentStep < stepItems.length - 1 ? (
                <OrdenTrabajoStepFooter
                  currentStep={currentStep}
                  totalSteps={stepItems.length}
                  onPrevious={() => setCurrentStep((step) => Math.max(0, step - 1))}
                  onNext={() => setCurrentStep((step) => Math.min(stepItems.length - 1, step + 1))}
                  lastStepLabel="Guardar cambios"
                  disabled={actualizarParametros.isPending}
                />
              ) : (
                <Button onClick={() => void handleSaveArea(activeStep?.id as "extrusion" | "flexografia" | "confeccion")} disabled={actualizarParametros.isPending || !activeStep}>
                  {actualizarParametros.isPending ? "Guardando…" : "Guardar cambios"}
                </Button>
              )}
            </div>
          </footer>
        </section>
      </div>

      {previewPdf && (
        <PdfPreviewModal
          pdf={previewPdf}
          nombreArchivo={filename}
          descripcion={`Revisión de fabricación · ${pedido.pedido.numero} · ${productName}`}
          onClose={() => setPreviewPdf(null)}
        />
      )}
      <ConfirmDialog
        open={confirmarGeneracionOT}
        title="Confirmar generación de OT"
        description="¿Está seguro de generar la Orden de Trabajo?"
        confirmText="Sí, generar OT"
        cancelText="Cancelar"
        loading={generandoOT}
        loadingText="Generando OT…"
        onConfirm={() => void handleCrearOT()}
        onCancel={() => {
          if (!generacionOTEnCurso.current) setConfirmarGeneracionOT(false);
        }}
      />
    </>
  );
}

function Info({ label, value }: { label: string; value: string }) {
  return <div className="min-w-0"><p className="text-xs text-muted-foreground">{label}</p><p className="mt-1 truncate text-sm font-semibold" title={value}>{value}</p></div>;
}
