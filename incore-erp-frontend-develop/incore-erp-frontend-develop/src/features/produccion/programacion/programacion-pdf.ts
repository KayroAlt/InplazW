/** PDFs de Programación: cronograma semanal, avance productivo, cola de trabajo y evaluación. */
import { jsPDF } from "jspdf";

import {
  avanceDeId, etapaActual, etiquetaJornada, etiquetaVersion, faltaMaterial, notaEvaluacion, resumenEvaluacion,
} from "./programacion.reportes";
import { addDays, fechaDoc, fmt, fmtBs, fmtPct, num } from "./programacion.model";
import type { ColaTrabajo, DocumentoCronograma, EvaluacionCronograma, IdBasico } from "./programacion.types";

/* jsPDF con Helvetica solo admite Latin-1: se reemplazan los caracteres que no entran. */
export const latin1 = (value: string) =>
  value
    .replace(/[—–]/g, "-")
    .replace(/→/g, "->")
    .replace(/[“”]/g, '"')
    .replace(/[‘’]/g, "'")
    .replace(/…/g, "...")
    .replace(/×/g, "x")
    .replace(/[^\t\n\r\u0020-\u00ff]/g, "?");

export const nombreArchivo = (value: string) =>
  value.normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/[^a-zA-Z0-9_-]+/g, "_").replace(/_+/g, "_");

type Color = [number, number, number];
const BLUE: Color = [53, 102, 167];
const TEXT: Color = [29, 43, 64];
const MUTED: Color = [105, 118, 130];
const HEAD_BG: Color = [240, 243, 247];
const GROUP_BG: Color = [233, 240, 250];
const LINE: Color = [225, 229, 234];

export interface Columna {
  titulo: string;
  ancho: number;
  alinear?: "left" | "right" | "center";
}

export interface FilaPdf {
  celdas: string[];
  tipo?: "normal" | "grupo" | "total";
}

/** Pequeño maquetador de documentos A4 con tablas y salto de página automático. */
export class DocumentoPdf {
  readonly doc: jsPDF;
  readonly margen = 12;
  y = 12;

  constructor(orientacion: "portrait" | "landscape" = "landscape") {
    this.doc = new jsPDF({ orientation: orientacion, unit: "mm", format: "a4" });
  }

  get ancho() {
    return this.doc.internal.pageSize.getWidth();
  }

  get alto() {
    return this.doc.internal.pageSize.getHeight();
  }

  get util() {
    return this.ancho - this.margen * 2;
  }

  texto(valor: string, x: number, y: number, o: { size?: number; bold?: boolean; color?: Color; align?: "left" | "right" | "center"; maxWidth?: number } = {}) {
    this.doc.setFont("helvetica", o.bold ? "bold" : "normal");
    this.doc.setFontSize(o.size ?? 9);
    this.doc.setTextColor(...(o.color ?? TEXT));
    this.doc.text(latin1(valor), x, y, { align: o.align ?? "left", maxWidth: o.maxWidth });
  }

  espacio(alto: number) {
    if (this.y + alto > this.alto - this.margen) {
      this.doc.addPage();
      this.y = this.margen;
    }
  }

  encabezado(etiqueta: string, titulo: string, derecha: string[] = []) {
    this.texto(etiqueta, this.margen, this.y + 3, { size: 8, bold: true, color: BLUE });
    this.texto(titulo, this.margen, this.y + 10, { size: 15, bold: true });
    derecha.forEach((linea, i) => this.texto(linea, this.ancho - this.margen, this.y + 3 + i * 5, { size: i === 0 ? 11 : 8.5, bold: i === 0, align: "right", color: i === 0 ? TEXT : MUTED }));
    this.y += Math.max(14, 4 + derecha.length * 5);
    this.doc.setDrawColor(...BLUE);
    this.doc.setLineWidth(0.6);
    this.doc.line(this.margen, this.y, this.ancho - this.margen, this.y);
    this.y += 5;
  }

  linea(valor: string, o: { size?: number; bold?: boolean; color?: Color } = {}) {
    const partes = this.doc.splitTextToSize(latin1(valor), this.util) as string[];
    for (const parte of partes) {
      this.espacio(5);
      this.texto(parte, this.margen, this.y + 3, o);
      this.y += (o.size ?? 9) * 0.45 + 1.4;
    }
  }

