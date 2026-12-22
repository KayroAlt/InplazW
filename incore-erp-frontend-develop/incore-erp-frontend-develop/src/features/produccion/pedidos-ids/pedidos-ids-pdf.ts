import { jsPDF } from "jspdf";

import type { PedidoIdsPedido } from "../pedidos-ids.types";
import {
  ESTADO_LABEL,
  estadoId,
  estadoPedido,
  fechaCorta,
  filasIds,
  fmt,
  fmtPct,
  importeId,
  medidaProducto,
  riesgoDescripcion,
  textoDias,
} from "./pedidos-ids.model";

/* jsPDF con Helvetica solo admite Latin-1: se reemplazan los caracteres que no entran. */
const latin1 = (value: string) =>
  value
    .replace(/[—–]/g, "-")
    .replace(/[“”]/g, '"')
    .replace(/[‘’]/g, "'")
    .replace(/…/g, "...")
    .replace(/[^\t\n\r\u0020-\u00ff]/g, "?");

const safeName = (value: string) =>
  value.normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/[^a-zA-Z0-9_-]+/g, "_");

interface Column {
  title: string;
  width: number;
  align?: "left" | "right" | "center";
}

const BLUE: [number, number, number] = [53, 102, 167];
const TEXT: [number, number, number] = [29, 43, 64];
const MUTED: [number, number, number] = [105, 118, 130];
const HEAD_BG: [number, number, number] = [240, 243, 247];
const LINE: [number, number, number] = [225, 229, 234];

/**
 * PDF de seguimiento del pedido. Si se indica `idId`, el documento se limita
 * a ese ID (botón «PDF seguimiento» del avance por áreas).
 */
