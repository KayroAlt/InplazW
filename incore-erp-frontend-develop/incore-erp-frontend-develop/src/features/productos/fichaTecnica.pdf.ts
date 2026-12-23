import { jsPDF } from "jspdf";

import type { DatosFicha } from "./fichaTecnica.model";

type Color = [number, number, number];
const AZUL: Color = [18, 33, 87];
const GRIS: Color = [217, 217, 217];
const NEGRO: Color = [20, 20, 20];
const SUAVE: Color = [120, 120, 120];
const BLANCO: Color = [255, 255, 255];
const VERDE: Color = [122, 193, 40];

const IZQ = { x: 8, ancho: 130, etiqueta: 71 };
const DER = { x: 144, ancho: 58, etiqueta: 27 };
const INICIO = 90;
const PIE = 276;

/** Ficha en una sola hoja A4: si el contenido es largo, se reduce la letra hasta que entra. */
export function crearFichaPDF(datos: DatosFicha, foto?: string | null): jsPDF {
  for (let escala = 1.05; ; escala -= 0.05) {
    const doc = new jsPDF("p", "mm", "a4");
    if (dibujar(doc, datos, escala, foto) <= PIE - 2 || escala < 0.55) return doc;
  }
}

function dibujar(doc: jsPDF, datos: DatosFicha, k: number, foto?: string | null): number {
  const fuente = (tamano: number, negrita = false, color: Color = NEGRO) => {
    doc.setFont("helvetica", negrita ? "bold" : "normal");
    doc.setFontSize(tamano);
    doc.setTextColor(...color);
  };
  const caja = (x: number, y: number, ancho: number, alto: number, color: Color) => {
    doc.setFillColor(...color);
    doc.rect(x, y, ancho, alto, "F");
  };
  const partir = (texto: string, ancho: number) => doc.splitTextToSize(texto, ancho) as string[];
  /** Texto centrado en una caja; baja la letra hasta que entra. */
  const ajustado = (texto: string, x: number, y: number, ancho: number, alto: number, maximo: number, negrita: boolean) => {
    for (let tamano = maximo; ; tamano -= 0.5) {
      fuente(tamano, negrita);
      const lineas = partir(texto, ancho);
      const linea = tamano * 0.41;
      const palabraEntera = texto.split(/\s+/).every(p => doc.getTextWidth(p) <= ancho);
      if ((lineas.length * linea <= alto && palabraEntera) || tamano <= 5) {
        doc.text(lineas, x + ancho / 2, y + (alto - lineas.length * linea) / 2 + linea * 0.78, { align: "center", lineHeightFactor: 1.16 });
        return;
      }
    }
  };
  const titulo = (texto: string, x: number, y: number, ancho: number) => {
    caja(x, y, ancho, 7 * k, GRIS);
    fuente(9 * k, true);
    fuente(9 * k * Math.min(1, (ancho - 3) / doc.getTextWidth(texto)), true);
    doc.text(texto, x + ancho / 2, y + 4.7 * k, { align: "center" });
    return y + 7 * k;
  };

  // Encabezado
  caja(0, 0, 210, 11, AZUL);
  fuente(17, true, BLANCO);
  doc.text("FICHA TÉCNICA", 105, 8, { align: "center" });
  caja(0, 11.6, 45, 31, AZUL);
  caja(45, 11.6, 165, 31, GRIS);
  logo(doc, 8, 20);
  ajustado(datos.nombre, 49, 13, 87, 28, 15, true);
  fuente(7, true);
  doc.text("CODIGO DE CONTROL", 163, 15.5, { align: "center" });
  doc.text("VERSIÓN", 194, 15.5, { align: "center" });
  ajustado(datos.control, 144, 16.5, 39, 9, 20, true);
  ajustado(datos.version, 186, 16.5, 16, 9, 14, true);

  // Foto del producto
  doc.setFillColor(...BLANCO);
  doc.setDrawColor(0, 0, 0);
  doc.setLineWidth(0.7);
  doc.rect(DER.x, 27, DER.ancho, 59, "FD");
  if (foto) {
    const { width, height } = doc.getImageProperties(foto);
    const reduccion = Math.min((DER.ancho - 1.4) / width, (59 - 1.4) / height);
    const [ancho, alto] = [width * reduccion, height * reduccion];
    doc.addImage(foto, "JPEG", DER.x + (DER.ancho - ancho) / 2, 27 + (59 - alto) / 2, ancho, alto, "foto");
  } else {
    fuente(8, false, SUAVE);
    doc.text("Imagen pendiente", DER.x + DER.ancho / 2, 57.5, { align: "center" });
  }

  // Descripción
  caja(IZQ.x, 47, 62, 7, GRIS);
  fuente(9, true);
  doc.text("DESCRIPCIÓN", IZQ.x + 31, 51.7, { align: "center" });
  for (let tamano = 9; ; tamano -= 0.5) {
    fuente(tamano);
    const lineas = partir(datos.descripcion || "Sin descripción registrada.", IZQ.ancho);
    if (lineas.length * tamano * 0.41 <= 30 || tamano <= 5) {
      doc.text(lineas, IZQ.x, 59.5, { lineHeightFactor: 1.16 });
      break;
    }
  }

  // Columna izquierda
  const linea = 3.1 * k;
  let y = titulo("ESPECIFICACIONES TÉCNICAS", IZQ.x, INICIO, IZQ.ancho) + 1.5 * k;
  const xValor = IZQ.x + IZQ.etiqueta;
  const anchoValor = IZQ.ancho - IZQ.etiqueta;
  for (const seccion of datos.secciones) {
    fuente(8 * k, true);
    doc.text(seccion.titulo, IZQ.x + IZQ.ancho / 2, y + 3.4 * k, { align: "center" });
    y += 4.8 * k;
    doc.setDrawColor(0, 0, 0);
    doc.setLineWidth(0.35);
    doc.line(IZQ.x, y, IZQ.x + IZQ.ancho, y);
    for (const [etiqueta, valor] of seccion.filas) {
      fuente(7.5 * k);
      const lineas = valor ? partir(valor, anchoValor - 3) : [];
      const alto = Math.max(1, lineas.length) * linea + 1.7 * k;
      if (!valor) caja(xValor, y + 0.1, anchoValor, alto - 0.2, GRIS);
      fuente(7.2 * k, true);
      doc.text(etiqueta, IZQ.x + 1, y + alto / 2 + 0.95 * k);
      fuente(7.5 * k);
      if (valor) doc.text(lineas, xValor + anchoValor / 2, y + 0.85 * k + linea * 0.78, { align: "center", lineHeightFactor: 1.17 });
      y += alto;
      doc.setDrawColor(210, 210, 210);
      doc.setLineWidth(0.1);
      doc.line(IZQ.x, y, IZQ.x + IZQ.ancho, y);
    }
    y += 2.2 * k;
  }
  fuente(6.8 * k, false, SUAVE);
  const avisos = [
    "Mantener fuera del alcance de los niños por riesgos de asfixia.",
    ...partir("El fabricante no se responsabiliza por usos diferentes a los recomendados o información propia del producto, ni por su uso o manipulación inadecuada.", IZQ.ancho - 4),
  ];
  doc.text(avisos, IZQ.x + 1, y + 3 * k, { lineHeightFactor: 1.17 });
  const finIzquierda = y + avisos.length * 2.9 * k + 1;

  // Columna derecha
  y = titulo("INFORMACIÓN GENERAL", DER.x, INICIO, DER.ancho) + 1.5 * k;
  for (const [etiqueta, valor] of datos.general) {
    fuente(7 * k);
    const lineas = partir(valor ?? "", DER.ancho - DER.etiqueta - 2);
    const alto = lineas.length * linea + 1.5 * k;
    if (!valor) caja(DER.x + DER.etiqueta, y + 0.1, DER.ancho - DER.etiqueta, alto - 0.2, GRIS);
    doc.text(lineas, DER.x + DER.etiqueta + (DER.ancho - DER.etiqueta) / 2, y + 0.75 * k + linea * 0.78, { align: "center", lineHeightFactor: 1.25 });
    fuente(6.8 * k, true);
    doc.text(etiqueta, DER.x + 0.5, y + alto / 2 + 0.9 * k);
    y += alto;
    doc.setDrawColor(210, 210, 210);
    doc.setLineWidth(0.1);
    doc.line(DER.x, y, DER.x + DER.ancho, y);
  }
  const parrafo = (texto: string) => {
    fuente(7 * k);
    const lineas = partir(texto, DER.ancho - 1);
    doc.text(lineas, DER.x + 0.5, y + linea * 0.85, { lineHeightFactor: 1.25 });
    y += lineas.length * linea + 1.2 * k;
  };
  y = titulo("CONDICIONES DE ALMACENAMIENTO", DER.x, y + 2.5 * k, DER.ancho) + 1.2 * k;
  for (const [nombre, texto] of datos.almacenamiento) {
    fuente(7 * k, true);
    doc.text(nombre, DER.x + DER.ancho / 2, y + linea * 0.85, { align: "center" });
    y += linea + 0.4 * k;
    parrafo(texto);
  }
  for (const [nombre, textos] of [["USOS RECOMENDADOS", datos.usos], ["VENTAJAS DEL PRODUCTO", datos.ventajas]] as const) {
    y = titulo(nombre, DER.x, y + 1.5 * k, DER.ancho) + 1.2 * k;
    if (textos.length) textos.forEach(parrafo);
    else {
      caja(DER.x, y, DER.ancho, 6 * k, GRIS);
      y += 7 * k;
    }
  }

  // Pie
  caja(0, PIE, 210, 297 - PIE, AZUL);
  fuente(9, true, BLANCO);
  doc.text("CASA MATRIZ", IZQ.x, PIE + 5.5);
  fuente(7.5, true, BLANCO);
  doc.text(["INPLAZ SRL (Industria Plastic Z)", "El Alto Z. Mercedario Av. Periférica N° 200", "77743260"], IZQ.x, PIE + 9.7, { lineHeightFactor: 1.45 });
  fuente(8, false, BLANCO);
  doc.textWithLink("www.inplasticz.com", 202 - doc.getTextWidth("www.inplasticz.com"), PIE + 5.5, { url: "https://www.inplasticz.com/" });
  doc.text("plaz.srl@gmail.com", 202, PIE + 9.7, { align: "right" });
  fuente(6.5, false, BLANCO);
  doc.text("R-09-03      V0.0", 202, PIE + 13.7, { align: "right" });
  doc.text("Vigente desde 14/01/2026", 202, PIE + 17.4, { align: "right" });

  return Math.max(finIzquierda, y);
}

/** Logotipo dibujado: el proyecto no tiene el archivo original. */
function logo(doc: jsPDF, x: number, y: number) {
  doc.setFillColor(...VERDE);
  doc.lines([[2.6, 0.2, 3.4, 2, 2.9, 4.2], [-2.6, -0.4, -3.6, -2, -2.9, -4.2]], x, y - 2.6, [1, 1], "F", true);
  doc.setFont("helvetica", "bold");
  doc.setFontSize(21);
  doc.setTextColor(...BLANCO);
  doc.text("INPLA", x + 1.6, y + 9);
  const fin = x + 1.6 + doc.getTextWidth("INPLA");
  doc.setTextColor(...VERDE);
  doc.text("Z", fin, y + 9);
  const derecha = fin + doc.getTextWidth("Z");
  doc.roundedRect(derecha - 21, y + 10.8, 21, 3.2, 1.6, 1.6, "F");
  doc.setFontSize(4.2);
  doc.setTextColor(...AZUL);
  doc.text("SOLUCIONES EN PLÁSTICO", derecha - 10.5, y + 12.95, { align: "center" });
}