  subtitulo(valor: string) {
    this.espacio(10);
    this.y += 2;
    this.texto(valor, this.margen, this.y + 3, { size: 10.5, bold: true, color: BLUE });
    this.y += 6;
  }

  kpis(items: Array<[string, string]>) {
    const ancho = this.util / items.length;
    this.espacio(15);
    items.forEach(([etiqueta, valor], i) => {
      const x = this.margen + i * ancho;
      this.doc.setDrawColor(...LINE);
      this.doc.setFillColor(250, 251, 253);
      this.doc.roundedRect(x + 0.8, this.y, ancho - 1.6, 13, 1.5, 1.5, "FD");
      this.texto(etiqueta.toUpperCase(), x + 3, this.y + 4.6, { size: 6.8, bold: true, color: MUTED });
      this.texto(valor, x + 3, this.y + 10.4, { size: 10.5, bold: true });
    });
    this.y += 17;
  }

  tabla(columnas: Columna[], filas: FilaPdf[]) {
    const escala = this.util / columnas.reduce((s, c) => s + c.ancho, 0);
    const anchos = columnas.map(c => c.ancho * escala);
    const cabecera = () => {
      this.espacio(8);
      this.doc.setFillColor(...HEAD_BG);
      this.doc.rect(this.margen, this.y, this.util, 7, "F");
      let x = this.margen;
      columnas.forEach((c, i) => {
        const tx = c.alinear === "right" ? x + anchos[i] - 1.5 : c.alinear === "center" ? x + anchos[i] / 2 : x + 1.5;
        this.texto(c.titulo.toUpperCase(), tx, this.y + 4.7, { size: 6.8, bold: true, color: MUTED, align: c.alinear ?? "left" });
        x += anchos[i];
      });
      this.y += 7;
    };
    cabecera();
    for (const fila of filas) {
      const lineas = fila.celdas.map((celda, i) => this.doc.splitTextToSize(latin1(celda), anchos[i] - 3) as string[]);
      const alto = Math.max(6, Math.max(...lineas.map(l => l.length)) * 3.6 + 2.6);
      if (this.y + alto > this.alto - this.margen) {
        this.doc.addPage();
        this.y = this.margen;
        cabecera();
      }
      if (fila.tipo === "grupo" || fila.tipo === "total") {
        this.doc.setFillColor(...(fila.tipo === "grupo" ? GROUP_BG : HEAD_BG));
        this.doc.rect(this.margen, this.y, this.util, alto, "F");
      }
      let x = this.margen;
      lineas.forEach((texto, i) => {
        const c = columnas[i];
        const tx = c.alinear === "right" ? x + anchos[i] - 1.5 : c.alinear === "center" ? x + anchos[i] / 2 : x + 1.5;
        this.doc.setFont("helvetica", fila.tipo && fila.tipo !== "normal" ? "bold" : "normal");
        this.doc.setFontSize(7.8);
        this.doc.setTextColor(...TEXT);
        this.doc.text(texto, tx, this.y + 4.2, { align: c.alinear ?? "left" });
        x += anchos[i];
      });
      this.y += alto;
      this.doc.setDrawColor(...LINE);
      this.doc.setLineWidth(0.2);
      this.doc.line(this.margen, this.y, this.ancho - this.margen, this.y);
    }
    this.y += 4;
  }

  nota(valor: string) {
    this.linea(valor, { size: 7.5, color: MUTED });
  }

  pie(texto: string) {
    const paginas = this.doc.getNumberOfPages();
    for (let i = 1; i <= paginas; i++) {
      this.doc.setPage(i);
      this.texto(`${texto} · Página ${i} de ${paginas}`, this.ancho - this.margen, this.alto - 5, { size: 7, color: MUTED, align: "right" });
    }
  }

  guardar(nombre: string) {
    this.doc.save(`${nombreArchivo(nombre)}.pdf`);
  }
}

const ahora = () => new Date().toLocaleString("es-BO");
const idTexto = (l: { orden_produccion: { numero: string }; pedido: { numero: string } | null }) =>
  `${l.orden_produccion.numero}${l.pedido ? ` · ${l.pedido.numero}` : ""}`;
