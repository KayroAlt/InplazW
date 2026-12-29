/** Comprobante en media hoja carta, con lugar para las dos firmas. */
import { jsPDF } from "jspdf";

import { latin1 } from "../programacion/programacion-pdf";
import { datosComprobante } from "./comprobante.model";
import type { Comprobante } from "./wip.types";

const ANCHO = 215.9;
const ALTO = 139.7;
const M = 13;
const UTIL = ANCHO - M * 2;

export function pdfComprobante(e: Comprobante): jsPDF {
  const c = datosComprobante(e);
  const doc = new jsPDF({ orientation: "landscape", unit: "mm", format: [ALTO, ANCHO] });
  doc.setProperties({ title: `${c.numero} ${e.orden_produccion.numero}` });
  doc.setTextColor(17, 24, 39);
  doc.setDrawColor(17, 24, 39);
  const letra = (size: number, negrita = false) => { doc.setFont("helvetica", negrita ? "bold" : "normal"); doc.setFontSize(size); };
  /** Escribe en un ancho; si no cabe, baja la letra y al final corta. */
  const texto = (valor: string, x: number, y: number, size: number, o: { negrita?: boolean; ancho?: number; derecha?: boolean; lineas?: number } = {}) => {
    const limpio = latin1(valor);
    const ancho = o.ancho ?? UTIL;
    const maximo = o.lineas ?? 1;
    let medida = size;
    letra(medida, o.negrita);
    let lineas = doc.splitTextToSize(limpio, ancho) as string[];
    while (lineas.length > maximo && medida > 8) {
      medida -= 0.5;
      letra(medida, o.negrita);
      lineas = doc.splitTextToSize(limpio, ancho) as string[];
    }
    doc.text(lineas.slice(0, maximo), x, y, { align: o.derecha ? "right" : "left" });
  };

  texto("INPLAZ", M, 17, 16, { negrita: true });
  texto(c.titulo, M, 23, 11);
  texto(c.numero, ANCHO - M, 17, 16, { negrita: true, derecha: true });
  texto(c.estado.texto, ANCHO - M, 23, 11, { derecha: true });
  doc.setLineWidth(0.5);
  doc.line(M, 27, ANCHO - M, 27);

  // Helvetica no tiene la flecha: se dibuja.
  texto(c.origen, M, 37, 18, { negrita: true, ancho: 62 });
  letra(18, true);
  const x = M + Math.min(doc.getTextWidth(latin1(c.origen)), 62) + 4;
  doc.setLineWidth(0.7);
  doc.line(x, 35, x + 8, 35);
  doc.setFillColor(17, 24, 39);
  doc.triangle(x + 7, 33.3, x + 7, 36.7, x + 11, 35, "F");
  texto(c.destino, x + 15, 37, 18, { negrita: true, ancho: 62 });
  texto(c.sigue, M, 44, 11);

  // Una NEPA lleva dos filas de tres datos; un traspaso, una de cuatro.
  const anchos = e.es_nepa ? [44, 92, UTIL - 136] : [28, 82, 30, UTIL - 140];
  c.datos.forEach(([nombre, valor], i) => {
    const lugar = i % anchos.length;
    const columna = M + anchos.slice(0, lugar).reduce((s, a) => s + a, 0);
    const y = e.es_nepa ? 45 + Math.floor(i / anchos.length) * 12 : 53;
    texto(nombre, columna, y, 9);
    texto(valor, columna, y + 5.5, 12, { negrita: true, ancho: anchos[lugar] - 4, lineas: e.es_nepa ? 1 : 2 });
  });

  doc.setLineWidth(0.25);
  const parte = UTIL / c.pesos.length;
  doc.rect(M, 68, UTIL, 18);
  c.pesos.forEach(([nombre, valor], i) => {
    if (i) doc.line(M + parte * i, 68, M + parte * i, 86);
    texto(nombre, M + parte * i + 4, 73.5, 9);
    texto(valor, M + parte * i + 4, 82, 17, { negrita: true, ancho: parte - 8 });
  });
  const notas = [c.motivo, c.aclaracion, c.observaciones && `Nota: ${c.observaciones}`].filter(Boolean).join(". ");
  if (c.bobinas) texto(c.bobinas, M, 92, 11, { negrita: true, lineas: 2 });
  if (notas) texto(notas, M, c.bobinas ? 102 : 93, c.bobinas ? 10 : 11, { lineas: 2 });

  const firma = (UTIL - 12) / 2;
  c.personas.forEach((p, i) => {
    const inicio = M + i * (firma + 12);
    doc.line(inicio, 116, inicio + firma, 116);
    texto(p.nombre, inicio, 121.5, 12, { negrita: true, ancho: firma });
    texto([p.papel, p.fecha].filter(Boolean).join(" · "), inicio, 126.5, 9.5, { ancho: firma });
  });
  return doc;
}

/** Se abre en otra pestaña, desde donde se imprime o se guarda. Si el navegador no deja, se descarga. */
export function imprimirComprobante(e: Comprobante) {
  const doc = pdfComprobante(e);
  const url = URL.createObjectURL(doc.output("blob"));
  if (!window.open(url, "_blank")) doc.save(`${e.numero}.pdf`);
  window.setTimeout(() => URL.revokeObjectURL(url), 60_000);
}
