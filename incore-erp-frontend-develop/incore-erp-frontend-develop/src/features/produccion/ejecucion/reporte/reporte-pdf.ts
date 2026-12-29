/** Reporte de producción en hoja carta: una sola hoja en un ID normal, y las que hagan falta si es largo. */
import { jsPDF } from "jspdf";

import { fmt, num } from "../../programacion/programacion.model";
import { latin1, nombreArchivo } from "../../programacion/programacion-pdf";
import { fechaCompleta } from "../../wip/wip.model";
import { nombreProducto } from "../ejecucion.model";
import {
  calidad, dia, kg, momento, nombreBultos, observaciones, parada, sinCuadre, terminado, textoTipos, TITULO_DESPERDICIO, totalBultos, trabajo,
} from "./reporte.model";
import type { ReporteId } from "./reporte.types";

const ANCHO = 215.9;
const ALTO = 279.4;
const M = 13;
const UTIL = ANCHO - M * 2;
const PIE = 7;
const FIRMAS = 18;
const FILA = 4.2;
const TINTA = 17;

interface Columna {
  titulo: string;
  ancho: number;
  derecha?: boolean;
}

class Hoja {
  y = M;
  doc = new jsPDF({ unit: "mm", format: "letter" });

  constructor() {
    this.doc.setTextColor(TINTA);
    this.doc.setDrawColor(TINTA);
  }

  letra(size: number, negrita = false) {
    this.doc.setFont("helvetica", negrita ? "bold" : "normal");
    this.doc.setFontSize(size);
  }

  /** Si no cabe en el ancho baja la letra y, al final, corta. */
  texto(valor: string, x: number, y: number, size: number, o: { negrita?: boolean; ancho?: number; align?: "right" | "center" } = {}) {
    let limpio = latin1(valor);
    const ancho = o.ancho ?? UTIL;
    let medida = size;
    this.letra(medida, o.negrita);
    while (this.doc.getTextWidth(limpio) > ancho && medida > 6.5) {
      medida -= 0.25;
      this.letra(medida, o.negrita);
    }
    if (this.doc.getTextWidth(limpio) > ancho) {
      while (limpio && this.doc.getTextWidth(`${limpio}...`) > ancho) limpio = limpio.slice(0, -1);
      limpio = `${limpio.trimEnd()}...`;
    }
    this.doc.text(limpio, x, y, { align: o.align ?? "left" });
  }

  linea(y: number, grosor: number, gris = TINTA) {
    this.doc.setLineWidth(grosor);
    this.doc.setDrawColor(gris);
    this.doc.line(M, y, ANCHO - M, y);
    this.doc.setDrawColor(TINTA);
  }

  /** Pasa de hoja si no entra; devuelve true si pasó. */
  espacio(alto: number): boolean {
    if (this.y + alto <= ALTO - M - PIE) return false;
    this.doc.addPage();
    this.y = M;
    return true;
  }

  titulo(valor: string) {
    this.y += 2.5;
    this.texto(valor, M, this.y + 3.5, 10.5, { negrita: true });
    this.y += 5;
  }

  tabla(titulo: string, columnas: Columna[], filas: string[][], total?: string[]) {
    // El título nunca queda solo al final de la hoja.
    this.espacio(8 + FILA * 3);
    this.titulo(titulo);
    const fila = (celdas: string[], negrita: boolean) => {
      let x = M;
      celdas.forEach((celda, i) => {
        const { ancho, derecha } = columnas[i];
        this.texto(celda, derecha ? x + ancho - 1 : x + 1, this.y + 3, 8.5, { negrita: negrita || i === 0, ancho: ancho - 2, align: derecha ? "right" : undefined });
        x += ancho;
      });
      this.y += FILA;
    };
    const cabecera = () => { fila(columnas.map(c => c.titulo), true); this.linea(this.y, 0.35); };
    cabecera();
    for (const celdas of filas) {
      if (this.espacio(FILA)) cabecera();
      fila(celdas, false);
      this.linea(this.y, 0.1, 190);
    }
    if (total) {
      this.espacio(FILA);
      fila(total, true);
    }
  }
}