const productoTexto = (p: { nombre: string | null; medida: string; material: string } | null, cliente?: string) =>
  [p?.nombre ?? "Producto", cliente, [p?.medida, p?.material?.toUpperCase()].filter(Boolean).join(" · ")].filter(Boolean).join("\n");

/* ------------------------------------------------------------------ Cronograma */

export function construirPdfCronograma(d: DocumentoCronograma): DocumentoPdf {
  const c = d.cronograma;
  const pdf = new DocumentoPdf("portrait");
  pdf.encabezado("INPLAZ SRL · INCORE · PROGRAMACIÓN", `Cronograma semanal · ${c.area?.nombre ?? ""}`, [
    `N° ${c.numero ?? "—"} / ${etiquetaVersion(d.version)} · ${d.estado_label}`,
    c.fecha_inicio ? `Del ${fechaDoc(c.fecha_inicio)} 07:00 al ${fechaDoc(addDays(c.fecha_inicio, 7))} 07:00` : "",
    c.fecha_fin ? `Cierre: ${fechaDoc(addDays(c.fecha_fin, 1))} 07:00` : "",
  ]);
  if (d.historico) pdf.nota(`Versión sustituida${d.sustituido_en ? ` el ${new Date(d.sustituido_en).toLocaleString("es-BO")}` : ""}${d.sustituido_por ? ` por ${d.sustituido_por}` : ""}. Motivo: ${d.motivo || "—"}`);
  else if (d.motivo) pdf.nota(`Último cambio: ${d.motivo}`);
  const columnas: Columna[] = [
    { titulo: "Sec.", ancho: 9, alinear: "center" },
    { titulo: "ID / producto", ancho: 78 },
    { titulo: "Día", ancho: 18 },
    { titulo: "Plan kg", ancho: 20, alinear: "right" },
    { titulo: "Hecho", ancho: 26, alinear: "right" },
    { titulo: "Pendiente", ancho: 20, alinear: "right" },
  ];
  if (!d.maquinas.length) pdf.linea("Cronograma sin IDs.");
  for (const m of d.maquinas) {
    pdf.subtitulo(m.equipo ? [m.equipo.codigo, m.equipo.nombre !== m.equipo.codigo ? m.equipo.nombre : ""].filter(Boolean).join(" · ") : "Sin máquina");
    pdf.tabla(columnas, [
      ...m.lineas.map((l, i) => ({
        celdas: [
          String(i + 1),
          `${idTexto(l)}\n${productoTexto(l.producto, l.pedido?.cliente)}`,
          l.fecha_programada ? fechaDoc(l.fecha_programada).slice(0, 5) : "Semana",
          fmt(l.kg_plan),
          `${fmt(l.kg_procesados)}${num(l.kg_no_conformes) > 0 ? `\n${fmt(l.kg_no_conformes)} rechazados` : ""}`,
          fmt(l.kg_saldo),
        ],
      })),
      { celdas: ["", `Subtotal ${m.equipo?.codigo ?? ""}`, "", fmt(m.totales.kg_plan), fmt(m.totales.kg_procesados), fmt(m.totales.kg_saldo)], tipo: "total" as const },
    ]);
  }
  pdf.kpis([
    ["Máquinas", String(d.maquinas.length)],
    ["ID", String(d.maquinas.reduce((s, m) => s + m.lineas.length, 0))],
    ["Plan kg", fmt(d.totales.kg_plan)],
    ["Hecho kg", fmt(d.totales.kg_procesados)],
    ["Pendiente kg", fmt(d.totales.kg_saldo)],
  ]);
  pdf.nota("Hecho: producción registrada del ID en el área durante la semana (lunes 07:00 a lunes 07:00). Los kg rechazados por Calidad vuelven a quedar pendientes.");
  pdf.pie(`Generado ${ahora()}`);
  return pdf;
}

/* ------------------------------------------------------------------ Avance productivo */

