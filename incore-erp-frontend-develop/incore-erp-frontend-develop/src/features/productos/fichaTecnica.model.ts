import { versionActual } from "./productos.model";
import type { ProductoComercialDetalle } from "./productos.types";

/** `null` se imprime como casilla gris, igual que en el formato en papel. */
export type FilaFicha = [etiqueta: string, valor: string | null];

export interface DatosFicha {
  nombre: string;
  control: string;
  version: string;
  descripcion: string;
  secciones: Array<{ titulo: string; filas: FilaFicha[] }>;
  general: FilaFicha[];
  almacenamiento: Array<[titulo: string, texto: string]>;
  usos: string[];
  ventajas: string[];
}

const TROQUELES: Record<string, string> = {
  plana: "Tipo bolsa", boutique: "Tipo boutique", boutique_reforzada: "Tipo boutique reforzada", camiseta: "Tipo camiseta",
  solapa: "Solapa", adhesiva: "Cinta adhesiva", cierre_facil: "Cinta cierre fácil", sello_doble_fondo: "Sello doble fondo",
  sobre: "Tipo sobre", manga: "Manga", asa: "Con asa",
};
const PESTANAS: Record<string, string> = {
  sin_pestana: "sin pestaña", inferior: "con pestaña", superior: "con pestaña superior", ambas: "con pestaña superior e inferior",
};

const mayusculas = (texto: string | null | undefined) => texto?.trim().toLocaleUpperCase("es") || null;
const capital = (texto: string | null | undefined) => {
  const limpio = texto?.replace(/_/g, " ").trim();
  return limpio ? limpio.charAt(0).toLocaleUpperCase("es") + limpio.slice(1) : null;
};

/** «35.00» → «35 cm». Cero o vacío es una medida que no se registró. */
const medida = (valor: unknown, unidad: string) => (Number(valor) > 0 ? `${Number(valor).toLocaleString("es-BO", { useGrouping: false })} ${unidad}` : null);

type Fuelles = Partial<Record<"fuelle_izquierdo" | "fuelle_derecho" | "fuelle_superior" | "fuelle_inferior", unknown>>;

export function textoFuelles(f: Fuelles): string | null {
  const izquierdo = medida(f.fuelle_izquierdo, "cm");
  const derecho = medida(f.fuelle_derecho, "cm");
  const superior = medida(f.fuelle_superior, "cm");
  const inferior = medida(f.fuelle_inferior, "cm");
  return [
    ...(izquierdo && izquierdo === derecho
      ? [`${izquierdo} a cada lado`]
      : [izquierdo && `${izquierdo} lado izquierdo`, derecho && `${derecho} lado derecho`]),
    superior && `${superior} parte superior`,
    inferior && `${inferior} parte inferior`,
  ].filter(Boolean).join(", ") || null;
}