export function pdfReporte(r: ReporteId): jsPDF {
  const h = new Hoja();
  const { doc } = h;
  const orden = r.orden_produccion.numero;
  doc.setProperties({ title: `Reporte de producción ${orden}` });

  const cierre = r.areas.map(a => a.finalizada_en).filter(Boolean).sort().at(-1);
  h.texto("INPLAZ", M, 18, 16, { negrita: true });
  h.texto("Reporte de producción", M, 24, 11);
  h.texto(orden, ANCHO - M, 18, 16, { negrita: true, align: "right" });
  h.texto(terminado(r) && cierre ? `Producción terminada, ${fechaCompleta(cierre).slice(0, 10)}` : `Todavía en producción, datos al ${fechaCompleta(r.generado_en)}`, ANCHO - M, 24, 11, { align: "right", ancho: 120 });
  h.linea(27, 0.5);

  const ultima = r.areas.at(-1);
  const unidades = num(ultima?.unidades_producidas);
  const datos: Array<[string, string]> = [
    ["Cliente", r.pedido?.cliente || "Sin cliente"],
    ["Pedido", r.pedido?.numero || "Sin pedido"],
    ["Pedido por", r.kg_objetivo === null ? "Sin peso" : `${kg(r.kg_objetivo)} kg`],
    ["Terminado", r.kg_terminado === null ? "Sin peso" : `${kg(r.kg_terminado)} kg`],
    ultima && unidades > 0 ? ["Unidades", `${fmt(unidades, 0)} en ${totalBultos(ultima)} ${nombreBultos(ultima).toLowerCase()}`] : ["En Almacenes", `${kg(r.kg_almacenes)} kg`],
  ];
  // El producto va en su propio renglón: los nombres largos no caben en un tercio de la hoja.
  h.texto("Producto", M, 32.5, 9);
  h.texto(nombreProducto(r.producto), M + 15, 32.5, 9.5, { negrita: true, ancho: UTIL - 15 });
  const tercio = UTIL / 3;
  datos.forEach(([nombre, valor], i) => {
    const x = M + (i % 3) * tercio;
    const y = 38 + Math.floor(i / 3) * 5.5;
    h.texto(nombre, x, y, 9);
    const ancho = doc.getTextWidth(latin1(nombre)) + 1.8;
    h.texto(valor, x + ancho, y, 9.5, { negrita: true, ancho: tercio - ancho - 3 });
  });
  h.y = 45.5;

  h.titulo("Qué pasó con los kilos");
  if (r.cuadre) {
    const entrada = num(r.cuadre.entrada);
    const cajas = [
      [r.cuadre.es_mezcla ? "Mezcla recibida" : "Kg anotados", kg(r.cuadre.entrada)],
      ...r.cuadre.partes.map(p => [p.clave === "desperdicio" ? `${p.nombre} (${fmt((num(p.kg) / entrada) * 100, 1)} %)` : p.nombre, kg(p.kg)]),
    ];
    const porFila = Math.min(cajas.length, 5);
    const parte = UTIL / porFila;
    doc.setLineWidth(0.25);
    cajas.forEach(([nombre, valor], i) => {
      const x = M + (i % porFila) * parte;
      const y = h.y + Math.floor(i / porFila) * 12;
      doc.rect(x, y, parte, 12);
      h.texto(nombre, x + 2, y + 4.5, 8.5, { ancho: parte - 4 });
      h.texto(valor, x + 2, y + 9.8, 12.5, { negrita: true, ancho: parte - 4 });
    });
    h.y += Math.ceil(cajas.length / porFila) * 12;
  } else {
    h.texto(sinCuadre(r), M, h.y + 3.5, 9);
    h.y += 5;
  }
  if (r.desperdicio_tipos.length) {
    h.texto(`${TITULO_DESPERDICIO} por tipo. ${textoTipos(r.desperdicio_tipos)}`, M, h.y + 4, 9);
    h.y += 5;
  }

  if (r.areas.length) {
    h.tabla("Resumen por área", [
      { titulo: "Área", ancho: 21 }, { titulo: "Máquina", ancho: 18 }, { titulo: "Trabajó", ancho: 41 },
      { titulo: "Entró kg", ancho: 18, derecha: true }, { titulo: "Salió kg", ancho: 18, derecha: true }, { titulo: TITULO_DESPERDICIO, ancho: 20, derecha: true },
      { titulo: "Parada", ancho: 20 }, { titulo: "Calidad", ancho: UTIL - 156 },
    ], r.areas.map(a => {
      const cuando = trabajo(a);
      return [
        a.etapa, a.equipo.codigo, a.finalizada_en ? cuando.valor : `${cuando.nombre}: ${cuando.valor.toLowerCase()}`,
        a.kg_recibido === null ? "-" : kg(a.kg_recibido), kg(a.kg_producido), kg(a.kg_desperdicio), parada(a.paradas).total, calidad(a),
      ];
    }));

    const filas = r.areas.flatMap(a => a.produccion.map(f => [
      a.etapa, dia(f.fecha), f.turno || "-", f.operadores || "Sin anotar",
      f.bultos ? `${f.bultos} ${f.bultos === 1 ? nombreBultos(a).slice(0, -1).toLowerCase() : nombreBultos(a).toLowerCase()}` : "-",
      kg(f.kg), num(f.no_conforme) > 0 ? kg(f.no_conforme) : "-", kg(f.desperdicio),
    ]));
    if (filas.length) {
      h.tabla("Lo que produjo cada área", [
        { titulo: "Área", ancho: 24 }, { titulo: "Fecha", ancho: 19 }, { titulo: "Turno", ancho: 20 }, { titulo: "Operador", ancho: UTIL - 149 },
        { titulo: "Bultos", ancho: 24 }, { titulo: "Kilos", ancho: 20, derecha: true }, { titulo: "No conforme", ancho: 21, derecha: true }, { titulo: TITULO_DESPERDICIO, ancho: 21, derecha: true },
      ], filas);
    }

    const traspasos = r.areas.flatMap(a => a.traspasos).map(e => [
      e.numero, e.origen, e.destino, `${e.es_apertura ? "Saldo de apertura" : e.entregada_por}, ${momento(e.entregada_en).slice(0, 5)}`,
      e.estado === "baja" ? "-" : e.cerrada_en ? `${e.estado === "devuelta" ? "Devolvió " : ""}${e.cerrada_por || "Saldo de apertura"}, ${momento(e.cerrada_en).slice(0, 5)}` : "Falta recibir",
      e.bultos === null ? "-" : String(e.bultos), kg(e.kg), e.kg_recibidos === null ? "-" : kg(e.kg_recibidos),
    ]);
    if (traspasos.length) {
      h.tabla("Traspasos y entregas a Almacenes", [
        { titulo: "Comprobante", ancho: 24 }, { titulo: "De", ancho: 22 }, { titulo: "A", ancho: 22 }, { titulo: "Entregó", ancho: 36 }, { titulo: "Recibió", ancho: 36 },
        { titulo: "Bultos", ancho: 13, derecha: true }, { titulo: "Entregado", ancho: 18, derecha: true }, { titulo: "Recibido", ancho: UTIL - 171, derecha: true },
      ], traspasos);
    }
  }

  const notas = observaciones(r);
  if (notas.length) {
    h.espacio(14);
    h.titulo("Observaciones");
    for (const nota of notas) {
      h.letra(8.5);
      for (const linea of doc.splitTextToSize(latin1(nota), UTIL) as string[]) {
        h.espacio(4);
        h.texto(linea, M, h.y + 3, 8.5);
        h.y += 4;
      }
    }
  }

  h.espacio(FIRMAS);
  const firma = (UTIL - 20) / 3;
  const yFirma = ALTO - M - PIE - 5;
  doc.setLineWidth(0.25);
  ["Vo. Bo. Producción", "Almacenes", "Vo. Bo. Administración"].forEach((papel, i) => {
    const x = M + i * (firma + 10);
    doc.line(x, yFirma, x + firma, yFirma);
    h.texto(papel, x + firma / 2, yFirma + 4.5, 9.5, { ancho: firma, align: "center" });
  });

  const hojas = doc.getNumberOfPages();
  for (let i = 1; i <= hojas; i += 1) {
    doc.setPage(i);
    h.texto(`${orden} · Impreso con datos al ${fechaCompleta(r.generado_en)}`, M, ALTO - M + 3, 8);
    h.texto(`Hoja ${i} de ${hojas}`, ANCHO - M, ALTO - M + 3, 8, { align: "right" });
  }
  return doc;
}

/** Se abre en otra pestaña, desde donde se imprime o se guarda. Si el navegador no deja, se descarga. */
export function imprimirReporte(r: ReporteId) {
  const doc = pdfReporte(r);
  const url = URL.createObjectURL(doc.output("blob"));
  if (!window.open(url, "_blank")) doc.save(`${nombreArchivo(`Reporte ${r.orden_produccion.numero}`)}.pdf`);
  window.setTimeout(() => URL.revokeObjectURL(url), 60_000);
}