export function construirPdfAvance(l: IdBasico, consulta: string): DocumentoPdf {
  const a = avanceDeId(l);
  const pdf = new DocumentoPdf("portrait");
  pdf.encabezado("INPLAZ SRL · INCORE · OPERACIONES Y PRODUCCIÓN", "Reporte integral de avance", [
    `${l.orden_produccion.numero}${l.pedido ? ` / ${l.pedido.numero}` : ""}`,
    `Consulta: ${consulta}`,
  ]);
  pdf.linea(`Cliente: ${l.pedido?.cliente || "—"}    Entrega comprometida: ${l.pedido?.fecha_entrega ? fechaDoc(l.pedido.fecha_entrega) : "Sin fecha"}`);
  pdf.linea(`${l.producto?.nombre ?? "Producto"} · ${[l.producto?.medida, l.producto?.material?.toUpperCase()].filter(Boolean).join(" · ") || "—"}`, { bold: true });
  pdf.linea(`Estado: ${etapaActual(l)}`);
  pdf.y += 2;
  pdf.kpis([
    ["Objetivo", `${fmt(l.kg_objetivo, 3)} kg`],
    ["PT aceptado", `${fmt(l.kg_pt ?? 0, 3)} kg`],
    ["Pendiente", a.pendiente === null ? "—" : `${fmt(a.pendiente, 3)} kg`],
    ["Avance integral", fmtPct(l.avance_id)],
    ["Cumplimiento PT", fmtPct(a.cumplimientoPt)],
  ]);
  pdf.subtitulo("Avance por ruta productiva");
  pdf.tabla(
    [
      { titulo: "Etapa", ancho: 50 },
      { titulo: "Objetivo kg", ancho: 28, alinear: "right" },
      { titulo: "Conforme kg", ancho: 28, alinear: "right" },
      { titulo: "Pendiente kg", ancho: 28, alinear: "right" },
      { titulo: "Avance", ancho: 22, alinear: "right" },
    ],
    (l.fases ?? []).length
      ? (l.fases ?? []).map(f => ({ celdas: [f.etapa, fmt(f.objetivo_kg, 3), fmt(f.hecho_kg, 3), fmt(f.pendiente_kg, 3), fmtPct(f.avance)] }))
      : [{ celdas: ["Sin ruta registrada", "—", "—", "—", "—"] }],
  );
  pdf.subtitulo("Resumen comercial");
  pdf.linea(`Importe esperado: ${l.importe_bs ? fmtBs(l.importe_bs) : "Sin precio en la cotización"}`);
  pdf.nota("Avance integral: promedio del avance de las etapas de la ruta y de lo aceptado por Almacenes. Cumplimiento PT: producto terminado aceptado sobre el objetivo.");
  pdf.pie(`Generado ${ahora()}`);
  return pdf;
}

/* ------------------------------------------------------------------ Cola de trabajo */

export function construirPdfCola(c: ColaTrabajo): DocumentoPdf {
  const pdf = new DocumentoPdf("landscape");
  pdf.encabezado("INPLAZ SRL · INCORE · PROGRAMACIÓN", `Cola de trabajo · ${c.cronograma.area?.nombre ?? ""}`, [
    `N° ${c.cronograma.numero ?? "—"} / ${etiquetaVersion(c.version_consultada)}${c.historico ? " · histórica" : ""}`,
    `Jornada ${etiquetaJornada(c.jornada)}`,
  ]);
  pdf.subtitulo("Habilitado por máquina y jornada (kg)");
  pdf.tabla(
    [
      { titulo: "Máquina", ancho: 30 },
      ...c.jornadas.map(j => ({ titulo: `${j.fecha.slice(8, 10)}/${j.fecha.slice(5, 7)}`, ancho: 18, alinear: "right" as const })),
      { titulo: "Total kg", ancho: 20, alinear: "right" },
    ],
    c.maquinas.map(m => ({ celdas: [m.equipo.codigo, ...c.jornadas.map(j => (Number(m.dias[j.fecha]) ? fmt(m.dias[j.fecha]) : "—")), fmt(m.total)] })),
  );
  pdf.subtitulo("Trabajos de la jornada y arrastre");
  pdf.tabla(
    [
      { titulo: "Jornada origen", ancho: 22 },
      { titulo: "Ref.", ancho: 20 },
      { titulo: "Versión", ancho: 14 },
      { titulo: "Máquina", ancho: 18 },
      { titulo: "ID / producto", ancho: 70 },
      { titulo: "Habilitado", ancho: 20, alinear: "right" },
      { titulo: "Hecho", ancho: 18, alinear: "right" },
      { titulo: "Saldo", ancho: 18, alinear: "right" },
      { titulo: "Estado", ancho: 32 },
    ],
    c.trabajos.length
      ? [
        ...c.trabajos.map(t => ({
          celdas: [fechaDoc(t.jornada), t.referencia, etiquetaVersion(t.version), t.equipo?.codigo ?? "—", `${idTexto(t)}\n${productoTexto(t.producto)}`,
            fmt(t.kg_habilitados, 2), fmt(t.kg_hechos, 2), fmt(t.kg_saldo, 2), t.estado_label],
        })),
        { celdas: ["", "", "", "", "Total", fmt(c.trabajos.reduce((s, t) => s + Number(t.kg_habilitados), 0), 2), fmt(c.resumen.kg_hechos, 2), fmt(c.resumen.kg_saldo, 2), ""], tipo: "total" as const },
      ]
      : [{ celdas: ["—", "", "", "", "Sin trabajos habilitados para esta jornada.", "", "", "", ""] }],
  );
  pdf.nota("El arrastre conserva la habilitación original sin pedir material de nuevo. Las filas sustituidas o retiradas se mantienen para trazabilidad.");
  pdf.pie(`Generado ${ahora()}`);
  return pdf;
}

