import { useEffect, useMemo, useState } from "react";
import { AlertCircle, Check, ChevronLeft, ChevronRight, LoaderCircle, Plus, Search, X } from "lucide-react";
import { useProducto, useProductos, useProductosCategorias, useCreateProductoComercial, useUpdateProductoComercial } from "@/features/productos/productos.hooks";
import type { ProductoComercialCreado, Producto, ProductoComercialDetalle } from "@/features/productos/productos.types";
import { viabilidadApi } from "@/features/viabilidad/viabilidad.api";
import type { EvaluarViabilidadPayload, EvaluarViabilidadResponse } from "@/features/viabilidad/viabilidad.types";
import ViabilidadPreviaPanel from "@/features/viabilidad/requerimientos/ViabilidadPreviaPanel";
import type { ProductoComercialCreate } from "./productos.types";
import { api } from "@/api/api.config";
import { useMaterialesCotizador } from "@/features/cotizador/cotizador.hooks";
import type { MaterialCotizador } from "@/features/cotizador/cotizador.types";
import ColorProductoField from "./ColorProductoField";
import MaterialCotizadorModal from "@/features/cotizador/components/MaterialCotizadorModal";
import "./productos-oscuro.css";
const steps = [
  "Aplicación",
  "Características físicas",
  "Impresión, arte y diseño",
  "Cantidad y peso",
  "Observaciones"
];
const inputClass = "w-full rounded-lg border border-slate-200 bg-white px-3 py-2.5 text-sm text-slate-700 outline-none focus:border-blue-500 focus:ring-2 focus:ring-blue-100";
const labelClass = "mb-1.5 block text-xs font-semibold text-slate-600";

type PesosProductoResponse = {
  exito: boolean;
  peso_unitario_kg: string | number | null;
  peso_total_kg: string | number | null;
  mensaje?: string;
};
// Estado local del formulario. Se transforma al guardar en ProductoComercialCreate;
// no representa una entidad paralela ni se persiste en localStorage.
type Wizard = {
  productType: "bolsa" | "bobina";
  categoria: string;
  application: string; use: string; content: string; food: boolean;
  material: string; layers: string; micraje: string; color: string;
  materialCotizadorId: string;
  width: string; widthFlat: string; length: string; foldLength: string;
  fuelle: boolean;
  sideMeasures: Record<string, string>;
  sideSymmetry: "ninguno" | "simetrico" | "asimetrico";
  commonSideMeasure: string;
  lengthSideSymmetry: "ninguno" | "simetrico" | "asimetrico";
  commonLengthSideMeasure: string;
  filmCutSides: string[];
  troquel: string; sello: string; pestana: string; meters: string; diameter: string;
  coreDiameter: string; coreType: string; weight: string;
  impression: boolean;
  printType: string;
  printTreatment: string;
  printFace: string;
  printRollerFaceA: string;
  printRollerFaceB: string;
  printTypeFaceA: string;
  printTypeFaceB: string;
  printArtNameFaceA: string;
  printArtNameFaceB: string;
  designReference: string;
  referenceFile: File | null;
  printColors: string;
  colorsFaceA: string;
  colorsFaceB: string;
  designId: string;
  unit: "unidad" | "kg" | "rollos"; unitsPerPack: string; fajosPerBundle: string;
  packagesPerJaba: string; jabasPerBundle: string; finishes: string[]; otherFinish: string; notes: string;
  quantity: string;
  filmConfig: "tubular" | "corte_lateral" | "corte_separacion";
  bobinaFinishes: string[];
  // Fuelle de bobina
  bobinaSides: string[];
  bobinaSideMeasures: Record<string, string>;
  bobinaSideSymmetry: "simetrico" | "asimetrico";
  bobinaCommonSideMeasure: string;
  bobinaLengthFlat: string;
  bobinaLengthSides: string[];
  bobinaLengthSideMeasures: Record<string, string>;
  bobinaLengthSideSymmetry: "simetrico" | "asimetrico";
  bobinaCommonLengthSideMeasure: string;

};


const initialForm: Wizard = {
  productType: "bolsa", categoria: "", application: "Comercio y supermercados",
  use: "", content: "", food: false, material: "PEBD", layers: "monocapa", micraje: "", color: "",
  materialCotizadorId: "",
  width: "", widthFlat: "", length: "", foldLength: "",
  fuelle: false,
  sideMeasures: { Arriba: "", Abajo: "", Izquierda: "", Derecha: "" },
  sideSymmetry: "ninguno",
  commonSideMeasure: "",
  lengthSideSymmetry: "ninguno",
  commonLengthSideMeasure: "",
  filmCutSides: [],
  troquel: "plana", sello: "fondo",
  pestana: "sin_pestana", meters: "", diameter: "", coreDiameter: "", coreType: "", weight: "",
  impression: false,
  printType: "corrida",
  printTreatment: "solido",
  printFace: "una_cara",
  printRollerFaceA: "",
  printRollerFaceB: "",
  printTypeFaceA: "corrida",
  printTypeFaceB: "corrida",
  printArtNameFaceA: "",
  printArtNameFaceB: "",
  designReference: "",
  referenceFile: null,
  colorsFaceA: "",
  colorsFaceB: "",
  printColors: "",
  designId: "", unit: "unidad", unitsPerPack: "0", fajosPerBundle: "0", packagesPerJaba: "0", jabasPerBundle: "0",
  finishes: [], otherFinish: "", notes: "",
  quantity: "",
  filmConfig: "tubular",
  bobinaFinishes: [],
  bobinaSides: [],
  bobinaSideMeasures: {
    Izquierda: "",
    Derecha: "",
  },
  bobinaSideSymmetry: "simetrico",
  bobinaCommonSideMeasure: "",
  bobinaLengthFlat: "",
  bobinaLengthSides: [],
  bobinaLengthSideMeasures: { Superior: "", Inferior: "" },
  bobinaLengthSideSymmetry: "simetrico",
  bobinaCommonLengthSideMeasure: "",
};

// Opciones de presentación del formulario. Los valores enviados al backend
// permanecen separados de las etiquetas legibles que ve el usuario.
const layers = [["monocapa", "Monocapa"], ["bicapa", "Bicapa"], ["tricapa", "Tricapa"]];
const applications = ["Empaque primario alimenticio", "Empaque secundario alimenticio", "Empaque industrial", "Agricultura y horticultura", "Comercio y supermercados", "Textil y confecciones", "Presentación de marca", "Agrupación y transporte", "Higiene y limpieza", "Otros usos"];
const troqueles = [
  { value: "plana", label: "Plana" },
  { value: "camiseta", label: "Camiseta" },
  { value: "boutique", label: "Boutique" },
  { value: "asa", label: "Con asa" },
  { value: "boutique_reforzada", label: "Boutique reforzada" },
  { value: "solapa", label: "Solapa" },
  { value: "adhesiva", label: "Cinta adhesiva" },
  { value: "cierre_facil", label: "Cinta cierre fácil" },
  { value: "sello_doble_fondo", label: "Sello doble fondo" },
  { value: "sobre", label: "Sobre" },
  { value: "manga", label: "Manga" },
];
const opcionesModalidadFuelle = [
  { value: "ninguno", label: "Sin fuelle", description: "No aplica" },
  { value: "simetrico", label: "Simétrico", description: "Misma medida" },
  { value: "asimetrico", label: "Asimétrico", description: "Medidas distintas" },
] as const;

function tieneMedidaFuelle(valor: string | number | null | undefined): boolean {
  return valor !== null && valor !== undefined && String(valor).trim() !== "";
}

function medidaFuelleLateral(
  form: Wizard,
  lado: "Izquierda" | "Derecha",
): string | null {
  if (form.sideSymmetry === "ninguno") return null;
  const medida = form.sideSymmetry === "simetrico"
    ? form.commonSideMeasure
    : form.sideMeasures[lado];
  return medida?.trim() ? medida.trim() : null;
}

function medidaFuelleSuperiorInferior(
  form: Wizard,
  lado: "Arriba" | "Abajo",
): string | null {
  if (form.lengthSideSymmetry === "ninguno") return null;
  const medida = form.lengthSideSymmetry === "simetrico"
    ? form.commonLengthSideMeasure
    : form.sideMeasures[lado];
  return medida?.trim() ? medida.trim() : null;
}

function configuracionFuellePar(
  izquierdo: string | number | null | undefined,
  derecho: string | number | null | undefined,
) {
  const tieneIzquierdo = tieneMedidaFuelle(izquierdo);
  const tieneDerecho = tieneMedidaFuelle(derecho);
  const textoIzquierdo = dimensionComoTexto(izquierdo);
  const textoDerecho = dimensionComoTexto(derecho);
  const iguales = tieneIzquierdo && tieneDerecho
    && Number(textoIzquierdo) === Number(textoDerecho);

  return {
    modo: !tieneIzquierdo && !tieneDerecho
      ? "ninguno" as const
      : iguales ? "simetrico" as const : "asimetrico" as const,
    medidaComun: iguales ? textoIzquierdo : "",
    izquierdo: textoIzquierdo,
    derecho: textoDerecho,
  };
}

type TroquelSVGProps = {
  type: string;
};

function TroquelSVG({ type }: TroquelSVGProps) {
  const bolsa = (
    <rect
      x="25"
      y="18"
      width="70"
      height="100"
      rx="2"
      fill="#e8f1fa"
      stroke="#52677d"
      strokeWidth="2"
    />
  );

  let dibujo;

  switch (type) {
    case "camiseta":
      dibujo = (
        <path
          d="M20 118 V18 H43 V51 H55 V45 Q60 39 65 45 V51 H77 V18 H100 V118 Z"
          fill="#e8f1fa"
          stroke="#52677d"
          strokeWidth="2"
        />
      );
      break;

    case "boutique":
      dibujo = (
        <>
          {bolsa}
          <rect
            x="42"
            y="30"
            width="36"
            height="11"
            rx="5"
            fill="white"
            stroke="#52677d"
            strokeWidth="2"
          />
        </>
      );
      break;

    case "asa":
      dibujo = (
        <>
          <path
            d="M25 41 H95 V118 H25 Z"
            fill="#e8f1fa"
            stroke="#52677d"
            strokeWidth="2"
          />
          <path
            d="M46 42 V25 Q46 5 60 5 Q75 5 75 25 V42"
            fill="none"
            stroke="#657585"
            strokeWidth="7"
          />
        </>
      );
      break;

    case "boutique_reforzada":
      dibujo = (
        <>
          {bolsa}
          <rect
            x="33"
            y="21"
            width="54"
            height="34"
            rx="2"
            fill="#c3d5e6"
            stroke="#7d9ab6"
            strokeWidth="1"
          />
          <rect
            x="42"
            y="29"
            width="36"
            height="12"
            rx="6"
            fill="white"
            stroke="#52677d"
            strokeWidth="2"
          />
        </>
      );
      break;

    case "solapa":
      dibujo = (
        <>
          {bolsa}
          <rect
            x="25"
            y="6"
            width="70"
            height="25"
            fill="#c5d6e6"
            stroke="#52677d"
            strokeWidth="2"
          />
          <path
            d="M25 18 H95"
            stroke="#7c94b0"
            strokeDasharray="4 3"
          />
        </>
      );
      break;

    case "adhesiva":
      dibujo = (
        <>
          {bolsa}
          <rect
            x="25"
            y="28"
            width="70"
            height="20"
            fill="#c7d7e7"
          />
          <path
            d="M25 28 H95"
            stroke="#4f6276"
            strokeWidth="4"
          />
        </>
      );
      break;

    case "cierre_facil":
      dibujo = (
        <>
          {bolsa}
          <path
            d="M25 31 H95 M25 37 H95"
            stroke="#677f97"
            strokeWidth="3"
          />
          <circle cx="34" cy="34" r="4" fill="#46596e" />
        </>
      );
      break;

    case "doble_sello_fondo":
      dibujo = (
        <>
          {bolsa}
          <path
            d="M25 24 H95 V31 H25 Z M25 105 H95 V112 H25 Z"
            fill="#91b9d5"
            stroke="#52677d"
            strokeWidth="1"
          />
          <path
            d="M25 31 H95 M25 105 H95"
            stroke="#315f8b"
            strokeWidth="1.5"
          />
          <text
            x="60"
            y="129"
            textAnchor="middle"
            fontSize="6"
            fill="#52677d"
          >
            2 sellos
          </text>
        </>
      );
      break;

    case "normal":
    default:
      dibujo = bolsa;
      break;
  }

  return (
    <svg
      viewBox="0 0 120 135"
      role="img"
      aria-label={`Troquel ${type}`}
      className="h-24 w-full max-w-[90px]"
    >
      {dibujo}
    </svg>
  );
}

type FuelleSVGProps = {
  sideSymmetry: Wizard["sideSymmetry"];
  lengthSideSymmetry: Wizard["lengthSideSymmetry"];
  leftMeasure: string | null;
  rightMeasure: string | null;
  topMeasure: string | null;
  bottomMeasure: string | null;
};