export function datosFicha(producto: ProductoComercialDetalle, categoria: string): DatosFicha {
  const version = [...producto.versiones].sort((a, b) => b.numero_version - a.numero_version)[0];
  const actual = versionActual(producto, categoria);
  const bolsa = version?.especificacion_bolsa;
  const bobina = version?.especificacion_bobina;
  const ficha = producto.ficha_tecnica;
  const empaque = producto.presentacion;
  const base = mayusculas(ficha?.contenido_base) ?? (bolsa ? "BOLSA" : bobina ? "ROLLO" : null);
  const cantidad = (valor: number | undefined, unidad: string) => (valor ? `${valor} ${unidad}` : null);
  const impreso = Boolean(version?.impresion);

  const dimensiones: FilaFicha[] = bobina
    ? [
        ["ANCHO (DOBLADO)", medida(bobina.ancho_doblado, "cm")],
        ["ANCHO (DESDOBLADO)", medida(bobina.ancho, "cm")],
        ["LONGITUD", medida(bobina.longitud, "metros")],
        ["DIÁMETRO", medida(bobina.diametro, "cm")],
        ["TIPO DE NÚCLEO", capital(bobina.tipo_nucleo)],
      ]
    : [
        ["ANCHO (DOBLADO)", medida(bolsa?.ancho_doblado, "cm")],
        ["ANCHO (DESDOBLADO)", medida(bolsa?.ancho_desdoblado, "cm")],
        ["LARGO (DOBLADO)", medida(bolsa?.largo_doblado, "cm")],
        ["LARGO (DESDOBLADO)", medida(bolsa?.largo_desdoblado, "cm")],
      ];

  return {
    nombre: producto.nombre,
    control: producto.numero_homologacion || "PENDIENTE",
    version: actual ? `${actual.version_numero}.0` : "—",
    descripcion: producto.descripcion,
    secciones: [
      {
        titulo: "DEL MATERIAL",
        filas: [
          ["MATERIAL", mayusculas(version?.material)],
          ["COLOR", mayusculas(version?.color_bolsa)],
          ["APTO PARA CONTACTO DIRECTO CON ALIMENTOS", version ? (version.apto_alimento ? "Sí" : "No") : null],
        ],
      },
      {
        titulo: "DIMENSIONES Y PRESENTACIÓN",
        filas: [
          ["PRESENTACIÓN", capital(ficha?.presentacion.toLocaleLowerCase("es"))],
          ...dimensiones,
          ["ESPESOR (MICRONAJE)", medida(version?.micraje, "micras")],
          ["SUBCATEGORÍA", mayusculas(producto.subcategoria_nombre)],
          ...(bolsa
            ? ([
                ["TIPO DE SELLO", bolsa.tipo_sello ? [capital(bolsa.tipo_sello), PESTANAS[bolsa.pestana ?? ""]].filter(Boolean).join(" ") : null],
              ] as FilaFicha[])
            : []),
          ["DETALLES DE FUELLE/PLIEGUE", textoFuelles(bolsa ?? bobina ?? {})],
          ...(bolsa ? ([["TIPO DE TROQUEL", TROQUELES[bolsa.tipo_troquel] ?? capital(bolsa.tipo_troquel)]] as FilaFicha[]) : []),
        ],
      },
      {
        titulo: "DISEÑO DE IMPRESIÓN Y ESTRUCTURA DE CAPAS",
        filas: [
          ["TIPO IMPRESIÓN", impreso ? capital(version?.tipo_impresion_cara_a || version?.tipo_impresion) : version ? "Sin impresión" : null],
          ["DISEÑO DE IMPRESIÓN", impreso ? mayusculas(ficha?.diseno_impresion || version?.color_impresion.join(", ")) : null],
          ["DIMENSIONES DE ÁREA DE IMPRESIÓN", impreso ? ficha?.area_impresion || null : null],
          ["DISEÑO DE CARA FRONTAL", impreso ? mayusculas(version?.denominacion_arte_cara_a) : null],
          ["DISEÑO DE CARA POSTERIOR", impreso ? mayusculas(version?.denominacion_arte_cara_b) : null],
          ["ESTRUCTURA DE CAPAS Y LAMINADO", mayusculas([version?.capas, version?.laminado].filter(Boolean).join(" · "))],
        ],
      },
      {
        titulo: "UNIDADES DE EMPAQUETADO",
        filas: [
          ["CONTENIDO DE UNIDAD BASE", base],
          ["CONTENIDO UNIDADES POR PAQUETE", cantidad(empaque?.unidades_por_fajo, "unidades")],
          ["CONTENIDO POR JABA", cantidad(empaque?.paquetes_por_jaba, "paquetes")],
          ["CONTENIDO POR BULTO", cantidad(empaque?.jabas_por_bulto, "jabas") ?? cantidad(empaque?.fajos_por_bulto, "paquetes")],
        ],
      },
    ],
    general: [
      ["MARCA", mayusculas(ficha?.marca) ?? "INPLAZ SRL"],
      ["PAÍS DE ORIGEN", mayusculas(producto.pais_origen) ?? "BOLIVIA"],
      ["ÁREA COBERTURA", mayusculas(ficha?.area_cobertura)],
      ["CATEGORÍA", mayusculas(categoria)],
      ["PRESENTACIÓN", base],
    ],
    // Sin texto propio se usa el estándar de INPLAZ, igual en casi todas las fichas.
    almacenamiento: [
      ["PROTECCIÓN UV", ficha?.proteccion_uv || "La exposición prolongada a la radiación solar directa debilita las cadenas poliméricas, volviendo el material quebradizo y reduciendo su vida útil."],
      ["CONTROL DE TEMPERATURA", ficha?.temperatura || "Mantener en un ambiente fresco y seco, alejado de fuentes de calor directo."],
      ["APILAMIENTO MÁXIMO", ficha?.apilamiento || `No apilar más de 10 niveles para evitar ${bobina ? "la deformación del tubo de cartón" : "caída de estiba"}.`],
      ["DAÑOS MECÁNICOS", ficha?.danos_mecanicos || "Evitar el contacto con objetos punzocortantes o herramientas con bordes filosos."],
      ["LIMPIEZA", ficha?.limpieza || "Mantener el área libre de aceites, solventes o químicos corrosivos que puedan reaccionar con el producto."],
    ],
    usos: ficha?.usos ?? [],
    ventajas: ficha?.ventajas ?? [],
  };
}