/* ------------------------------------------------------------------ Evaluación */

export function construirPdfEvaluacion(e: EvaluacionCronograma): DocumentoPdf {
  const c = e.cronograma;
  const pdf = new DocumentoPdf("landscape");
  pdf.encabezado("INPLAZ SRL · INCORE · PROGRAMACIÓN", `Evaluación semanal · ${c.area?.nombre ?? ""}`, [
    `N° ${c.numero ?? "—"} / ${etiquetaVersion(c.version)} · ${c.estado_visual_label}`,
    c.fecha_inicio && c.fecha_fin ? `Del ${fechaDoc(c.fecha_inicio)} al ${fechaDoc(c.fecha_fin)}` : "",
  ]);
  pdf.kpis(resumenEvaluacion(e).map(k => [k.titulo, k.valor]));
  pdf.tabla(
    [
      { titulo: "Máquina", ancho: 16 },
      { titulo: "ID / producto", ancho: 60 },
      { titulo: "Programado", ancho: 20, alinear: "right" },
      { titulo: "Producido", ancho: 20, alinear: "right" },
      { titulo: "Rechazado", ancho: 18, alinear: "right" },
      { titulo: "Conforme", ancho: 20, alinear: "right" },
      { titulo: "Pendiente", ancho: 20, alinear: "right" },
      { titulo: "Programa", ancho: 18, alinear: "right" },
      { titulo: "Entró", ancho: 18, alinear: "right" },
      { titulo: "Salió", ancho: 18, alinear: "right" },
      { titulo: "Avance ID", ancho: 18, alinear: "right" },
    ],
    e.filas.map(f => {
      const falta = faltaMaterial(f, e.cierre.cerrado_en !== null);
      return {
        celdas: [f.equipo?.codigo ?? "—",
          `${idTexto(f)}${f.retirado_del_plan ? " (retirado del plan)" : ""}\n${productoTexto(f.producto, f.pedido?.cliente)}${falta ? `\n${falta}` : ""}`,
          fmt(f.kg_final, 2), fmt(f.kg_procesados, 2), fmt(f.kg_no_conformes, 2), fmt(f.kg_conformes, 2), fmt(f.kg_pendiente, 2),
          fmtPct(f.cumplimiento), fmt(f.kg_entrado, 2), fmt(f.kg_salido, 2), fmtPct(f.avance_id_area)],
      };
    }),
  );
  pdf.nota(notaEvaluacion(e));
  if (e.cierre.cerrado_en) pdf.nota(`Cerrado ${e.cronograma.cierre_automatico ? "automáticamente " : ""}el ${new Date(e.cierre.cerrado_en).toLocaleString("es-BO", { timeZone: "America/La_Paz" })}${e.cierre.cerrado_por ? ` por ${e.cierre.cerrado_por}` : ""}${e.cierre.siguiente ? ` · siguiente ciclo N° ${e.cierre.siguiente.numero}` : ""}.`);
  pdf.pie(`Generado ${ahora()}`);
  return pdf;
}