function FuelleSVG({ sideSymmetry, lengthSideSymmetry, leftMeasure, rightMeasure, topMeasure, bottomMeasure }: FuelleSVGProps) {
  const lateralesActivos = sideSymmetry !== "ninguno";
  const superiorInferiorActivos = lengthSideSymmetry !== "ninguno";
  return (
    <svg
      viewBox="0 0 260 220"
      className="h-[220px] w-full max-w-[260px]"
      role="img"
      aria-label={`Fuelles laterales ${sideSymmetry}; superior e inferior ${lengthSideSymmetry}; izquierdo ${leftMeasure ?? "sin medida"} cm; derecho ${rightMeasure ?? "sin medida"} cm; superior ${topMeasure ?? "sin medida"} cm; inferior ${bottomMeasure ?? "sin medida"} cm`}
    >
      <rect
        x="70"
        y="38"
        width="120"
        height="144"
        rx="4"
        fill="#e8f1f9"
        stroke="#567083"
        strokeWidth="2"
      />

      {superiorInferiorActivos && (
        <path
          d="M73 43 L130 64 L187 43 M73 51 L130 72 L187 51"
          fill="none"
          stroke="#1c77b7"
          strokeWidth="3"
        />
      )}

      {superiorInferiorActivos && (
        <path
          d="M73 177 L130 156 L187 177 M73 169 L130 148 L187 169"
          fill="none"
          stroke="#1c77b7"
          strokeWidth="3"
        />
      )}

      {lateralesActivos && (
        <path
          d="M74 41 L96 110 L74 179 M82 41 L104 110 L82 179"
          fill="none"
          stroke="#1c77b7"
          strokeWidth="3"
        />
      )}

      {lateralesActivos && (
        <path
          d="M186 41 L164 110 L186 179 M178 41 L156 110 L178 179"
          fill="none"
          stroke="#1c77b7"
          strokeWidth="3"
        />
      )}

      <text
        x="130"
        y="22"
        fontSize="9"
        textAnchor="middle"
        fill="#1c77b7"
      >
        {`Superior: ${topMeasure ?? "—"}${topMeasure !== null ? " cm" : ""}`}
      </text>
      <text
        x="130"
        y="202"
        fontSize="9"
        textAnchor="middle"
        fill="#1c77b7"
      >
        {`Inferior: ${bottomMeasure ?? "—"}${bottomMeasure !== null ? " cm" : ""}`}
      </text>
      <text
        x="30"
        y="113"
        fontSize="9"
        textAnchor="middle"
        fill="#1c77b7"
      >
        {`Izq: ${leftMeasure ?? "—"}${leftMeasure !== null ? " cm" : ""}`}
      </text>
      <text
        x="230"
        y="113"
        fontSize="9"
        textAnchor="middle"
        fill="#1c77b7"
      >
        {`Der: ${rightMeasure ?? "—"}${rightMeasure !== null ? " cm" : ""}`}
      </text>

    </svg>
  );
}
type FilmConfigSVGProps = {
  type: "tubular" | "corte_lateral" | "corte_separacion";
};

function FilmConfigSVG({ type }: FilmConfigSVGProps) {
  return (
    <svg
      viewBox="0 0 110 64"
      className="h-16 w-28"
      role="img"
      aria-label={`Configuración ${type}`}
    >
      <ellipse
        cx="26" cy="31" rx="17" ry="23"
        fill="#d9e8f8" stroke="#567083" strokeWidth="2"
      />
      <path
        d="M26 8 H75 M26 54 H75"
        stroke="#567083"
        strokeWidth="2"
      />
      <ellipse
        cx="75" cy="31" rx="17" ry="23"
        fill="#d9e8f8" stroke="#567083" strokeWidth="2"
      />
      <ellipse
        cx="75" cy="31" rx="5" ry="8"
        fill="white" stroke="#567083"
      />

      {type === "corte_lateral" && (
        <path
          d="M93 10 V52"
          stroke="#e49c31"
          strokeWidth="3"
          strokeDasharray="4 3"
        />
      )}

      {type === "corte_separacion" && (
        <path
          d="M80 31 L104 12 M80 31 L104 52"
          stroke="#e49c31"
          strokeWidth="2"
        />
      )}
    </svg>
  );
}
const finishOptions = ["aromatizada", "perforada", "antideslizante", "oxobiodegradable", "otro"];
const finishLabels: Record<string, string> = { aromatizada: "Aromatizada", perforada: "Perforada", antideslizante: "Antideslizante", oxobiodegradable: "Oxobiodegradable", otro: "Otro" };

function tipoProductoDesdeCategoria(nombre?: string): Wizard["productType"] | null {
  const normalizado = (nombre ?? "").trim().toLocaleLowerCase();
  if (normalizado.includes("bobina")) return "bobina";
  if (normalizado.includes("bolsa")) return "bolsa";
  return null;
}

function dimensionComoTexto(valor: string | number | null | undefined): string {
  if (valor === null || valor === undefined || valor === "") return "";
  const numero = Number(valor);
  return Number.isFinite(numero) ? String(numero) : String(valor).trim();
}

type DatosCantidadProducto = {
  cantidad: string;
  unidad_comercial: "unidad" | "kg" | "bobina";
};

type ProductoComercialWizardMode =
  | "catalogo"
  | "solicitud_comercial";

type ProductoComercialWizardModalProps = {
  open: boolean;
  onClose: () => void;

  // Creación oficial desde el módulo Productos.
  onSuccess?: (
    producto: ProductoComercialCreado,
    datosCantidad: DatosCantidadProducto
  ) => void;

  // Devolución de datos preliminares al módulo Comercial.
  onSolicitudCreada?: (
    datos: ProductoComercialCreate,
    datosCantidad: DatosCantidadProducto,
    resultadoViabilidad: EvaluarViabilidadResponse | null
  ) => void;

  modo?: ProductoComercialWizardMode;
  producto?: Producto | null;
  /** Producto del que parte uno nuevo: copia sus datos para cambiar la medida u otra característica. */
  plantilla?: Producto | null;
};

/** Lo que hace de una copia otro producto. Si nada de esto cambia, solo se duplicaría. */
const CAMPOS_FISICOS = [
  "categoria", "material", "layers", "color", "micraje", "width", "widthFlat", "foldLength", "meters", "fuelle",
  "sideMeasures", "commonSideMeasure", "commonLengthSideMeasure", "bobinaSideMeasures", "bobinaCommonSideMeasure",
  "troquel", "sello", "pestana", "filmConfig", "diameter", "coreDiameter", "coreType", "finishes", "otherFinish", "impression",
] as const satisfies ReadonlyArray<keyof Wizard>;