export function generarPdfSeguimientoPedido(pedido: PedidoIdsPedido, opciones: { idId?: number; generadoPor?: string } = {}) {
  const doc = new jsPDF({ orientation: "landscape", unit: "mm", format: "a4" });
  const pageW = doc.internal.pageSize.getWidth();
  const pageH = doc.internal.pageSize.getHeight();
  const margin = 12;
  const usable = pageW - margin * 2;
  let y = margin;

  const text = (value: string, x: number, yy: number, opts: { size?: number; bold?: boolean; color?: [number, number, number]; align?: "left" | "right" | "center" } = {}) => {
    doc.setFont("helvetica", opts.bold ? "bold" : "normal");
    doc.setFontSize(opts.size ?? 9);
    doc.setTextColor(...(opts.color ?? TEXT));
    doc.text(latin1(value), x, yy, { align: opts.align ?? "left" });
  };

  const ensure = (height: number) => {
    if (y + height > pageH - margin - 6) {
      doc.addPage();
      y = margin;
    }
  };

  const table = (columns: Column[], rows: string[][], rowHeight = 6.5) => {
    const scale = usable / columns.reduce((sum, c) => sum + c.width, 0);
    const widths = columns.map(c => c.width * scale);
    const drawHead = () => {
      doc.setFillColor(...HEAD_BG);
      doc.rect(margin, y, usable, rowHeight, "F");
      let x = margin;
      columns.forEach((c, i) => {
        const tx = c.align === "right" ? x + widths[i] - 1.5 : c.align === "center" ? x + widths[i] / 2 : x + 1.5;
        text(c.title.toUpperCase(), tx, y + rowHeight - 2.1, { size: 7, bold: true, color: [52, 65, 82], align: c.align });
        x += widths[i];
      });
      y += rowHeight;
    };
    ensure(rowHeight * 2);
    drawHead();
    rows.forEach(row => {
      const lines = row.map((cell, i) => doc.splitTextToSize(latin1(cell), widths[i] - 3) as string[]);
      const h = Math.max(rowHeight, Math.max(...lines.map(l => l.length)) * 3.6 + 2.6);
      if (y + h > pageH - margin - 6) {
        doc.addPage();
        y = margin;
        drawHead();
      }
      let x = margin;
      lines.forEach((cellLines, i) => {
        const c = columns[i];
        const tx = c.align === "right" ? x + widths[i] - 1.5 : c.align === "center" ? x + widths[i] / 2 : x + 1.5;
        doc.setFont("helvetica", "normal");
        doc.setFontSize(8);
        doc.setTextColor(...TEXT);
        doc.text(cellLines, tx, y + 4.2, { align: c.align ?? "left" });
        x += widths[i];
      });
      y += h;
      doc.setDrawColor(...LINE);
      doc.line(margin, y, pageW - margin, y);
    });
    y += 3;
  };

  // Encabezado
  text("INCORE / TRAZABILIDAD Y CONTROL", margin, y + 3, { size: 7.5, bold: true, color: BLUE });
  text(new Date().toLocaleString("es-BO"), pageW - margin, y + 3, { size: 7.5, color: MUTED, align: "right" });
  y += 9;
  const filas = filasIds(pedido).filter(f => opciones.idId === undefined || f.id?.id === opciones.idId);
  const titulo = opciones.idId !== undefined && filas[0]?.id
    ? `Seguimiento del ID ${filas[0].id.numero}`
    : `Seguimiento del pedido ${pedido.numero}`;
  text(titulo, margin, y, { size: 16, bold: true });
  y += 6;
  text(`${pedido.numero} · ${pedido.cliente || "Sin cliente"}`, margin, y, { size: 9.5, color: MUTED });
  y += 7;

  // Resumen
  const dias = textoDias(pedido);
  const resumen: Array<[string, string]> = [
    ["Entrega", `${fechaCorta(pedido.fecha_entrega)}${dias ? ` (${dias})` : ""}`],
    ["Estado", ESTADO_LABEL[estadoPedido(pedido)]],
    ["Alerta de entrega", riesgoDescripcion(pedido)],
    ["Avance", fmtPct(pedido.avance)],
    ["IDs", String(pedido.cantidad_ids)],
    ["Kg objetivo / PT", `${fmt(pedido.kg_objetivo ?? pedido.kg_objetivo_parcial ?? null)} / ${fmt(pedido.kg_terminado)}`],
    ["Unidades objetivo / PT", `${fmt(pedido.unidades_objetivo, 0)} / ${fmt(pedido.unidades_terminadas, 0)}`],
    ["Importe Bs", fmt(pedido.importe_bs)],
  ];
  const boxW = usable / 4;
  resumen.forEach(([label, value], i) => {
    const col = i % 4;
    const row = Math.floor(i / 4);
    const x = margin + col * boxW;
    const yy = y + row * 11;
    text(label.toUpperCase(), x, yy, { size: 6.8, bold: true, color: MUTED });
    text(value, x, yy + 4.6, { size: 9.5, bold: true });
  });
  y += 24;

  // Tabla de IDs
  text("IDs del pedido", margin, y, { size: 10.5, bold: true });
  y += 3;
  table(
    [
      { title: "ID", width: 22 },
      { title: "Producto / medida", width: 70 },
      { title: "Estado", width: 22 },
      { title: "Kg obj.", width: 20, align: "right" },
      { title: "Kg PT", width: 20, align: "right" },
      { title: "Unid. obj.", width: 20, align: "right" },
      { title: "Unid. PT", width: 20, align: "right" },
      { title: "Avance", width: 16, align: "right" },
      { title: "Importe Bs", width: 24, align: "right" },
    ],
    filas.map(({ producto, id }) => [
      id ? id.numero : "Sin ID",
      `${producto.nombre}\n${medidaProducto(producto)}`,
      id ? estadoId(id).label : "Sin ID generado",
      fmt(id ? id.kg_objetivo : producto.kg_objetivo),
      fmt(id ? id.kg_terminado : null),
      fmt(id ? id.unidades_objetivo : producto.unidades_objetivo, 0),
      fmt(id ? id.unidades_terminadas : null, 0),
      id ? fmtPct(id.avance) : "-",
      fmt(id ? importeId(producto, id) : producto.importe_bs),
    ]),
  );

  // Avance por áreas de cada ID
  filas.forEach(({ producto, id }) => {
    if (!id) return;
    ensure(22);
    text(`Avance por áreas · ID ${id.numero}`, margin, y + 2, { size: 9.5, bold: true });
    text(producto.nombre, pageW - margin, y + 2, { size: 8, color: MUTED, align: "right" });
    y += 4;
    if (!id.fases.length) {
      text("Ruta productiva aún sin definir.", margin, y + 3, { size: 8, color: MUTED });
      y += 8;
      return;
    }
    const unidad = producto.unidad || "unid.";
    table(
      [
        { title: "Área", width: 40 },
        { title: `Objetivo (${unidad})`, width: 30, align: "right" },
        { title: `Hecho (${unidad})`, width: 30, align: "right" },
        { title: `Restante (${unidad})`, width: 30, align: "right" },
        { title: "Avance", width: 20, align: "right" },
        { title: "Estado", width: 26 },
      ],
      id.fases.map(f => [
        f.nombre,
        fmt(f.objetivo),
        fmt(f.producido),
        fmt(f.pendiente),
        f.avance === null ? "—" : fmtPct(f.avance),
        f.estado === "completada" ? "Completada" : f.estado === "en_proceso" ? "En proceso" : "Pendiente",
      ]),
      6,
    );
  });

  // Pie en todas las páginas
  const pages = doc.getNumberOfPages();
  for (let i = 1; i <= pages; i += 1) {
    doc.setPage(i);
    text(
      `Importes estimados; el importe por ID se prorratea según su cantidad planificada.${opciones.generadoPor ? ` Generado por ${opciones.generadoPor}.` : ""}`,
      margin,
      pageH - 6,
      { size: 6.8, color: MUTED },
    );
    text(`Página ${i} de ${pages}`, pageW - margin, pageH - 6, { size: 6.8, color: MUTED, align: "right" });
  }

  const sufijo = opciones.idId !== undefined && filas[0]?.id ? `_ID_${filas[0].id.numero}` : "";
  doc.save(`Seguimiento_${safeName(pedido.numero)}${safeName(sufijo)}.pdf`);
}
