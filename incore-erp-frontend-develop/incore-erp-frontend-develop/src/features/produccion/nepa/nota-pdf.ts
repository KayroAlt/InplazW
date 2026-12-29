/** La nota NEPA en media hoja oficio, igual que el talonario: diez renglones, observaciones y tres firmas. */
import { jsPDF } from "jspdf";

import { kilos } from "../materiales/materiales.model";
import { latin1 } from "../programacion/programacion-pdf";
import { diaDe } from "../wip/wip.model";
import type { NotaNepa } from "../wip/wip.types";
import { MAXIMO_ID, textoDiferencia, totalUnidades } from "./nepa.model";

const ANCHO = 165;
const ALTO = 216;
const M = 10;
const DER = ANCHO - M;
const UTIL = DER - M;
const COLUMNAS: Array<[titulo: string, ancho: number]> = [["N°", 7], ["ID", 17], ["Detalle Material", 50], ["Unid.", 14], ["Kilos", 16], ["UFE", 11], ["Costo Unitario", 14], ["Costo Total", 16]];
const TABLA = 48;
const CABEZA = 9;
const FILA = 7.2;

export function pdfNota(n: NotaNepa): jsPDF {
  const doc = new jsPDF({ orientation: "portrait", unit: "mm", format: [ANCHO, ALTO] });
  doc.setProperties({ title: n.numero });
  doc.setTextColor(17, 24, 39);
  doc.setDrawColor(17, 24, 39);
  doc.setLineWidth(0.25);
  /** Escribe en un ancho; si no cabe, baja la letra y al final corta. Con `centro`, `y` es la mitad de la altura. */
  const texto = (valor: string, x: number, y: number, size: number, o: { negrita?: boolean; ancho?: number; align?: "left" | "center" | "right"; lineas?: number; centro?: boolean } = {}) => {
    const limpio = latin1(valor);
    const maximo = o.lineas ?? 1;
    let medida = size;
    let lineas: string[];
    doc.setFont("helvetica", o.negrita ? "bold" : "normal");
    do {
      doc.setFontSize(medida);
      lineas = doc.splitTextToSize(limpio, o.ancho ?? UTIL) as string[];
      medida -= 0.5;
    } while (lineas.length > maximo && medida >= (o.centro ? 5.5 : 6.5));
    lineas = lineas.slice(0, maximo);
    const alto = doc.getFontSize() / doc.internal.scaleFactor;
    const arriba = o.centro ? alto * (0.35 - ((lineas.length - 1) * doc.getLineHeightFactor()) / 2) : 0;
    doc.text(lineas, x, y + arriba, { align: o.align ?? "left" });
  };
  const punteada = (x1: number, x2: number, y: number) => {
    doc.setLineDashPattern([0.6, 0.8], 0);
    doc.line(x1, y, x2, y);
    doc.setLineDashPattern([], 0);
  };
  /** El color se pone cada vez: al escribir, jsPDF lo cambia por el del texto. */
  const gris = (x: number, y: number, ancho: number, alto: number) => {
    doc.setFillColor(230, 231, 232);
    doc.rect(x, y, ancho, alto, "F");
  };
  /** Título gris sobre un recuadro. */
  const recuadro = (titulo: string, x: number, y: number, ancho: number, alto: number, cabeza: number, align: "left" | "center" = "center", size = 8) => {
    gris(x, y, ancho, cabeza);
    doc.rect(x, y, ancho, cabeza);
    doc.rect(x, y, ancho, alto);
    texto(titulo, align === "center" ? x + ancho / 2 : x + 2, y + cabeza / 2 + size * 0.125, size, { negrita: true, align, ancho });
  };

  texto("INPLAZ SRL", M, 18, 17, { negrita: true });
  texto("SOLUCIONES EN PLÁSTICO", M, 22.5, 7);
  texto("NOTA DE ENTREGA", 80, 17, 15, { negrita: true, align: "center", ancho: 62 });
  texto("A ALMACENES", 80, 23.5, 15, { negrita: true, align: "center", ancho: 62 });
  doc.roundedRect(DER - 38, 10, 38, 13, 1, 1);
  texto("N° NEPA", DER - 19, 13.5, 7, { negrita: true, align: "center" });
  texto(n.numero, DER - 19, 20, 14, { negrita: true, align: "center", ancho: 36 });
  const [anio, mes, dia] = diaDe(new Date(n.entregada_en)).split("-");
  [["DÍA", dia], ["MES", mes], ["AÑO", anio]].forEach(([titulo, valor], i) => {
    recuadro(titulo, DER - 33 + i * 9.5, 25, 9.5, 10, 4, "center", 6.5);
    texto(valor, DER - 33 + i * 9.5 + 4.75, 33, 9, { align: "center" });
  });

  texto("Área de origen:", M, 43, 9.5, { negrita: true });
  texto(n.origen, M + 27, 43, 10, { ancho: 60 });
  punteada(M + 26, 97, 44);
  texto("Turno:", 99, 43, 9.5, { negrita: true });
  texto(n.turno, 112, 43, 10, { ancho: 40 });
  punteada(111, DER, 44);

  const inicio = (i: number) => M + COLUMNAS.slice(0, i).reduce((s, [, a]) => s + a, 0);
  const totales = TABLA + CABEZA + FILA * MAXIMO_ID;
  const fin = totales + FILA;
  gris(M, TABLA, UTIL, CABEZA);
  gris(M, totales, UTIL, FILA);
  COLUMNAS.forEach(([titulo, ancho], i) => {
    const doble = titulo.startsWith("Costo");
    texto(titulo, inicio(i) + ancho / 2, TABLA + (doble ? 4 : 5.5), 8, { negrita: true, align: "center", ancho: ancho - 1, lineas: doble ? 2 : 1 });
    // En los totales, las tres primeras columnas van juntas.
    if (i) doc.line(inicio(i), TABLA, inicio(i), i < 3 ? totales : fin);
  });
  const numero = (valor: number | string | null | undefined, columna: number, y: number, negrita = false) => {
    if (valor != null) texto(kilos(valor), inicio(columna + 1) - 1.2, y, 9, { negrita, align: "right", ancho: COLUMNAS[columna][1] - 2 });
  };
  for (let i = 0; i < MAXIMO_ID; i++) {
    const arriba = TABLA + CABEZA + FILA * i;
    const y = arriba + 4.8;
    doc.line(M, arriba, DER, arriba);
    texto(String(i + 1), M + 3.5, y, 8, { negrita: true, align: "center" });
    const l = n.lineas[i];
    if (!l) continue;
    texto(l.orden_produccion.numero, inicio(1) + 1.2, y, 9, { ancho: COLUMNAS[1][1] - 2 });
    texto(l.producto || "Producto", inicio(2) + 1.2, arriba + FILA / 2, 7.5, { ancho: COLUMNAS[2][1] - 2, lineas: 2, centro: true });
    numero(l.unidades, 3, y);
    numero(l.kg, 4, y);
    numero(l.bultos, 5, y);
  }
  doc.line(M, totales, DER, totales);
  doc.rect(M, TABLA, UTIL, fin - TABLA);
  texto("TOTALES", inicio(3) - 2, totales + 4.8, 9, { negrita: true, align: "right" });
  numero(totalUnidades(n), 3, totales + 4.8, true);
  numero(n.kg, 4, totales + 4.8, true);
  numero(n.bultos, 5, totales + 4.8, true);

  const observaciones = [
    n.observaciones, n.calidad_por && `Visto bueno de Calidad: ${n.calidad_por}`, n.estado === "devuelta" && `Almacenes no la recibió: ${n.motivo}`, ...n.lineas.map(textoDiferencia),
  ].filter(Boolean).join("\n");
  recuadro("OBSERVACIONES", M, fin + 2, UTIL, 30, 6, "left", 8.5);
  texto(observaciones, M + 2, fin + 12.5, 9, { ancho: UTIL - 4, lineas: 5 });

  const autorizo = n.estado === "devuelta" ? "" : n.cerrada_por;
  const parte = UTIL / 3;
  [["ENTREGUÉ", n.entregada_por], ["RECIBÍ", n.recibio], ["AUTORIZACIÓN", autorizo]].forEach(([titulo, nombre], i) => {
    const x = M + parte * i;
    recuadro(titulo, x, fin + 34, parte, 32, 6, "center", 8.5);
    punteada(x + 4, x + parte - 4, fin + 53);
    texto(nombre, x + parte / 2, fin + 57.5, 9, { negrita: true, align: "center", ancho: parte - 6 });
    texto("Nombre / Firma", x + parte / 2, fin + 62.5, 8, { align: "center" });
  });
  return doc;
}