export default function ProductoComercialWizardModal({
  open,
  onClose,
  onSuccess,
  onSolicitudCreada,
  modo = "catalogo",
  producto,
  plantilla,
}: ProductoComercialWizardModalProps) {
  // Estado de navegación y datos temporales de esta creación.
  const [step, setStep] = useState(0);
  const [form, setForm] = useState<Wizard>(initialForm);
  const [quantityUnit, setQuantityUnit] = useState<
    "unidad" | "kg" | "rollos"
  >("unidad");
  const [referenceId, setReferenceId] = useState("");
  const [error, setError] = useState("");
  const [feasibility, setFeasibility] = useState<EvaluarViabilidadResponse | null>(null);
  const [evaluatedKey, setEvaluatedKey] = useState("");
  const [feasibilityError, setFeasibilityError] = useState<string | null>(null);
  const [checking, setChecking] = useState(false);
  const [weights, setWeights] = useState<PesosProductoResponse | null>(null);
  const [calculatingWeight, setCalculatingWeight] = useState(false);
  const [weightError, setWeightError] = useState("");
  const [materialSearch, setMaterialSearch] = useState("");
  const [materialSelectorOpen, setMaterialSelectorOpen] = useState(false);
  const [materialModalOpen, setMaterialModalOpen] = useState(false);

  const create = useCreateProductoComercial();
  const update = useUpdateProductoComercial();
  // Producto del que se cargan los datos: el que se edita o el que se copia.
  const base = producto ?? plantilla;
  const [copiado, setCopiado] = useState<Wizard | null>(null);
  const { data: productoDetalle, isLoading: cargandoDetalle } = useProducto(base?.id ?? 0, open && Boolean(base));
  const { data: categories = [] } = useProductosCategorias();
  const { data: products = [] } = useProductos();
  // El catálogo de materiales solo se consulta en el flujo de solicitud comercial.
  const {
    data: materialesCotizador = [],
    isLoading: cargandoMaterialesCotizador,
    isError: errorMaterialesCotizador,
  } = useMaterialesCotizador(open && modo === "solicitud_comercial");
  const materialesLista = useMemo(() => {
    // El endpoint puede responder como lista directa o como paginación DRF.
    if (Array.isArray(materialesCotizador)) return materialesCotizador;
    const paginados = (materialesCotizador as unknown as { results?: MaterialCotizador[] })?.results;
    return Array.isArray(paginados) ? paginados : [];
  }, [materialesCotizador]);

  const materialesDisponibles = useMemo(
    () => materialesLista.filter(
      (item) => item.activo && Boolean(item.tipo_material),
    ),
    [materialesLista],
  );
  const materialCotizadorSeleccionado = useMemo(
    () => materialesDisponibles.find(
      (item) => item.id === Number(form.materialCotizadorId),
    ) ?? null,
    [materialesDisponibles, form.materialCotizadorId],
  );
  const materialesFiltrados = useMemo(() => {
    const termino = materialSearch.trim().toLocaleLowerCase();
    if (!termino) return materialesDisponibles;
    return materialesDisponibles.filter((item) =>
      `${item.nombre} ${item.tipo_material} ${item.categoria}`
        .toLocaleLowerCase()
        .includes(termino),
    );
  }, [materialesDisponibles, materialSearch]);
  const categoryId = Number(form.categoria) || undefined;
  const commercialProducts = useMemo(() => products.filter(p => p.estado_homologacion === "homologado"), [products]);


  const bolsaDimensiones = useMemo(() => {
    const leerFuelle = (lado: string) => {
      if (lado === "Izquierda" || lado === "Derecha") {
        const valorLateral = medidaFuelleLateral(form, lado);
        if (valorLateral === null) return form.sideSymmetry === "ninguno" ? 0 : null;
        const medidaLateral = Number(valorLateral);
        return Number.isFinite(medidaLateral) && medidaLateral >= 0 ? medidaLateral : null;
      }
      const valorSuperiorInferior = lado === "Arriba" || lado === "Abajo"
        ? medidaFuelleSuperiorInferior(form, lado)
        : null;
      if (valorSuperiorInferior === null) {
        return form.lengthSideSymmetry === "ninguno" ? 0 : null;
      }

      const medida = Number(valorSuperiorInferior);
      return Number.isFinite(medida) && medida >= 0 ? medida : null;
    };

    // Determinar si existen fuelles que afectan cada dimensión.
    const hayFuelleAncho = form.sideSymmetry !== "ninguno";

    const hayFuelleLargo = form.lengthSideSymmetry !== "ninguno";

    // ANCHO: desdoblado - fuelles izquierdo y derecho.
    const ancho = Number(form.widthFlat);
    let anchoDoblado: number | null = null;
    let error = "";

    if (!form.widthFlat.trim() || !Number.isFinite(ancho) || ancho <= 0) {
      error = "Ingresa un ancho desdoblado mayor que cero.";
    } else {
      const izquierdo = leerFuelle("Izquierda");
      const derecho = leerFuelle("Derecha");

      if (izquierdo === null || derecho === null) {
        error = "Completa las medidas de los fuelles laterales seleccionados.";
      } else if (hayFuelleAncho && izquierdo + derecho >= ancho) {
        error = "La suma de los fuelles debe ser menor que el ancho desdoblado.";
      } else {
        anchoDoblado = ancho - izquierdo - derecho;
      }
    }

    // LARGO: desdoblado - fuelles inferior y superior.
    const largo = Number(form.foldLength);
    let largoDoblado: number | null = null;
    let largoError = "";

    if (!form.foldLength.trim() || !Number.isFinite(largo) || largo <= 0) {
      largoError = "Ingresa un largo desdoblado mayor que cero.";
    } else {
      const inferior = leerFuelle("Abajo");
      const superior = leerFuelle("Arriba");

      if (inferior === null || superior === null) {
        largoError = "Completa las medidas de los fuelles superior e inferior seleccionados.";
      } else if (hayFuelleLargo && inferior + superior >= largo) {
        largoError = "La suma de los fuelles debe ser menor que el largo desdoblado.";
      } else {
        largoDoblado = largo - inferior - superior;
      }
    }

    return {
      anchoDoblado,
      largoDoblado,
      hayFuelleAncho,
      hayFuelleLargo,
      error,
      largoError,
    };
  }, [
    form.widthFlat,
    form.foldLength,
    form.sideMeasures,
    form.sideSymmetry,
    form.commonSideMeasure,
    form.lengthSideSymmetry,
    form.commonLengthSideMeasure,
  ]);



  const bobinaDimensiones = useMemo(() => {
    const ancho = Number(form.width);

    const leerFuelle = (
      lado: "Izquierda" | "Derecha",
      lados: string[],
      simetria: "simetrico" | "asimetrico",
      medidaComun: string,
      medidas: Record<string, string>,
    ) => {
      if (!lados.includes(lado)) return 0;

      const valor = simetria === "simetrico"
        ? medidaComun
        : medidas[lado] ?? "";

      if (!valor.trim()) return null;

      const medida = Number(valor);
      return Number.isFinite(medida) && medida >= 0 ? medida : null;
    };

    const izquierdo = leerFuelle(
      "Izquierda",
      form.bobinaSides,
      form.bobinaSideSymmetry,
      form.bobinaCommonSideMeasure,
      form.bobinaSideMeasures,
    );

    const derecho = leerFuelle(
      "Derecha",
      form.bobinaSides,
      form.bobinaSideSymmetry,
      form.bobinaCommonSideMeasure,
      form.bobinaSideMeasures,
    );

    const error = !form.width.trim() || !Number.isFinite(ancho) || ancho <= 0
      ? "Ingresa un ancho de bobina mayor que cero."
      : izquierdo === null || derecho === null
        ? "Completa las medidas de los fuelles laterales seleccionados."
        : izquierdo + derecho > ancho
          ? "La suma de los fuelles laterales no puede superar el ancho de bobina."
          : "";

    const anchoDoblado = error
      ? null
      : Number((ancho - (izquierdo ?? 0) - (derecho ?? 0)).toFixed(2));

    return {
      anchoDoblado,
      izquierdo,
      derecho,
      error,
    };
  }, [
    form.width,
    form.bobinaSides,
    form.bobinaSideSymmetry,
    form.bobinaCommonSideMeasure,
    form.bobinaSideMeasures,
  ]);


  useEffect(() => {
    if (!open) return;
    if (!base) return;
    if (!productoDetalle) return;
    const detalle = productoDetalle as ProductoComercialDetalle;
    const version = [...(detalle.versiones ?? [])].sort((a, b) => b.numero_version - a.numero_version)[0];
    const bolsa = version?.especificacion_bolsa;
    const bobina = version?.especificacion_bobina;
    const descripcion = detalle.descripcion ?? "";
    const extraer = (etiqueta: string) => descripcion.match(new RegExp(`(?:^|\\n)${etiqueta}:\\s*(.*)`, "i"))?.[1] ?? "";
    const acabado = bolsa?.acabado_especial?.split(",").map(v => v.trim()).filter(Boolean) ?? [];
    const bobinaIzquierdo = dimensionComoTexto(bobina?.fuelle_izquierdo);
    const bobinaDerecho = dimensionComoTexto(bobina?.fuelle_derecho);
    const bobinaSuperior = dimensionComoTexto(bobina?.fuelle_superior);
    const bobinaInferior = dimensionComoTexto(bobina?.fuelle_inferior);
    const bobinaSides = [
      ...(Number(bobinaIzquierdo) > 0 ? ["Izquierda"] : []),
      ...(Number(bobinaDerecho) > 0 ? ["Derecha"] : []),
    ];
    const medidasBobinaSeleccionadas = [
      ...(bobinaSides.includes("Izquierda") ? [bobinaIzquierdo] : []),
      ...(bobinaSides.includes("Derecha") ? [bobinaDerecho] : []),
    ];
    const simetricos = medidasBobinaSeleccionadas.length > 0
      && medidasBobinaSeleccionadas.every(medida => medida === medidasBobinaSeleccionadas[0]);
    const bobinaLengthSides = [
      ...(Number(bobinaSuperior) > 0 ? ["Superior"] : []),
      ...(Number(bobinaInferior) > 0 ? ["Inferior"] : []),
    ];
    const medidasBobinaLongitudSeleccionadas = [
      ...(bobinaLengthSides.includes("Superior") ? [bobinaSuperior] : []),
      ...(bobinaLengthSides.includes("Inferior") ? [bobinaInferior] : []),
    ];
    const largosSimetricos = medidasBobinaLongitudSeleccionadas.length > 0
      && medidasBobinaLongitudSeleccionadas.every(medida => medida === medidasBobinaLongitudSeleccionadas[0]);
    const fuellesLaterales = configuracionFuellePar(
      bolsa?.fuelle_izquierdo,
      bolsa?.fuelle_derecho,
    );
    const fuellesSuperiorInferior = configuracionFuellePar(
      bolsa?.fuelle_superior,
      bolsa?.fuelle_inferior,
    );
    const categoriaTipo = tipoProductoDesdeCategoria(
      categories.find(c => c.id === detalle.categoria)?.nombre,
    );
    const formPrecargado: Wizard = {
      ...initialForm,
      productType: categoriaTipo ?? (bobina ? "bobina" : "bolsa"),
      categoria: String(detalle.categoria),
      application: extraer("Aplicación prevista") || initialForm.application,
      use: extraer("Uso específico"),
      content: extraer("Contenido"),
      material: version?.material ?? initialForm.material,
      layers: version?.capas ?? initialForm.layers,
      food: version?.apto_alimento ?? false,
      micraje: String(version?.micraje ?? ""),
      color: version?.color_bolsa ?? "",
      width: String(bolsa?.ancho_doblado ?? bobina?.ancho ?? ""),
      widthFlat: String(bolsa?.ancho_desdoblado ?? ""),
      length: String(bolsa?.largo_doblado ?? ""),
      foldLength: String(bolsa?.largo_desdoblado ?? ""),
      sideMeasures: { Izquierda: String(bolsa?.fuelle_izquierdo ?? ""), Derecha: String(bolsa?.fuelle_derecho ?? ""), Abajo: String(bolsa?.fuelle_inferior ?? ""), Arriba: String(bolsa?.fuelle_superior ?? "") },
      sideSymmetry: fuellesLaterales.modo,
      commonSideMeasure: fuellesLaterales.medidaComun,
      lengthSideSymmetry: fuellesSuperiorInferior.modo,
      commonLengthSideMeasure: fuellesSuperiorInferior.medidaComun,
      fuelle: Boolean(bolsa?.fuelle || fuellesLaterales.modo !== "ninguno" || fuellesSuperiorInferior.modo !== "ninguno"),
      troquel: bolsa?.tipo_troquel ?? initialForm.troquel,
      sello: bolsa?.tipo_sello ?? initialForm.sello,
      pestana: bolsa?.pestana ?? initialForm.pestana,
      filmConfig: bobina?.configuracion_pelicula ?? initialForm.filmConfig,
      bobinaSides,
      bobinaSideMeasures: { Izquierda: bobinaIzquierdo, Derecha: bobinaDerecho },
      bobinaSideSymmetry: simetricos ? "simetrico" : "asimetrico",
      bobinaCommonSideMeasure: simetricos ? medidasBobinaSeleccionadas[0] ?? "" : "",
      meters: String(bobina?.longitud ?? version?.metros ?? ""),
      bobinaLengthFlat: String(bobina?.largo_desdoblado ?? ""),
      bobinaLengthSides,
      bobinaLengthSideMeasures: { Superior: bobinaSuperior, Inferior: bobinaInferior },
      bobinaLengthSideSymmetry: largosSimetricos ? "simetrico" : "asimetrico",
      bobinaCommonLengthSideMeasure: largosSimetricos ? medidasBobinaLongitudSeleccionadas[0] ?? "" : "",
      diameter: String(bobina?.diametro ?? ""),
      coreDiameter: String(bobina?.diametro_nucleo ?? ""),
      coreType: bobina?.tipo_nucleo ?? "",
      weight: String(bobina?.peso ?? ""),
      impression: version?.impresion ?? false,
      printType: version?.tipo_impresion ?? initialForm.printType,
      printTreatment: version?.tratamiento_impresion ?? initialForm.printTreatment,
      printFace: version?.cara_impresion ?? initialForm.printFace,
      colorsFaceA: String(version?.colores_cara_a ?? ""),
      colorsFaceB: String(version?.colores_cara_b ?? ""),
      printRollerFaceA: version?.numero_rodillo_cara_a ?? "",
      printRollerFaceB: version?.numero_rodillo_cara_b ?? "",
      printTypeFaceA: version?.tipo_impresion_cara_a ?? "",
      printTypeFaceB: version?.tipo_impresion_cara_b ?? "",
      printArtNameFaceA: version?.denominacion_arte_cara_a ?? "",
      printArtNameFaceB: version?.denominacion_arte_cara_b ?? "",
      printColors: version?.color_impresion?.join(", ") ?? "",
      designId: String(version?.diseno ?? ""),
      unit: detalle.unidad_medida,
      unitsPerPack: String(detalle.presentacion?.unidades_por_fajo ?? 0),
      fajosPerBundle: String(detalle.presentacion?.fajos_por_bulto ?? 0),
      packagesPerJaba: String(detalle.presentacion?.paquetes_por_jaba ?? 0),
      jabasPerBundle: String(detalle.presentacion?.jabas_por_bulto ?? 0),
      finishes: acabado.filter(v => finishOptions.includes(v)),
      otherFinish: acabado.find(v => !finishOptions.includes(v)) ?? "",
      notes: version?.observaciones || bolsa?.otras_caracteristicas || bobina?.otras_caracteristicas || "",
    };
    const timer = window.setTimeout(() => {
      setForm(formPrecargado);
      setCopiado(formPrecargado);
      setStep(0);
      setError("");
    }, 0);
    return () => window.clearTimeout(timer);
  }, [open, base, productoDetalle, categories]);

  // Reiniciar estados cuando se abre el modal para crear un producto nuevo.
  useEffect(() => {
    if (!open || base) return;

    setStep(0);
    setForm(initialForm);
    setMaterialSearch("");
    setMaterialSelectorOpen(false);
    setMaterialModalOpen(false);
    setQuantityUnit("unidad");

    // Limpiar referencias y errores
    setReferenceId("");
    setError("");

    // Limpiar evaluación de viabilidad
    setFeasibility(null);
    setEvaluatedKey("");
    setFeasibilityError(null);
    setChecking(false);

    // Limpiar cálculos de peso
    setWeights(null);
    setCalculatingWeight(false);
    setWeightError("");
  }, [open, base]);

  // Vista previa: usa el endpoint y las reglas de viabilidad existentes.
  // La evaluación no guarda producto ni crea registros de evaluación.
  const payload = useMemo<EvaluarViabilidadPayload | null>(() => {
    if (!categoryId) return null;
    const s = form;
    return {
      datos_especificacion: {
        tipo_producto: s.productType,
        especificacion: {
          categoria_producto: categoryId, material: s.material, capas: s.layers,
          apto_alimento: s.food, micraje: s.micraje || null, color_bolsa: s.color,
          impresion: s.impression, tipo_impresion: s.printType,
          tratamiento_impresion: s.printTreatment,
          cara_impresion: s.impression ? s.printFace : "",

          // Colores requeridos por cada cara
          colores_cara_a: s.impression && s.colorsFaceA !== ""
            ? Number(s.colorsFaceA)
            : null,
          colores_cara_b: s.impression && s.printFace === "dos_caras" && s.colorsFaceB !== ""
            ? Number(s.colorsFaceB)
            : null,

          // Rodillos requeridos por cada cara
          numero_rodillo_cara_a: s.impression ? s.printRollerFaceA.trim() : "",
          numero_rodillo_cara_b: s.impression && s.printFace === "dos_caras"
            ? s.printRollerFaceB.trim() || null
            : "",
          tipo_impresion_cara_a: s.impression ? s.printTypeFaceA : "",
          tipo_impresion_cara_b: s.impression && s.printFace === "dos_caras" ? s.printTypeFaceB : "",
          denominacion_arte_cara_a: s.impression ? s.printArtNameFaceA.trim() : "",
          denominacion_arte_cara_b: s.impression && s.printFace === "dos_caras" ? s.printArtNameFaceB.trim() : "",

          opacidad: "", tratamientos_acabados_especiales: s.finishes, otras_caracteristicas: s.notes,
        },
        ...(s.productType === "bolsa" ? {
          especificacion_bolsa: {
            ancho_doblado: bolsaDimensiones.anchoDoblado ?? Number(s.widthFlat),
            ancho_desdoblado: s.widthFlat,
            largo_doblado: bolsaDimensiones.largoDoblado ?? Number(s.foldLength),
            largo_desdoblado: s.foldLength,
            fuelle: s.fuelle, fuelle_izquierdo: medidaFuelleLateral(s, "Izquierda"),
            fuelle_derecho: medidaFuelleLateral(s, "Derecha"),
            fuelle_inferior: medidaFuelleSuperiorInferior(s, "Abajo"),
            fuelle_superior: medidaFuelleSuperiorInferior(s, "Arriba"), tipo_troquel: s.troquel,
            tipo_sello: s.sello, pestana: s.pestana,
            acabado_especial: [...s.finishes.filter(v => v !== "otro"), ...(s.finishes.includes("otro") && s.otherFinish ? [s.otherFinish.trim().toLowerCase()] : [])].join(","),
            otras_caracteristicas: s.troquel === "sello_doble_fondo"
              ? `Sello doble fondo. ${s.notes}`.trim()
              : s.notes,
          }
        } : {
          especificacion_bobina: {
            ancho: s.width,
            fuelle_izquierdo: bobinaDimensiones.izquierdo || null,
            fuelle_derecho: bobinaDimensiones.derecho || null,
            fuelle_superior: null,
            fuelle_inferior: null,
            diametro: s.diameter || null,
            diametro_nucleo: s.coreDiameter || null,
            longitud: s.meters || null,
            tipo_nucleo: s.coreType,
            peso: s.weight || null,
            configuracion_pelicula: s.filmConfig,
            otras_caracteristicas: s.notes,
          }
        }),
      },
    };
  }, [categoryId, form, bolsaDimensiones, bobinaDimensiones]);

  const payloadKey = JSON.stringify(payload);
  const weightPayload = payload?.datos_especificacion ?? null;
  const isReadyForFeasibility = Boolean(open && payload && form.material && form.layers && form.micraje);


  // Calcula el peso utilizando el mismo endpoint de RequerimientosPage.
  useEffect(() => {
    let vigente = true;

    const cantidad = Number(form.quantity);


    if (
      !open ||
      !categoryId ||
      !weightPayload ||
      !form.quantity.trim() ||
      !Number.isFinite(cantidad) ||
      cantidad <= 0 ||
      !form.material ||
      !form.micraje ||
      (form.productType === "bolsa" ? !form.widthFlat : !form.width) ||
      (form.productType === "bolsa" ? !form.foldLength : !form.meters)
    ) {
      setWeights(null);
      setCalculatingWeight(false);
      setWeightError("");
      return;
    }

    const timer = window.setTimeout(async () => {
      setCalculatingWeight(true);
      setWeightError("");

      try {
        const resultado = await api.post<PesosProductoResponse>(
          "/comercial/cotizaciones/calcular-peso/",
          {
            cantidad: cantidad,
            datos_especificacion: weightPayload,
          },
        );

        if (vigente) {
          setWeights(resultado);

          if (
            !resultado.exito ||
            resultado.peso_unitario_kg == null ||
            resultado.peso_total_kg == null
          ) {
            setWeightError(
              resultado.mensaje || "El servidor no devolvió los pesos calculados.",
            );
          } else {
            setWeightError("");
          }
        }
      } catch (error) {
        if (vigente) {
          console.error("No se pudo calcular el peso de la especificación", error);
          setWeights(null);
          setWeightError(
            "No se pudo calcular el peso. Verifica los datos de la especificación.",
          );
        }
      } finally {
        if (vigente) setCalculatingWeight(false);
      }
    }, 250);

    return () => {
      vigente = false;
      window.clearTimeout(timer);
    };
  }, [
    open,
    categoryId,
    form.quantity,
    form.material,
    form.micraje,
    form.width,
    form.widthFlat,
    form.foldLength,
    form.meters,
    form.productType,
    quantityUnit,
    weightPayload,
  ]);

  useEffect(() => {
    if (!isReadyForFeasibility || !payload) return;
    const controller = new AbortController();
    const timer = window.setTimeout(async () => {
      setChecking(true); setFeasibilityError(null);
      try {
        const result = await viabilidadApi.evaluarProducto(payload, controller.signal);
        setFeasibility(result); setEvaluatedKey(payloadKey);
      }
      catch (e) {
        if (!controller.signal.aborted) {
          const error = e as { response?: { data?: { detail?: string; mensaje?: string } }; details?: unknown; message?: string };
          const response = error.response?.data;
          const details = error.details;
          const detailText = typeof details === "string" ? details : details && typeof details === "object" ? Object.values(details as Record<string, unknown>).flat().map(String).join(" ") : "";
          setFeasibilityError(response?.mensaje || response?.detail || detailText || error.message || "No se pudo consultar la viabilidad."); setEvaluatedKey(payloadKey);
        }
      } finally { if (!controller.signal.aborted) setChecking(false); }
    }, 450);
    return () => { clearTimeout(timer); controller.abort(); };
  }, [open, payload, payloadKey, isReadyForFeasibility]);
  const nombreGenerado = useMemo(() => {
    const dimensiones = form.productType === "bolsa"
      ? [form.widthFlat, form.micraje, form.foldLength]
      : [form.width, form.meters, form.micraje];

    const medidas = dimensiones
      .map(dimensionComoTexto)
      .filter(Boolean)
      .join("X");

    return [
      form.productType === "bolsa" ? "BLS" : "BOB",
      form.material.trim().toUpperCase(),
      form.color.trim().toUpperCase(),
      medidas,
    ].filter(Boolean).join(" ");
  }, [
    form.productType,
    form.material,
    form.color,
    form.widthFlat,
    form.width,
    form.micraje,
    form.foldLength,
    form.meters,
  ]);

  if (!open) return null;
  const set = <K extends keyof Wizard>(key: K, value: Wizard[K]) => setForm(current => ({ ...current, [key]: value }));
  const activeCategories = categories.filter(c => c.activo);
  const categoryOptions = base && !activeCategories.some(c => c.id === base.categoria)
    ? [...activeCategories, ...categories.filter(c => c.id === base.categoria)]
    : activeCategories;
  const field = (label: string, key: keyof Wizard, props: { type?: string; required?: boolean; placeholder?: string; options?: string[] } = {}) => (
    <label className="block"><span className={labelClass}>{label}{props.required && <b className="text-red-500"> *</b>}</span>
      {props.options ? <select className={inputClass} value={String(form[key])} required={props.required} onChange={e => set(key, e.target.value as never)}><option value="">Seleccionar</option>{props.options.map(v => <option key={v} value={v}>{v}</option>)}</select> :
        <input className={inputClass} type={props.type ?? "text"} min={props.type === "number" ? "0" : undefined} step={props.type === "number" ? "any" : undefined} required={props.required} placeholder={props.placeholder} value={String(form[key] ?? "")} onChange={e => set(key, e.target.value as never)} />}
    </label>
  );
  const sectionTitle = (title: string, subtitle: string) => <div className="mb-4"><h3 className="font-semibold text-slate-800">{title}</h3><p className="text-xs text-slate-500">{subtitle}</p></div>;

  const toggle = (label: string, checked: boolean, onChange: (value: boolean) => void) => <label className="flex items-center gap-2 text-sm text-slate-700"><input type="checkbox" checked={checked} onChange={e => onChange(e.target.checked)} className="h-4 w-4 accent-blue-600" />{label}</label>;

  // Copia especificaciones de una referencia homologada a este formulario;
  // no cambia ni homologa el producto de referencia.
  const loadReference = async () => {
    const chosen = commercialProducts.find(p => p.id === Number(referenceId));
    if (!chosen) return;
    try {
      const catalog = await (await import("./productos.api")).productosApi.buscarCatalogo({ q: chosen.codigo, por_pagina: 20 });
      const ref = catalog.productos.find(p => p.producto_id === chosen.id);
      if (!ref) { setError("La ficha homologada no tiene una versión visible en el catálogo."); return; }
      const category = activeCategories.find(c => c.nombre === ref.categoria);
      const tipoReferencia = ref.especificacion_bobina ? "bobina" : "bolsa";
      const bolsaReferencia = ref.especificacion_bolsa;
      const fuellesBolsaReferencia = configuracionFuellePar(
        bolsaReferencia?.fuelle_izquierdo,
        bolsaReferencia?.fuelle_derecho,
      );
      const fuellesSuperiorInferiorReferencia = configuracionFuellePar(
        bolsaReferencia?.fuelle_superior,
        bolsaReferencia?.fuelle_inferior,
      );
      const bobinaIzquierdo = dimensionComoTexto(ref.especificacion_bobina?.fuelle_izquierdo);
      const bobinaDerecho = dimensionComoTexto(ref.especificacion_bobina?.fuelle_derecho);
      const bobinaSuperior = dimensionComoTexto(ref.especificacion_bobina?.fuelle_superior);
      const bobinaInferior = dimensionComoTexto(ref.especificacion_bobina?.fuelle_inferior);
      const bobinaSides = [
        ...(Number(bobinaIzquierdo) > 0 ? ["Izquierda"] : []),
        ...(Number(bobinaDerecho) > 0 ? ["Derecha"] : []),
      ];
      const medidasBobinaSeleccionadas = [
        ...(bobinaSides.includes("Izquierda") ? [bobinaIzquierdo] : []),
        ...(bobinaSides.includes("Derecha") ? [bobinaDerecho] : []),
      ];
      const simetricos = medidasBobinaSeleccionadas.length > 0
        && medidasBobinaSeleccionadas.every(medida => medida === medidasBobinaSeleccionadas[0]);
      const bobinaLengthSides = [
        ...(Number(bobinaSuperior) > 0 ? ["Superior"] : []),
        ...(Number(bobinaInferior) > 0 ? ["Inferior"] : []),
      ];
      const medidasBobinaLongitudSeleccionadas = [
        ...(bobinaLengthSides.includes("Superior") ? [bobinaSuperior] : []),
        ...(bobinaLengthSides.includes("Inferior") ? [bobinaInferior] : []),
      ];
      const largosSimetricos = medidasBobinaLongitudSeleccionadas.length > 0
        && medidasBobinaLongitudSeleccionadas.every(medida => medida === medidasBobinaLongitudSeleccionadas[0]);
      setForm(prev => ({
        ...prev, productType: tipoReferencia,
        categoria: category ? String(category.id) : prev.categoria,
        material: ref.material,
        layers: ref.capas || prev.layers,
        micraje: String(ref.micraje ?? ""),
        impression: ref.impresion,
        color: ref.color_bolsa,
        width: String(ref.especificacion_bolsa?.ancho_doblado ?? ref.especificacion_bobina?.ancho ?? ""),
        widthFlat: String(ref.especificacion_bolsa?.ancho_desdoblado ?? ""),
        length: String(ref.especificacion_bolsa?.largo_doblado ?? ""),
        foldLength: String(ref.especificacion_bolsa?.largo_desdoblado ?? ""),
        fuelle: Boolean(bolsaReferencia?.fuelle || fuellesBolsaReferencia.modo !== "ninguno" || fuellesSuperiorInferiorReferencia.modo !== "ninguno"),
        sideMeasures: {
          Izquierda: fuellesBolsaReferencia.izquierdo,
          Derecha: fuellesBolsaReferencia.derecho,
          Arriba: dimensionComoTexto(bolsaReferencia?.fuelle_superior),
          Abajo: dimensionComoTexto(bolsaReferencia?.fuelle_inferior),
        },
        sideSymmetry: fuellesBolsaReferencia.modo,
        commonSideMeasure: fuellesBolsaReferencia.medidaComun,
        lengthSideSymmetry: fuellesSuperiorInferiorReferencia.modo,
        commonLengthSideMeasure: fuellesSuperiorInferiorReferencia.medidaComun,
        meters: String(ref.especificacion_bobina?.longitud ?? ""), diameter: String(ref.especificacion_bobina?.diametro ?? ""),
        coreDiameter: String(ref.especificacion_bobina?.diametro_nucleo ?? ""), coreType: ref.especificacion_bobina?.tipo_nucleo ?? prev.coreType,
        weight: String(ref.especificacion_bobina?.peso ?? ""), sello: ref.especificacion_bolsa?.tipo_sello ?? prev.sello,
        troquel: ref.especificacion_bolsa?.tipo_troquel ?? prev.troquel,
        bobinaSides,
        bobinaSideMeasures: { Izquierda: bobinaIzquierdo, Derecha: bobinaDerecho },
        bobinaSideSymmetry: simetricos ? "simetrico" : "asimetrico",
        bobinaCommonSideMeasure: simetricos ? medidasBobinaSeleccionadas[0] ?? "" : "",
        bobinaLengthFlat: String(ref.especificacion_bobina?.largo_desdoblado ?? ""),
        bobinaLengthSides,
        bobinaLengthSideMeasures: { Superior: bobinaSuperior, Inferior: bobinaInferior },
        bobinaLengthSideSymmetry: largosSimetricos ? "simetrico" : "asimetrico",
        bobinaCommonLengthSideMeasure: largosSimetricos ? medidasBobinaLongitudSeleccionadas[0] ?? "" : "",
      }));
      setError("");
    } catch { setError("No se pudo cargar la referencia homologada."); }
  };

  // Construye el contrato de creación del módulo Productos y lo envía a la API.
  const save = async () => {
    setError("");
    if (base && (cargandoDetalle || !productoDetalle)) { setError("Espera a que termine de cargar la ficha del producto."); return; }
    if (plantilla && copiado && CAMPOS_FISICOS.every(campo => JSON.stringify(form[campo]) === JSON.stringify(copiado[campo]))) {
      setError(`Todavía es igual a ${plantilla.codigo}: cambia la medida, el material, el espesor, el fuelle o el troquel.`);
      setStep(1);
      return;
    }
    if (!categoryId) { setError("Selecciona una categoría activa del catálogo."); setStep(0); return; }
    const category = categoryOptions.find(c => c.id === categoryId);
    const productType = tipoProductoDesdeCategoria(category?.nombre);
    if (!productType) { setError("La categoría debe identificar si el producto es bolsa o bobina."); setStep(0); return; }
    const errorFisico = validateStep(1);
    if (errorFisico) { setError(errorFisico); setStep(1); return; }
    const largoDobladoBolsa =
      bolsaDimensiones.largoDoblado ?? Number(form.foldLength);

    if (productType === "bolsa" && largoDobladoBolsa === null) {
      setError("No se pudo calcular el largo doblado de la bolsa.");
      setStep(1);
      return;
    }
    const description = [
      `Aplicación prevista: ${form.application}`,
      form.use && `Uso específico: ${form.use}`,
      form.content && `Contenido: ${form.content}`,
    ].filter(Boolean).join("\n");
    const descripcionExistente = (productoDetalle as ProductoComercialDetalle | undefined)?.descripcion ?? "";
    const descripcionAdicional = base
      ? descripcionExistente.split("\n").filter(linea => !/^(Aplicación prevista|Uso específico|Contenido):/i.test(linea.trim())).join("\n").trim()
      : "";
    const descripcionFinal = [descripcionAdicional, description].filter(Boolean).join("\n");
    const versionObservations = [form.notes, form.designId ? `Diseño asociado: ${form.designId}` : ""].filter(Boolean).join("\n");
    const categoriaActual = productoDetalle?.categoria ?? base?.categoria;
    const subcategoriaActual = base && categoriaActual === categoryId
      ? productoDetalle?.subcategoria ?? base.subcategoria
      : null;
    const request: ProductoComercialCreate = {
      ...(plantilla ? { a_partir_de: plantilla.id } : {}),
      producto: { categoria: categoryId, subcategoria: subcategoriaActual, nombre: nombreGenerado, descripcion: descripcionFinal, unidad_medida: form.unit },
      version: {
        material: form.material, capas: form.layers, apto_alimento: form.food, micraje: form.micraje || null,
        ...(modo === "solicitud_comercial"
          ? { material_cotizador: Number(form.materialCotizadorId) }
          : {}),
        color_bolsa: form.color, impresion: form.impression, tipo_impresion: form.printType,
        cara_impresion: form.impression ? form.printFace : null, tratamiento_impresion: form.printTreatment,
        color_impresion: form.printColors.split(",").map(v => v.trim()).filter(Boolean), diseno: Number(form.designId) || null,
        colores_cara_a: form.impression ? Number(form.colorsFaceA) || null : null,
        colores_cara_b: form.impression && form.printFace === "dos_caras" ? Number(form.colorsFaceB) || null : null,
        numero_rodillo_cara_a: form.impression ? form.printRollerFaceA.trim() : "",
        numero_rodillo_cara_b: form.impression && form.printFace === "dos_caras" ? form.printRollerFaceB.trim() : "",
        tipo_impresion_cara_a: form.impression ? form.printTypeFaceA as "corrida" | "dimensionada" | "" : "",
        tipo_impresion_cara_b: form.impression && form.printFace === "dos_caras" ? form.printTypeFaceB as "corrida" | "dimensionada" | "" : "",
        denominacion_arte_cara_a: form.impression ? form.printArtNameFaceA.trim() : "",
        denominacion_arte_cara_b: form.impression && form.printFace === "dos_caras" ? form.printArtNameFaceB.trim() : "",
        metros: form.productType === "bobina" ? form.meters || null : null, observaciones: versionObservations
      },
      ...(productType === "bolsa" ? {
        especificacion_bolsa: {
          ancho_doblado: bolsaDimensiones.anchoDoblado ?? Number(form.widthFlat),
          ancho_desdoblado: form.widthFlat,
          largo_doblado: largoDobladoBolsa ?? form.length,
          largo_desdoblado: form.foldLength,
          fuelle: form.fuelle,
          fuelle_izquierdo: medidaFuelleLateral(form, "Izquierda"), fuelle_derecho: medidaFuelleLateral(form, "Derecha"),
          fuelle_inferior: medidaFuelleSuperiorInferior(form, "Abajo"),
          fuelle_superior: medidaFuelleSuperiorInferior(form, "Arriba"),
          tipo_troquel: form.troquel, tipo_sello: form.sello, pestana: form.pestana,
          acabado_especial: [...form.finishes.filter(v => v !== "otro"), ...(form.finishes.includes("otro") && form.otherFinish.trim() ? [form.otherFinish.trim().toLowerCase()] : [])].join(","), otras_caracteristicas: form.notes
        }
      } : {
        especificacion_bobina: {
          ancho: form.width,
          fuelle_izquierdo: bobinaDimensiones.izquierdo || null,
          fuelle_derecho: bobinaDimensiones.derecho || null,
          fuelle_superior: null,
          fuelle_inferior: null,
          configuracion_pelicula: form.filmConfig,
          diametro: form.diameter || null,
          diametro_nucleo: form.coreDiameter || null,
          tipo_nucleo: form.coreType,
          peso: form.weight || null,
          longitud: form.meters || null,
          otras_caracteristicas: form.notes
        }
      }),
      ...(productType === "bolsa" ? { presentacion: { unidades_por_fajo: Number(form.unitsPerPack) || 0, fajos_por_bulto: Number(form.fajosPerBundle) || 0, paquetes_por_jaba: Number(form.packagesPerJaba) || 0, jabas_por_bulto: Number(form.jabasPerBundle) || 0 } } : {}),
    };
    try {
      const datosCantidad: DatosCantidadProducto = {
        cantidad: form.quantity,
        unidad_comercial:
          quantityUnit === "rollos" ? "bobina" : quantityUnit,
      };

      // ==========================================
      // MODO COMERCIAL: NO CREAR PRODUCTO OFICIAL
      // ==========================================
      if (modo === "solicitud_comercial") {

        if (producto) {
          throw new Error(
            "No se puede editar un producto oficial desde el registro de una solicitud comercial."
          );
        }

        if (!onSolicitudCreada) {
          throw new Error(
            "No se configuró el receptor de la especificación comercial."
          );
        }

        // Devolvemos los datos técnicos y la evaluación correspondiente
        // exactamente a la especificación actual. Nunca reutilizar un
        // resultado anterior ni considerar viable una evaluación pendiente.
        const resultadoActual =
          !checking && evaluatedKey === payloadKey ? feasibility : null;
        onSolicitudCreada(request, datosCantidad, resultadoActual);

        onClose();
        return;
      }

      // ==========================================
      // MODO CATÁLOGO: COMPORTAMIENTO ACTUAL
      // ==========================================
      const guardado = producto
        ? await update.mutateAsync({
          id: producto.id,
          data: request,
        })
        : await create.mutateAsync(request);

      onSuccess?.(guardado, datosCantidad);

      onClose();

    } catch (e) {
      const response = (
        e as {
          response?: {
            data?: Record<string, unknown>;
          };
        }
      ).response?.data;

      const detail = response
        ? Object.values(response).flat().map(String).join(" ")
        : "";

      setError(
        detail ||
        (e instanceof Error
          ? e.message
          : "No se pudo guardar el producto comercial. Revisa los datos e inténtalo otra vez.")
      );
    }
  };

  // Validaciones de navegación entre pasos, antes de permitir avanzar.

  const validateStep = (stepToValidate: number): string | null => {
    if (stepToValidate === 0) {
      if (!form.categoria) {
        return "Selecciona una categoría para continuar.";
      }
      if (!tipoProductoDesdeCategoria(categories.find(c => String(c.id) === form.categoria)?.nombre)) {
        return "La categoría debe corresponder a una bolsa o una bobina.";
      }
    }

    if (stepToValidate === 1) {
      if (modo === "solicitud_comercial" && !materialCotizadorSeleccionado) {
        return "Selecciona un color o material activo del catálogo del Cotizador.";
      }
      if (modo === "catalogo" && !form.color.trim()) {
        return "Selecciona el color del producto: de él sale el precio.";
      }
      if (!form.material || !form.layers) {
        return "Selecciona el material y el número de capas.";
      }
      if (!form.micraje.trim() || Number(form.micraje) <= 0) {
        return "Ingresa un espesor mayor que cero.";
      }
      if (form.productType === "bobina") {
        if (!form.width.trim() || Number(form.width) <= 0) {
          return "Ingresa un ancho de bobina mayor que cero.";
        }

        if (bobinaDimensiones.error) {
          return bobinaDimensiones.error;
        }

        if (!form.meters.trim() || Number(form.meters) <= 0) {
          return "Ingresa una longitud de bobina mayor que cero.";
        }
      } else {

        if (!form.widthFlat.trim() || Number(form.widthFlat) <= 0) {
          return "Ingresa un ancho desdoblado mayor que cero.";
        }

        if (bolsaDimensiones.error) {
          return bolsaDimensiones.error;
        }

        if (!form.foldLength.trim() || Number(form.foldLength) <= 0) {
          return "Ingresa un largo desdoblado mayor que cero.";
        }

        if (bolsaDimensiones.largoError) {
          return bolsaDimensiones.largoError;
        }

      }
      if (form.productType === "bolsa" && form.finishes.length > 1) {
        return "Solo puedes seleccionar un acabado especial.";
      }
      if (
        form.productType === "bolsa" &&
        form.finishes.includes("otro") &&
        !form.otherFinish.trim()
      ) {
        return "Especifica el acabado especial seleccionado.";
      }
    }

    if (stepToValidate === 2 && form.impression) {
      if (!form.printFace) {
        return "Selecciona una o dos caras de impresión.";
      }
      if (!form.colorsFaceA.trim() || Number(form.colorsFaceA) <= 0) {
        return "Indica una cantidad válida de colores para la cara A.";
      }
      if (form.printFace === "dos_caras") {
        if (!form.colorsFaceB.trim() || Number(form.colorsFaceB) <= 0) {
          return "Indica una cantidad válida de colores para la cara B.";
        }
      }
    }

    return null;
  };

  const advance = () => {
    setError("");

    const validationError = validateStep(step);

    if (validationError) {
      setError(validationError);
      return;
    }

    setStep(current => Math.min(current + 1, steps.length - 1));
  };

  // Contenido de cada paso del wizard:
  // 0 Aplicación · 1 Características físicas · 2 Impresión · 3 Diseño
  // 4 Cantidad/presentación · 5 Observaciones y resumen.
  const stepBody = () => {
    if (step === 0) return <div className="grid gap-4 sm:grid-cols-2">
      <label className="block">
        <span className={labelClass}>Categoría *</span>

        <select
          className={inputClass}
          value={form.categoria}
          required
          onChange={(e) => {
            const categoriaSeleccionada = categoryOptions.find(
              (c) => String(c.id) === e.target.value
            );
            const nuevoTipo = tipoProductoDesdeCategoria(categoriaSeleccionada?.nombre);

            setForm((current) => ({
              ...current,
              categoria: e.target.value,
              ...(nuevoTipo
                ? { productType: nuevoTipo }
                : {}),
            }));
          }}
        >
          <option value="">Seleccionar categoría</option>

          {categoryOptions.map((categoria) => (
            <option key={categoria.id} value={String(categoria.id)}>
              {categoria.nombre}
            </option>
          ))}
        </select>
      </label>
      <label className="block"><span className={labelClass}>Aplicación prevista</span><select className={inputClass} value={form.application} onChange={e => set("application", e.target.value)}>{applications.map(a => <option key={a}>{a}</option>)}</select></label>
      {field("Uso específico", "use", { placeholder: "Ej. Empaque general" })}
      {field("¿Qué contendrá?", "content")}

      {!plantilla && <div className="sm:col-span-2 rounded-lg border border-blue-100 bg-blue-50/70 p-3"><label className={labelClass}>Usar producto homologado como referencia (no lo homologa)</label><div className="flex flex-col gap-2 sm:flex-row"><select className={inputClass} value={referenceId} onChange={e => setReferenceId(e.target.value)}><option value="">Empezar desde cero</option>{commercialProducts.map(p => <option key={p.id} value={p.id}>{p.codigo} · {p.nombre}</option>)}</select><button type="button" onClick={loadReference} disabled={!referenceId} className="shrink-0 rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm font-medium disabled:opacity-50">Cargar referencia</button></div></div>}
    </div>;

    if (step === 1) return <div className="space-y-5">{sectionTitle("Material y dimensiones", "Especificación asociada a la primera versión del producto")}

      {/* FILA 1: MATERIAL Y CAPAS */}
      <div className="grid gap-4 sm:grid-cols-3">
        {modo === "solicitud_comercial" ? (
          <div className="relative block sm:col-span-2">
            <span className={labelClass}>Color o material *</span>

            <div className="flex items-stretch gap-2">
              <div className="relative min-w-0 flex-1">
                <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />

                <input
                  className={`${inputClass} pl-9`}
                  value={
                    materialSelectorOpen
                      ? materialSearch
                      : (materialCotizadorSeleccionado?.nombre ?? materialSearch)
                  }
                  placeholder={
                    cargandoMaterialesCotizador
                      ? "Cargando materiales..."
                      : "Buscar color o material..."
                  }
                  disabled={cargandoMaterialesCotizador || errorMaterialesCotizador}
                  onFocus={() => {
                    setMaterialSearch("");
                    setMaterialSelectorOpen(true);
                  }}
                  onChange={(event) => {
                    setMaterialSearch(event.target.value);
                    setMaterialSelectorOpen(true);
                  }}
                  onKeyDown={(event) => {
                    if (event.key === "Escape") {
                      setMaterialSelectorOpen(false);
                    }

                    if (event.key === "Enter" && materialesFiltrados.length === 1) {
                      event.preventDefault();

                      const seleccionado = materialesFiltrados[0];

                      setForm((current) => ({
                        ...current,
                        materialCotizadorId: String(seleccionado.id),
                        material: seleccionado.tipo_material || "",
                        color: seleccionado.nombre,
                      }));

                      setMaterialSearch(seleccionado.nombre);
                      setMaterialSelectorOpen(false);
                    }
                  }}
                  aria-label="Buscar color o material"
                  aria-expanded={materialSelectorOpen}
                  aria-controls="material-cotizador-options"
                  role="combobox"
                  aria-autocomplete="list"
                />

                {materialSelectorOpen && (
                  <div
                    id="material-cotizador-options"
                    role="listbox"
                    className="absolute z-30 mt-1 max-h-64 w-full overflow-y-auto rounded-lg border border-slate-200 bg-white py-1 shadow-xl"
                  >
                    {materialesFiltrados.length > 0 ? (
                      materialesFiltrados.map((item: MaterialCotizador) => (
                        <button
                          type="button"
                          key={item.id}
                          role="option"
                          aria-selected={item.id === Number(form.materialCotizadorId)}
                          onClick={() => {
                            setForm((current) => ({
                              ...current,
                              materialCotizadorId: String(item.id),
                              material: item.tipo_material || "",
                              color: item.nombre,
                            }));

                            setMaterialSearch(item.nombre);
                            setMaterialSelectorOpen(false);
                          }}
                          className="flex w-full items-center justify-between gap-3 px-3 py-2.5 text-left text-sm hover:bg-blue-50"
                        >
                          <span className="font-medium text-slate-700">
                            {item.nombre}
                          </span>
                          <span className="shrink-0 text-xs text-slate-500">
                            {item.tipo_material}
                          </span>
                        </button>
                      ))
                    ) : (
                      <div className="px-3 py-3 text-sm text-slate-500">
                        No se encontraron materiales con “{materialSearch}”.
                      </div>
                    )}
                  </div>
                )}
              </div>

              <button
                type="button"
                onClick={() => {
                  setMaterialSelectorOpen(false);
                  setMaterialModalOpen(true);
                }}
                className="inline-flex shrink-0 items-center gap-1.5 rounded-lg border border-blue-200 bg-blue-50 px-3 text-sm font-semibold text-blue-700 hover:bg-blue-100"
                title="Agregar material al catálogo"
                aria-label="Agregar nuevo material"
              >
                <Plus className="h-4 w-4" />
                <span>Agregar</span>
              </button>
            </div>

            {errorMaterialesCotizador && (
              <p className="mt-1 text-xs text-red-600" role="alert">
                No se pudo cargar el catálogo de materiales del Cotizador.
              </p>
            )}

            {!cargandoMaterialesCotizador &&
              !errorMaterialesCotizador &&
              materialesDisponibles.length === 0 && (
                <p className="mt-1 text-xs text-amber-700" role="alert">
                  No hay materiales activos con tipo de plástico configurado.
                </p>
              )}

            {materialCotizadorSeleccionado && (
              <p className="mt-1 text-xs text-slate-500">
                Tipo de material asignado automáticamente:{" "}
                <strong>{materialCotizadorSeleccionado.tipo_material}</strong>
              </p>
            )}
          </div>
        ) : (
          <>
            {field("Material", "material", {
              options: ["PEBD", "PEAD", "PP", "BOPP", "OTRO"],
              required: true,
            })}

            <ColorProductoField material={form.material} color={form.color} onChange={color => set("color", color)} />
          </>
        )}

        {field("Capas", "layers", {
          options: layers.map(([v]) => v),
          required: true,
        })}
      </div>


      {/* FILA 2: ESPESOR Y DIMENSIONES */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">

        {field("Espesor (micras)", "micraje", {
          type: "number",
          required: true,
          placeholder: "Ej. 50",
        })}

        {form.productType === "bolsa" ? (
          <>
            {field("Ancho desdoblado (cm)", "widthFlat", {
              type: "number",
              required: true,
              placeholder: "Ej. 50",
            })}

            {field("Largo desdoblado (cm)", "foldLength", {
              type: "number",
              required: true,
              placeholder: "Ej. 60",
            })}
          </>
        ) : (
          <>
            {field("Ancho de bobina (cm)", "width", {
              type: "number",
              required: true,
              placeholder: "Ej. 100",
            })}

            {field("Metros por rollo (m)", "meters", {
              type: "number",
              required: true,
              placeholder: "Ej. 500",
            })}
          </>
        )}
      </div>

      {/* DIMENSIONES DOBLADAS CALCULADAS */}
      {form.productType === "bolsa" && (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">

          {bolsaDimensiones.hayFuelleAncho && (
            <label className="block">
              <span className="mb-1.5 block text-xs font-semibold text-blue-700">
                Ancho doblado calculado (cm)
              </span>
              <input
                className="w-full cursor-not-allowed rounded-lg border border-blue-200 bg-blue-50 px-3 py-2.5 text-sm font-semibold text-blue-800"
                type="number"
                value={bolsaDimensiones.anchoDoblado ?? ""}
                readOnly
              />
              <span className="mt-1 block text-xs text-blue-600">
                Resultado automático según los fuelles laterales.
              </span>
            </label>
          )}

          {bolsaDimensiones.hayFuelleLargo && (
            <label className="block">
              <span className="mb-1.5 block text-xs font-semibold text-blue-700">
                Largo doblado calculado (cm)
              </span>
              <input
                className="w-full cursor-not-allowed rounded-lg border border-blue-200 bg-blue-50 px-3 py-2.5 text-sm font-semibold text-blue-800"
                type="number"
                value={bolsaDimensiones.largoDoblado ?? ""}
                readOnly
              />
              <span className="mt-1 block text-xs text-blue-600">
                Resultado automático según los fuelles superior e inferior.
              </span>
            </label>
          )}

          {bolsaDimensiones.error && (
            <p className="text-xs text-red-600 sm:col-span-2" role="alert">
              {bolsaDimensiones.error}
            </p>
          )}

          {bolsaDimensiones.largoError && (
            <p className="text-xs text-red-600 sm:col-span-2" role="alert">
              {bolsaDimensiones.largoError}
            </p>
          )}
        </div>
      )}

      {
        form.productType === "bolsa" && (
          <div className="border-t border-slate-200 pt-4">
            <div className="mb-4 flex flex-col gap-1">
              <h4 className="text-sm font-semibold text-slate-800">Fuelles · Posición y simetría</h4>
              <p className="text-xs text-slate-500">Configura cada pareja de lados de forma independiente.</p>
            </div>

            <div className="grid grid-cols-1 items-start gap-4 lg:grid-cols-[minmax(0,1.7fr)_minmax(260px,0.9fr)]">
              {/* Configuración */}
              <div className="grid min-w-0 gap-3">
                <section className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
                  <div className="mb-3 flex items-start justify-between gap-3">
                    <div>
                      <h5 className="text-sm font-semibold text-slate-800">Fuelles laterales</h5>
                      <p className="mt-0.5 text-xs text-slate-500">Izquierdo y derecho</p>
                    </div>
                    <span className="rounded-full bg-slate-100 px-2.5 py-1 text-[11px] font-medium text-slate-600">Ancho</span>
                  </div>
                  <div className="grid grid-cols-3 gap-2" role="group" aria-label="Modalidad de fuelles laterales">
                    {opcionesModalidadFuelle.map(option => {
                      const selected = form.sideSymmetry === option.value;
                      return (
                        <button
                          key={option.value}
                          type="button"
                          aria-pressed={selected}
                          onClick={() => setForm(f => {
                            const sideMeasures = option.value === "asimetrico" && f.sideSymmetry === "simetrico" && f.commonSideMeasure
                              ? { ...f.sideMeasures, Izquierda: f.commonSideMeasure, Derecha: f.commonSideMeasure }
                              : f.sideMeasures;
                            return {
                              ...f,
                              sideSymmetry: option.value,
                              commonSideMeasure: option.value === "simetrico"
                                ? f.sideSymmetry === "simetrico"
                                  ? f.commonSideMeasure
                                  : sideMeasures.Izquierda && sideMeasures.Izquierda === sideMeasures.Derecha ? sideMeasures.Izquierda : ""
                                : f.commonSideMeasure,
                              sideMeasures,
                              fuelle: option.value !== "ninguno" || f.lengthSideSymmetry !== "ninguno",
                            };
                          })}
                          className={`min-h-[58px] rounded-lg border px-2 py-2 text-left transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-300 ${selected ? "border-blue-500 bg-blue-50 ring-1 ring-blue-200" : "border-slate-200 bg-white hover:border-blue-300 hover:bg-slate-50"}`}
                        >
                          <span className={`block text-xs font-semibold ${selected ? "text-blue-700" : "text-slate-700"}`}>{option.label}</span>
                          <span className="mt-0.5 block text-[10px] text-slate-500">{option.description}</span>
                        </button>
                      );
                    })}
                  </div>
                  {form.sideSymmetry === "simetrico" && (
                    <label className="mt-3 block max-w-sm">
                      <span className={labelClass}>Medida del fuelle lateral (cm)</span>
                      <input type="number" min="0" step="any" className={inputClass} value={form.commonSideMeasure} onChange={e => setForm(f => ({ ...f, commonSideMeasure: e.target.value, fuelle: true }))} placeholder="Ej. 5" />
                      <span className="mt-1 block text-[11px] text-slate-500">Se aplicará a ambos lados.</span>
                    </label>
                  )}
                  {form.sideSymmetry === "asimetrico" && (
                    <div className="mt-3 grid gap-3 sm:grid-cols-2">
                      {([ ["Izquierda", "Fuelle izquierdo"], ["Derecha", "Fuelle derecho"] ] as const).map(([side, label]) => (
                        <label key={side} className="block">
                          <span className={labelClass}>{label} (cm)</span>
                          <input type="number" min="0" step="any" className={inputClass} value={form.sideMeasures[side]} onChange={e => setForm(f => ({ ...f, fuelle: true, sideMeasures: { ...f.sideMeasures, [side]: e.target.value } }))} placeholder="Medida en cm" />
                        </label>
                      ))}
                    </div>
                  )}
                </section>

                <section className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
                  <div className="mb-3 flex items-start justify-between gap-3">
                    <div>
                      <h5 className="text-sm font-semibold text-slate-800">Fuelles superior e inferior</h5>
                      <p className="mt-0.5 text-xs text-slate-500">Parte superior e inferior de la bolsa</p>
                    </div>
                    <span className="rounded-full bg-slate-100 px-2.5 py-1 text-[11px] font-medium text-slate-600">Largo</span>
                  </div>
                  <div className="grid grid-cols-3 gap-2" role="group" aria-label="Modalidad de fuelles superior e inferior">
                    {opcionesModalidadFuelle.map(option => {
                      const selected = form.lengthSideSymmetry === option.value;
                      return (
                        <button
                          key={option.value}
                          type="button"
                          aria-pressed={selected}
                          onClick={() => setForm(f => {
                            const sideMeasures = option.value === "asimetrico" && f.lengthSideSymmetry === "simetrico" && f.commonLengthSideMeasure
                              ? { ...f.sideMeasures, Arriba: f.commonLengthSideMeasure, Abajo: f.commonLengthSideMeasure }
                              : f.sideMeasures;
                            return {
                              ...f,
                              lengthSideSymmetry: option.value,
                              commonLengthSideMeasure: option.value === "simetrico"
                                ? f.lengthSideSymmetry === "simetrico"
                                  ? f.commonLengthSideMeasure
                                  : sideMeasures.Arriba && sideMeasures.Arriba === sideMeasures.Abajo ? sideMeasures.Arriba : ""
                                : f.commonLengthSideMeasure,
                              sideMeasures,
                              fuelle: option.value !== "ninguno" || f.sideSymmetry !== "ninguno",
                            };
                          })}
                          className={`min-h-[58px] rounded-lg border px-2 py-2 text-left transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-300 ${selected ? "border-blue-500 bg-blue-50 ring-1 ring-blue-200" : "border-slate-200 bg-white hover:border-blue-300 hover:bg-slate-50"}`}
                        >
                          <span className={`block text-xs font-semibold ${selected ? "text-blue-700" : "text-slate-700"}`}>{option.label}</span>
                          <span className="mt-0.5 block text-[10px] text-slate-500">{option.description}</span>
                        </button>
                      );
                    })}
                  </div>
                  {form.lengthSideSymmetry === "simetrico" && (
                    <label className="mt-3 block max-w-sm">
                      <span className={labelClass}>Medida del fuelle superior/inferior (cm)</span>
                      <input type="number" min="0" step="any" className={inputClass} value={form.commonLengthSideMeasure} onChange={e => setForm(f => ({ ...f, commonLengthSideMeasure: e.target.value, fuelle: true }))} placeholder="Ej. 5" />
                      <span className="mt-1 block text-[11px] text-slate-500">Se aplicará a ambos lados.</span>
                    </label>
                  )}
                  {form.lengthSideSymmetry === "asimetrico" && (
                    <div className="mt-3 grid gap-3 sm:grid-cols-2">
                      {([ ["Arriba", "Fuelle superior"], ["Abajo", "Fuelle inferior"] ] as const).map(([side, label]) => (
                        <label key={side} className="block">
                          <span className={labelClass}>{label} (cm)</span>
                          <input type="number" min="0" step="any" className={inputClass} value={form.sideMeasures[side]} onChange={e => setForm(f => ({ ...f, fuelle: true, sideMeasures: { ...f.sideMeasures, [side]: e.target.value } }))} placeholder="Medida en cm" />
                        </label>
                      ))}
                    </div>
                  )}
                </section>
              </div>

              {/* Esquema */}
              <div className="flex flex-col items-center rounded-xl border border-slate-200 bg-slate-50 p-4">
                <div className="mb-1 w-full text-left">
                  <h5 className="text-sm font-semibold text-slate-800">Vista de los fuelles</h5>
                  <p className="text-xs text-slate-500">Las etiquetas muestran las medidas asignadas.</p>
                </div>
                <FuelleSVG
                  sideSymmetry={form.sideSymmetry}
                  lengthSideSymmetry={form.lengthSideSymmetry}
                  leftMeasure={medidaFuelleLateral(form, "Izquierda")}
                  rightMeasure={medidaFuelleLateral(form, "Derecha")}
                  topMeasure={medidaFuelleSuperiorInferior(form, "Arriba")}
                  bottomMeasure={medidaFuelleSuperiorInferior(form, "Abajo")}
                />
              </div>
            </div>

            {/* TROQUEL */}
            <div className="mt-5 border-t border-slate-200 pt-4">
              <h4 className="mb-3 text-sm font-semibold">
                Troquel · Una sola opción
              </h4>

              <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
                {troqueles.map(t => (
                  <button
                    type="button"
                    key={t.value}
                    onClick={() => set("troquel", t.value)}
                    aria-pressed={form.troquel === t.value}
                    className={`flex min-h-32 flex-col items-center justify-center gap-2 rounded-xl border p-3 text-xs font-bold transition-colors ${form.troquel === t.value
                      ? "border-blue-500 bg-blue-50 text-blue-700"
                      : "border-slate-200 bg-white text-slate-800 hover:border-blue-300"
                      }`}
                  >
                    <TroquelSVG type={t.value} />
                    <span>{t.label}</span>
                  </button>
                ))}
              </div>
            </div>

            {/* SELLO Y PESTAÑA */}
            <div className="mt-5 grid gap-4 border-t border-slate-200 pt-4 sm:grid-cols-2">
              {field("Tipo de sello", "sello", {
                options: ["fondo", "lateral"],
              })}
              {field("Pestaña", "pestana", {
                options: ["sin_pestana", "superior", "inferior", "ambas"],
              })}
            </div>
          </div>

        )
      }

      {form.productType === "bolsa" && <div className="space-y-4 border-t border-slate-200 pt-4"><h4 className="text-sm font-semibold text-slate-800">Presentación y empaquetado</h4><div className="grid gap-3 sm:grid-cols-5"><label className="block"><span className={labelClass}>Unidad base</span><input className={`${inputClass} bg-slate-50`} value="Bolsa" readOnly /></label>{field("Bolsas por paquete/fajo", "unitsPerPack", { type: "number" })}{field("Fajos por bulto", "fajosPerBundle", { type: "number" })}{field("Paquetes por jaba", "packagesPerJaba", { type: "number" })}{field("Jabas por bulto", "jabasPerBundle", { type: "number" })}</div><div><h4 className="mb-2 text-sm font-semibold text-slate-800">Acabados opcionales</h4><div className="flex flex-wrap gap-x-5 gap-y-2">{finishOptions.map(option => <label key={option} className="flex items-center gap-2 text-sm text-slate-700"><input type="checkbox" className="h-4 w-4 accent-blue-600" checked={form.finishes.includes(option)} onChange={e => set("finishes", e.target.checked ? [...form.finishes, option] : form.finishes.filter(v => v !== option))} />{finishLabels[option]}</label>)}</div>{form.finishes.includes("otro") && <input className={`${inputClass} mt-3 max-w-md`} value={form.otherFinish} onChange={e => set("otherFinish", e.target.value)} placeholder="Especifica otro acabado" />}</div></div>}
      {/* Configuración exclusiva para bobinas */}
      {
        form.productType === "bobina" && (
          <div className="space-y-5 border-t border-slate-200 pt-5">
            {/* Fuelles para bobinas */}

            {/* Fuelles exclusivos de bobina */}
            <section className="border-b border-slate-200 pb-5">
              <h4 className="mb-3 text-sm font-semibold text-slate-800">
                Fuelle de bobina · Izquierdo y derecho
              </h4>

              <div className="flex flex-wrap gap-x-5 gap-y-3">
                {(["Izquierda", "Derecha"] as const).map((side) => (
                  <label
                    key={side}
                    className="flex items-center gap-2 text-sm text-slate-700"
                  >
                    <input
                      type="checkbox"
                      checked={form.bobinaSides.includes(side)}
                      onChange={(e) =>
                        setForm((current) => {
                          const nextSides = e.target.checked
                            ? [...current.bobinaSides, side]
                            : current.bobinaSides.filter((item) => item !== side);

                          return {
                            ...current,
                            bobinaSides: nextSides,
                            bobinaCommonSideMeasure:
                              nextSides.length === 0 ? "" : current.bobinaCommonSideMeasure,
                            bobinaSideMeasures:
                              nextSides.length === 0
                                ? { Izquierda: "", Derecha: "" }
                                : current.bobinaSideMeasures,
                          };
                        })
                      }
                      className="h-4 w-4 accent-blue-600"
                    />
                    Fuelle {side.toLowerCase()}
                  </label>
                ))}
              </div>

              {form.bobinaSides.length > 0 && (
                <div className="mt-4 space-y-3">
                  <div className="flex flex-wrap gap-5">
                    <label className="flex items-center gap-2 text-sm">
                      <input
                        type="radio"
                        name="bobinaSideSymmetry"
                        checked={form.bobinaSideSymmetry === "simetrico"}
                        onChange={() => set("bobinaSideSymmetry", "simetrico")}
                      />
                      Simétrico
                    </label>

                    <label className="flex items-center gap-2 text-sm">
                      <input
                        type="radio"
                        name="bobinaSideSymmetry"
                        checked={form.bobinaSideSymmetry === "asimetrico"}
                        onChange={() => set("bobinaSideSymmetry", "asimetrico")}
                      />
                      Asimétrico
                    </label>
                  </div>

                  {form.bobinaSideSymmetry === "simetrico" ? (
                    <label className="block">
                      <span className={labelClass}>Medida común del fuelle (cm)</span>
                      <input
                        type="number"
                        min="0"
                        step="any"
                        className={inputClass}
                        value={form.bobinaCommonSideMeasure}
                        onChange={(e) => set("bobinaCommonSideMeasure", e.target.value)}
                      />
                    </label>
                  ) : (
                    <div className="grid gap-3 sm:grid-cols-2">
                      {form.bobinaSides.map((side) => (
                        <label key={side} className="block">
                          <span className={labelClass}>
                            Fuelle {side.toLowerCase()} (cm)
                          </span>
                          <input
                            type="number"
                            min="0"
                            step="any"
                            className={inputClass}
                            value={form.bobinaSideMeasures[side]}
                            onChange={(e) =>
                              setForm((current) => ({
                                ...current,
                                bobinaSideMeasures: {
                                  ...current.bobinaSideMeasures,
                                  [side]: e.target.value,
                                },
                              }))
                            }
                          />
                        </label>
                      ))}
                    </div>
                  )}
                </div>
              )}

              {form.bobinaSides.length === 0 && (
                <p className="mt-2 text-xs text-slate-500">
                  Sin fuelles seleccionados.
                </p>
              )}
            </section>



            {/* Configuración de película */}
            <section>
              <h4 className="mb-3 text-sm font-semibold text-slate-800">
                Configuración de película / acabado
              </h4>

              <div className="grid gap-3 sm:grid-cols-3">
                {[
                  { value: "tubular", label: "Tubular" },
                  { value: "corte_lateral", label: "Corte lateral" },
                  { value: "corte_separacion", label: "Corte y separación" },
                ].map(option => (
                  <button
                    key={option.value}
                    type="button"
                    onClick={() => set("filmConfig", option.value as Wizard["filmConfig"])}
                    aria-pressed={form.filmConfig === option.value}
                    className={`rounded-xl border p-5 text-sm font-semibold transition ${form.filmConfig === option.value
                      ? "border-blue-500 bg-blue-50 text-blue-700 ring-1 ring-blue-200"
                      : "border-slate-200 bg-white text-slate-700 hover:border-blue-300"
                      }`}
                  >
                    <span className="mb-3 block text-2xl">
                      <FilmConfigSVG
                        type={option.value as FilmConfigSVGProps["type"]}
                      />

                      <span>{option.label}</span>
                    </span>
                    {option.label}
                  </button>
                ))}
              </div>
            </section>

            {/* Aditivos y acabados adicionales */}
            <section className="border-t border-slate-200 pt-4">
              <h4 className="mb-3 text-sm font-semibold text-slate-800">
                Aditivos y acabados adicionales
              </h4>

              <div className="flex flex-wrap gap-x-5 gap-y-3">
                {[
                  { value: "film_aromatizado", label: "Aromatizante" },
                  { value: "antideslizante", label: "Antideslizante" },
                  { value: "proteccion_uv", label: "Protección UV" },
                  { value: "otro", label: "Otro" },
                ].map(option => (
                  <label
                    key={option.value}
                    className="flex items-center gap-2 text-sm text-slate-700"
                  >
                    <input
                      type="checkbox"
                      className="h-4 w-4 accent-blue-600"
                      checked={form.bobinaFinishes.includes(option.value)}
                      onChange={e =>
                        set(
                          "bobinaFinishes",
                          e.target.checked
                            ? [...form.bobinaFinishes, option.value]
                            : form.bobinaFinishes.filter(
                              value => value !== option.value
                            )
                        )
                      }
                    />
                    {option.label}
                  </label>
                ))}
              </div>
            </section>
          </div>
        )
      }
      <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs text-slate-600">La factibilidad se calcula con el servicio de viabilidad de INCORE. Los criterios y rutas corresponden a la configuración productiva vigente.</div>
    </div >;

    if (step === 2) return (
      <div className="space-y-5">
        {sectionTitle(
          "Impresión",
          "Define los datos de impresión guardados en la versión técnica"
        )}

        {toggle(
          "Producto con impresión",
          form.impression,
          (value) => {
            setForm((current) => ({
              ...current,
              impression: value,
              printFace: value ? current.printFace : "una_cara",
              colorsFaceA: value ? current.colorsFaceA : "",
              colorsFaceB: "",
            }));
          }
        )}

        {form.impression && (
          <div className="space-y-4">
            <div>
              <label className={labelClass}>
                Número de caras
              </label>

              <div className="flex flex-wrap gap-5">
                {[
                  ["una_cara", "Una cara"],
                  ["dos_caras", "Dos caras"],
                ].map(([value, label]) => (
                  <label
                    key={value}
                    className="flex items-center gap-2 text-sm text-slate-700"
                  >
                    <input
                      type="radio"
                      name="printFace"
                      value={value}
                      checked={form.printFace === value}
                      onChange={() =>
                        setForm((current) => ({
                          ...current,
                          printFace: value,
                          colorsFaceB:
                            value === "una_cara"
                              ? ""
                              : current.colorsFaceB,
                        }))
                      }
                      className="h-4 w-4 accent-blue-600"
                    />
                    {label}
                  </label>
                ))}
              </div>
            </div>

            <div
              className={`grid gap-4 ${form.printFace === "dos_caras"
                ? "sm:grid-cols-2"
                : "sm:grid-cols-1"
                }`}
            >
              {field("Colores cara A", "colorsFaceA", {
                type: "number",
                required: true,
                placeholder: "Cantidad de colores",
              })}

              {form.printFace === "dos_caras" &&
                field("Colores cara B", "colorsFaceB", {
                  type: "number",
                  required: true,
                  placeholder: "Cantidad de colores",
                })}
            </div>
            {/* Datos técnicos de impresión por cara */}
            <div
              className={`grid gap-4 ${form.printFace === "dos_caras"
                ? "sm:grid-cols-2"
                : "sm:grid-cols-1"
                }`}
            >
              <div className="space-y-4 rounded-xl border border-slate-200 p-4">
                <h4 className="text-sm font-semibold text-slate-800">
                  Cara A
                </h4>

                <label className="block">
                  <span className={labelClass}>N.º de rodillo cara A</span>
                  <input
                    className={inputClass}
                    value={form.printRollerFaceA}
                    onChange={e => set("printRollerFaceA", e.target.value)}
                    placeholder="Número o código del rodillo"
                  />
                </label>

                <label className="block">
                  <span className={labelClass}>Tipo de impresión cara A</span>
                  <select
                    className={inputClass}
                    value={form.printTypeFaceA}
                    onChange={e => set("printTypeFaceA", e.target.value)}
                  >
                    <option value="">Selecciona...</option>
                    <option value="corrida">Corrida</option>
                    <option value="dimensionada">Dimensionada</option>
                  </select>
                </label>

                <label className="block">
                  <span className={labelClass}>Denominación arte cara A</span>
                  <input
                    className={inputClass}
                    value={form.printArtNameFaceA}
                    onChange={e => set("printArtNameFaceA", e.target.value)}
                    placeholder="Nombre del arte"
                  />
                </label>
              </div>

              {form.printFace === "dos_caras" && (
                <div className="space-y-4 rounded-xl border border-slate-200 p-4">
                  <h4 className="text-sm font-semibold text-slate-800">
                    Cara B
                  </h4>

                  <label className="block">
                    <span className={labelClass}>N.º de rodillo cara B</span>
                    <input
                      className={inputClass}
                      value={form.printRollerFaceB}
                      onChange={e => set("printRollerFaceB", e.target.value)}
                      placeholder="Número o código del rodillo"
                    />
                  </label>

                  <label className="block">
                    <span className={labelClass}>Tipo de impresión cara B</span>
                    <select
                      className={inputClass}
                      value={form.printTypeFaceB}
                      onChange={e => set("printTypeFaceB", e.target.value)}
                    >
                      <option value="">Selecciona...</option>
                      <option value="corrida">Corrida</option>
                      <option value="dimensionada">Dimensionada</option>
                    </select>
                  </label>

                  <label className="block">
                    <span className={labelClass}>Denominación arte cara B</span>
                    <input
                      className={inputClass}
                      value={form.printArtNameFaceB}
                      onChange={e => set("printArtNameFaceB", e.target.value)}
                      placeholder="Nombre del arte"
                    />
                  </label>
                </div>
              )}
            </div>

            {/* Referencia del diseño */}
            <div className="space-y-3 border-t border-slate-200 pt-4">
              <label className="block">
                <span className={labelClass}>
                  Archivo de referencia del logo o diseño (máx. 1,5 MB)
                </span>

                <input
                  type="file"
                  accept="image/*,.pdf"
                  className={inputClass}
                  onChange={e => {
                    const file = e.target.files?.[0] ?? null;

                    if (file && file.size > 1.5 * 1024 * 1024) {
                      setError("El archivo de referencia no debe superar 1,5 MB.");
                      e.target.value = "";
                      set("referenceFile", null);
                      return;
                    }

                    setError("");
                    set("referenceFile", file);
                  }}
                />

                {form.referenceFile && (
                  <p className="mt-1 text-xs text-slate-500">
                    Archivo seleccionado: {form.referenceFile.name}
                  </p>
                )}
              </label>

              <label className="block">
                <span className={labelClass}>
                  Referencia / comentarios de diseño
                </span>
                <textarea
                  className={inputClass}
                  rows={3}
                  value={form.designReference}
                  onChange={e => set("designReference", e.target.value)}
                  placeholder="Indicaciones adicionales del diseño..."
                />
              </label>

              <p className="rounded-lg border border-blue-100 bg-blue-50 p-3 text-xs text-slate-600">
                En homologación será obligatorio el arte definitivo con medidas
                proporcionadas por el proveedor de clichés.
              </p>
            </div>

          </div>
        )}
        {/* Arte y diseño integrado */}
      </div>
    );

    if (step === 3) return (
      <div className="space-y-5">
        {sectionTitle("Cantidad y peso", "Indica la cantidad para consultar el peso con el cálculo existente de INCORE.")}
        <div className="grid gap-4 sm:grid-cols-2">
          <label className="block">
            <span className={labelClass}>Cantidad a calcular *</span>

            <input
              className={inputClass}
              type="number"
              min="0.01"
              step="any"
              value={form.quantity}
              onChange={e => set("quantity", e.target.value)}
              placeholder={
                quantityUnit === "kg"
                  ? "Peso solicitado en kg"
                  : quantityUnit === "rollos"
                    ? "Cantidad de rollos"
                    : "Cantidad de bolsas"
              }
            />
          </label>

          <label className="block">
            <span className={labelClass}>Unidad para calcular</span>

            <select
              className={inputClass}
              value={quantityUnit}
              onChange={e =>
                setQuantityUnit(e.target.value as typeof quantityUnit)
              }
            >
              <option value="unidad">Unidades</option>
              <option value="kg">Kg</option>
              {form.productType === "bobina" && (
                <option value="rollos">Rollos</option>
              )}
            </select>
          </label>
        </div>

        {form.productType === "bolsa" && (
          <p className="rounded-lg border border-blue-100 bg-blue-50 p-3 text-sm text-slate-700">
            Presentación configurada en Características físicas: {form.unitsPerPack || "0"} bolsas por paquete/fajo · {form.packagesPerJaba || "0"} paquetes por jaba · {form.jabasPerBundle || "0"} jabas por bulto.
          </p>
        )}

        {calculatingWeight && (
          <div className="flex items-center gap-2 rounded-lg border border-slate-200 bg-slate-50 p-3 text-sm text-slate-600" role="status">
            <LoaderCircle className="h-4 w-4 animate-spin" /> Calculando peso…
          </div>
        )}

        {weightError && (
          <div role="alert" className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-sm text-amber-900">
            {weightError}
          </div>
        )}

        {weights?.exito && (
          <div className="grid gap-3 sm:grid-cols-2">
            <div className="rounded-xl border border-emerald-200 bg-emerald-50 p-4">
              <p className="text-xs font-semibold text-emerald-800">
                {quantityUnit === "kg" ? "Peso unitario" : "Peso calculado"}
              </p>

              <p className="mt-1 text-xl font-bold text-emerald-950">
                {quantityUnit !== "kg"
                  ? `${Number(form.quantity).toLocaleString("es-BO", {
                    maximumFractionDigits: 3,
                  })} kg`
                  : `${Number(weights.peso_unitario_kg).toLocaleString("es-BO", {
                    maximumFractionDigits: 6,
                  })} kg`}
              </p>
            </div>

            <div className="rounded-xl border border-emerald-200 bg-emerald-50 p-4">
              <p className="text-xs font-semibold text-emerald-800">
                {quantityUnit === "kg" ? "Peso total" : "Cantidad estimada"}
              </p>

              <p className="mt-1 text-xl font-bold text-emerald-950">
                {quantityUnit !== "kg"
                  ? `${Math.round(
                    Number(form.quantity) /
                    Number(weights.peso_unitario_kg)
                  ).toLocaleString("es-BO")} ${form.productType === "bobina" ? "rollos" : "unidades"
                  }`
                  : `${Number(weights.peso_total_kg).toLocaleString("es-BO", {
                    maximumFractionDigits: 3,
                  })} kg`}
              </p>
            </div>
          </div>
        )}

        {!form.quantity.trim() && (
          <p className="text-xs text-slate-500">Introduce una cantidad para calcular el peso. El cálculo requiere categoría, material, espesor y dimensiones válidas.</p>
        )}
      </div>
    );
    return <div className="space-y-5">
      <div className="rounded-xl border border-blue-200 bg-white-50 p-4">
        <p className="mb-1 text-xs font-semibold text-green-700">

        </p>
        <p className="text-lg font-bold text-slate-800">
          {nombreGenerado || "Completa las características para generar el nombre"}
        </p>
        <p className="mt-1 text-xs text-slate-500">
          Se actualizará automáticamente según las dimensiones y características ingresadas.
        </p>
      </div>
      {/* Observaciones en una sección independiente */}
      <div className="border-t border-slate-200 pt-5">
        <h3 className="mb-2 text-sm font-bold text-slate-800">
          Observaciones adicionales
        </h3>

        <p className="mb-3 text-xs text-slate-500">
          Añade detalles técnicos, acabados u otras indicaciones del producto.
        </p>

        <textarea
          className={`${inputClass} min-h-28 resize-y`}
          rows={4}
          value={form.notes}
          onChange={e => set("notes", e.target.value)}
          placeholder="Escribe aquí las observaciones adicionales..."
        />
      </div>
      {/* Resumen sin contenedor exterior */}
      <div>
        <h3 className="mb-3 text-sm font-bold text-slate-800">
          Resumen de especificaciones
        </h3>

        <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
          {[
            {
              label: "Material",
              value: form.material || "No definido",
            },
            {
              label: "Color",
              value: form.color || "No definido",
            },

            ...(form.productType === "bolsa"
              ? [
                {
                  label: "Ancho desdoblado",
                  value: form.widthFlat
                    ? `${form.widthFlat} cm`
                    : "No definido",
                },
                ...(bolsaDimensiones.hayFuelleAncho
                  ? [{
                    label: "Ancho doblado calculado",
                    value: bolsaDimensiones.anchoDoblado != null
                      ? `${bolsaDimensiones.anchoDoblado} cm`
                      : "Pendiente",
                  }]
                  : []),
                {
                  label: "Largo desdoblado",
                  value: form.foldLength
                    ? `${form.foldLength} cm`
                    : "No definido",
                },
                ...(bolsaDimensiones.hayFuelleLargo
                  ? [{
                    label: "Largo doblado calculado",
                    value: bolsaDimensiones.largoDoblado != null
                      ? `${bolsaDimensiones.largoDoblado} cm`
                      : "Pendiente",
                  }]
                  : []),
              ]
              : []),

            {
              label: "Espesor",
              value: form.micraje ? `${form.micraje} µm` : "No definido",
            },
            ...(form.productType === "bolsa"
              ? [
                {
                  label: "Fuelle izquierdo (bolsa)",
                  value: form.sideSymmetry === "ninguno"
                    ? "Sin fuelle"
                    : medidaFuelleLateral(form, "Izquierda") !== null
                      ? `${medidaFuelleLateral(form, "Izquierda")} cm`
                      : "Medida pendiente",
                },
                {
                  label: "Fuelle derecho (bolsa)",
                  value: form.sideSymmetry === "ninguno"
                    ? "Sin fuelle"
                    : medidaFuelleLateral(form, "Derecha") !== null
                      ? `${medidaFuelleLateral(form, "Derecha")} cm`
                      : "Medida pendiente",
                },
              ]
              : [
                {
                  label: "Fuelle izquierdo (bobina)",
                  value: form.bobinaSides.includes("Izquierda")
                    ? form.bobinaSideSymmetry === "simetrico"
                      ? form.bobinaCommonSideMeasure
                        ? `${form.bobinaCommonSideMeasure} cm`
                        : "Medida pendiente"
                      : form.bobinaSideMeasures.Izquierda
                        ? `${form.bobinaSideMeasures.Izquierda} cm`
                        : "Medida pendiente"
                    : "Sin fuelle",
                },
                {
                  label: "Fuelle derecho (bobina)",
                  value: form.bobinaSides.includes("Derecha")
                    ? form.bobinaSideSymmetry === "simetrico"
                      ? form.bobinaCommonSideMeasure
                        ? `${form.bobinaCommonSideMeasure} cm`
                        : "Medida pendiente"
                      : form.bobinaSideMeasures.Derecha
                        ? `${form.bobinaSideMeasures.Derecha} cm`
                        : "Medida pendiente"
                    : "Sin fuelle",
                },
                {
                  label: "Fuelle superior (bobina)",
                  value: form.bobinaLengthSides.includes("Superior")
                    ? form.bobinaLengthSideSymmetry === "simetrico"
                      ? form.bobinaCommonLengthSideMeasure ? `${form.bobinaCommonLengthSideMeasure} cm` : "Medida pendiente"
                      : form.bobinaLengthSideMeasures.Superior ? `${form.bobinaLengthSideMeasures.Superior} cm` : "Medida pendiente"
                    : "Sin fuelle",
                },
                {
                  label: "Fuelle inferior (bobina)",
                  value: form.bobinaLengthSides.includes("Inferior")
                    ? form.bobinaLengthSideSymmetry === "simetrico"
                      ? form.bobinaCommonLengthSideMeasure ? `${form.bobinaCommonLengthSideMeasure} cm` : "Medida pendiente"
                      : form.bobinaLengthSideMeasures.Inferior ? `${form.bobinaLengthSideMeasures.Inferior} cm` : "Medida pendiente"
                    : "Sin fuelle",
                },
              ]),
            ...(form.productType === "bolsa"
              ? [{
                label: "Troquel",
                value:
                  troqueles.find(t => t.value === form.troquel)?.label ??
                  form.troquel,
              }]
              : []),
            {
              label: "Capas",
              value: form.layers || "No definido",
            },
            {
              label: "Impresión",
              value: form.impression ? "Con impresión" : "Sin impresión",
            },
            {
              label: "Estado",
              value: "No homologado",
            },
          ].map(item => (
            <div
              key={item.label}
              className="min-w-0 rounded-xl border border-slate-200 bg-white p-4 transition-colors hover:border-blue-200"
            >
              <p className="mb-2 text-xs font-semibold text-slate-500">
                {item.label}
              </p>

              <p className="break-words text-lg font-bold text-slate-800">
                {item.value}
              </p>
            </div>
          ))}
        </div>
      </div>



    </div>
  };

  // Estructura compartida del modal: encabezado, navegación, panel de viabilidad y acciones.
  return <div className="tema-productos fixed inset-0 z-[60] flex items-center justify-center bg-slate-950/55 p-2 sm:p-4">
    <div className="flex max-h-[96vh] w-full max-w-6xl flex-col overflow-hidden rounded-2xl bg-white shadow-2xl">
      <header className="flex items-center justify-between border-b border-slate-200 px-5 py-4"><h2 className="text-base font-bold text-slate-800 sm:text-lg">{producto ? `Editar producto · ${producto.codigo}` : plantilla ? `Producto nuevo a partir de ${plantilla.codigo}` : "Producto comercial nuevo"} · {steps[step]}</h2><button type="button" onClick={onClose} aria-label="Cerrar" className="rounded-lg p-2 text-slate-400 hover:bg-slate-100"><X className="h-5 w-5" /></button></header>
      <div className="flex-1 overflow-y-auto p-4 sm:p-5">
        {base && cargandoDetalle && <div className="mb-4 rounded-lg border border-blue-100 bg-blue-50 p-3 text-sm text-blue-800" role="status">Cargando datos y relaciones actuales del producto…</div>}
        {error && (
          <div
            role="alert"
            className="mb-4 flex items-center gap-2 rounded-lg border border-red-200 bg-red-50 p-3 text-sm font-medium text-red-700"
          >
            <AlertCircle className="h-5 w-5 shrink-0" />
            <span>{error}</span>
          </div>
        )}
        <nav className="mb-5 flex gap-2 overflow-x-auto pb-1">{steps.map((name, i) => <button type="button" key={name}
          onClick={() => {
            setError("");

            // Permitir regresar sin validar.
            if (i <= step) {
              setStep(i);
              return;
            }

            // Validar los pasos que se quieren dejar atrás.
            for (let currentStep = step; currentStep < i; currentStep++) {
              const validationError = validateStep(currentStep);

              if (validationError) {
                setError(validationError);
                return;
              }
            }

            setStep(i);
          }}
          className={`shrink-0 rounded-full border px-3 py-2 text-[11px] font-bold ${i === step ? "border-blue-600 bg-blue-50 text-blue-700" : i < step ? "border-emerald-200 bg-emerald-50 text-emerald-700" : "border-slate-200 bg-slate-100 text-slate-500"}`}>{i < step && <Check className="mr-1 inline h-3 w-3" />}{i + 1}. {name}</button>)}</nav>
        <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_285px]"><div className="min-h-[330px] rounded-xl border border-slate-200 bg-white p-4 sm:p-5">{stepBody()}</div><aside className="rounded-xl border border-slate-200 bg-slate-50 p-3"><ViabilidadPreviaPanel resultado={evaluatedKey === payloadKey ? feasibility : null} cargando={checking || (isReadyForFeasibility && evaluatedKey !== payloadKey)} error={evaluatedKey === payloadKey ? feasibilityError : null} /></aside></div>
      </div>
      <footer className="flex flex-col-reverse gap-2 border-t border-slate-200 px-4 py-3 sm:flex-row sm:justify-end">
        <button type="button" onClick={onClose} disabled={create.isPending || update.isPending} className="rounded-lg border border-slate-200 px-4 py-2 text-sm font-semibold text-slate-700">Cancelar</button>
        {step > 0 && <button type="button" onClick={() => { setStep(v => v - 1); setError(""); }} className="inline-flex items-center justify-center gap-1 rounded-lg border border-slate-200 px-4 py-2 text-sm font-semibold"><ChevronLeft className="h-4 w-4" />Atrás</button>}
        {producto ? (
          <button type="button" disabled={create.isPending || update.isPending || cargandoDetalle} onClick={save} className="inline-flex items-center justify-center gap-2 rounded-lg bg-emerald-600 px-4 py-2 text-sm font-bold text-white disabled:opacity-60">
            {update.isPending ? <LoaderCircle className="h-4 w-4 animate-spin" /> : null}
            {update.isPending ? "Guardando…" : "Guardar cambios"}
          </button>
        ) : step < steps.length - 1 ? (
          <button type="button" onClick={advance} className="inline-flex items-center justify-center gap-1 rounded-lg bg-blue-600 px-4 py-2 text-sm font-bold text-white hover:bg-blue-700">Siguiente<ChevronRight className="h-4 w-4" /></button>
        ) : (
          <button type="button" disabled={create.isPending} onClick={save} className="inline-flex items-center justify-center gap-2 rounded-lg bg-emerald-600 px-4 py-2 text-sm font-bold text-white disabled:opacity-60">
            {create.isPending ? <LoaderCircle className="h-4 w-4 animate-spin" /> : null}
            {create.isPending ? "Guardando…" : "Guardar producto y añadir"}
          </button>
        )}
      </footer>
    </div>
    {modo === "solicitud_comercial" && (
      <MaterialCotizadorModal
        open={materialModalOpen}
        material={null}
        onClose={() => setMaterialModalOpen(false)}
        onSuccess={(nuevoMaterial) => {
          setForm((current) => ({
            ...current,
            materialCotizadorId: String(nuevoMaterial.id),
            material: nuevoMaterial.tipo_material || "",
            color: nuevoMaterial.nombre,
          }));
          setMaterialSearch(nuevoMaterial.nombre);
          setMaterialSelectorOpen(false);
        }}
      />
    )}
  </div>;
}
