import { describe, expect, it } from "vitest";

import { datosComprobante } from "./comprobante.model";
import { pdfComprobante } from "./comprobante-pdf";
import { cuando, leerBultos, leerVista, textoBultos } from "./wip.model";
import type { Comprobante } from "./wip.types";

const traspaso: Comprobante = {
  id: 9, numero: "WIP-00009", orden_produccion: { id: 5, numero: "OT-00005" }, cliente: "", producto: "Bolsa", origen: "Extrusión", destino: "Confección", sigue: "Almacenes",
  es_nepa: false, sin_procesar: false, motivo_desvio: "", kg: "50.00", bultos: 1, kg_recibidos: null, kg_diferencia: null, estado: "en_transito", estado_label: "En tránsito",
  es_apertura: false, calidad_por: "Ana", observaciones: "", motivo: "", entregada_por: "Luis", entregada_en: "2026-12-22T15:00:00Z", cerrada_por: "", cerrada_en: null,
  diferencia_estado: "", diferencia_label: "", diferencia_nota: "", diferencia_por: "",
};

describe("Comprobante", () => {
  it("dice qué falta mientras el material va en camino", () => {
    const c = datosComprobante(traspaso);
    expect(c.pesos).toEqual([["Entregado", "50 kg"], ["Recibido", "Falta"], ["Diferencia", "—"]]);
    expect(c.personas[1]).toEqual({ papel: "Recibe, Confección", nombre: "Falta que lo reciban", fecha: "" });
  });

  it("lo devuelto no figura como recibido", () => {
    const c = datosComprobante({ ...traspaso, estado: "devuelta", motivo: "Sin etiqueta", cerrada_por: "Elena", cerrada_en: "2026-12-22T15:10:00Z" });
    expect([c.estado.texto, c.pesos[1][1], c.motivo, c.personas[1].papel]).toEqual(["Devuelto", "0 kg", "Motivo de la devolución: sin etiqueta", "Devolvió, Confección"]);
  });

  it("una merma no tiene quien la reciba", () => {
    const c = datosComprobante({ ...traspaso, estado: "baja", origen: "Refilado", destino: "Merma", sigue: "", motivo_desvio: "Corte de orillas" });
    expect([c.pesos, c.personas.length, c.sigue]).toEqual([[["Desperdicio", "50 kg"]], 1, "Motivo: corte de orillas"]);
  });

  it("dice qué bobinas pasaron y cuál faltó", () => {
    const bobinas = [{ id: 1, numero: "1", kg: "104.00", llego: true }, { id: 2, numero: "2", kg: "103.38", llego: false }];
    expect(datosComprobante({ ...traspaso, bobinas }).bobinas).toBe("Bobinas 1 (104 kg), 2 (103,38 kg). No llegó: 2");
    expect(datosComprobante(traspaso).bobinas).toBe("");
    const muchas = Array.from({ length: 30 }, (_, i) => ({ id: i, numero: String(i + 1), kg: "100.00", llego: true }));
    expect(datosComprobante({ ...traspaso, bobinas: muchas }).bobinas).toMatch(/^Bobinas 1, 2, .* 29 y 30$/);
    expect(pdfComprobante({ ...traspaso, bobinas: muchas, observaciones: "Con cuidado" }).getNumberOfPages()).toBe(1);
  });

  it("entra en una sola media hoja carta aunque los textos sean largos", () => {
    const largo = "Producto con un nombre muy largo que ocupa varias líneas ".repeat(4);
    const doc = pdfComprobante({ ...traspaso, producto: largo, estado: "recibida", kg_recibidos: "48.00", kg_diferencia: "2.00", motivo: largo, observaciones: largo });
    expect(doc.getNumberOfPages()).toBe(1);
    expect([doc.internal.pageSize.getWidth(), doc.internal.pageSize.getHeight()].map(Math.round)).toEqual([216, 140]);
  });
});

describe("Nota NEPA", () => {
  const nota: Comprobante = {
    ...traspaso, numero: "NEPA-00055", origen: "Refilado", destino: "Almacenes", sigue: "", es_nepa: true, cliente: "Cliente Sur", pedido: "PED-115", kg: "400.00", bultos: 16,
    estado: "recibida", kg_recibidos: "395.00", kg_diferencia: "5.00", motivo: "La balanza marca distinto", diferencia_estado: "pendiente", cerrada_por: "Nora", cerrada_en: "2026-12-26T19:40:00Z",
    almacenes: { aceptado: "895.00", objetivo: "1200.00" },
  };

  it("lleva pedido, cliente y cuánto aceptó Almacenes", () => {
    const c = datosComprobante(nota);
    expect([c.titulo, c.estado.texto, c.aceptado, c.motivo, c.aclaracion]).toEqual([
      "Nota de entrega de producto terminado", "Diferencia por aclarar", "Almacenes ya aceptó 895 de los 1.200 kg de este ID", "Motivo de la diferencia: la balanza marca distinto", "Por aclarar",
    ]);
    expect(c.datos.map(([nombre, valor]) => `${nombre} ${valor}`)).toEqual(["Pedido PED-115", "Cliente Cliente Sur", "ID OT-00005", "Rollos 16 rollos", "Producto Bolsa", "Visto bueno de Calidad Ana"]);
    expect(pdfComprobante(nota).getNumberOfPages()).toBe(1);
  });

  it("dice cómo se aclaró y quién rechazó", () => {
    expect(datosComprobante({ ...nota, diferencia_estado: "retornada", diferencia_nota: "Estaba en la mesa", diferencia_por: "Raúl" }).aclaracion).toBe("Aclarado, volvieron a Refilado: estaba en la mesa (Raúl)");
    const c = datosComprobante({ ...nota, estado: "devuelta", kg_recibidos: null, kg_diferencia: null, diferencia_estado: "", motivo: "Sin etiqueta" });
    expect([c.estado.texto, c.motivo, c.personas[1].papel, c.aclaracion]).toEqual(["Rechazada", "Motivo del rechazo: sin etiqueta", "Rechazó, Almacenes", ""]);
  });
});

describe("Textos de WIP", () => {
  it("dice la fecha según el día de La Paz", () => {
    const ahora = new Date("2026-12-28T15:00:00Z");
    expect([cuando("2026-12-28T04:30:00Z", ahora), cuando("2026-12-28T03:30:00Z", ahora), cuando("2026-12-20T20:10:00Z", ahora)]).toEqual(["hoy 00:30", "ayer 23:30", "20/12/2026, 16:10"]);
  });

  it("cuenta rollos o paquetes", () => {
    expect([textoBultos({ bultos: 1, origen: "Extrusión" }), textoBultos({ bultos: 3, origen: "Confección" }), textoBultos({ bultos: null, origen: "Extrusión" })]).toEqual(["1 rollo", "3 paquetes", ""]);
    expect(["12", "0", "1,5", "", "dos"].map(leerBultos)).toEqual([12, null, null, null, null]);
  });

  it("conserva los enlaces de antes", () => {
    expect(["entregas", "movimientos", "kardex", "area", null, "x"].map(leerVista)).toEqual(["pasar", "comprobantes", "recorrido", "area", "pasar", "pasar"]);
  });
});
