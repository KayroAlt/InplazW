import { describe, expect, it } from "vitest";

import type { AvanceNepa } from "../wip/wip.types";
import { faltaEnAlmacenes, leerVista, menosQueLoPedido, partesDe, plazo } from "./nepa.model";

const avance: AvanceNepa = {
  orden_produccion: { id: 5, numero: "OT-5", estado: "en_proceso" }, pedido: "PED-1", cliente: "Cliente Sur", producto: "Bolsa", fecha_entrega: null,
  kg_objetivo: "800.00", kg_aceptados: "500.00", kg_en_camino: "100.00", kg_por_aclarar: "5.00", kg_listos: "120.00", kg_en_proceso: "0.00", sin_mas_material: false, completo: false, notas: 3,
};
const partes = (extra: Partial<AvanceNepa>) => partesDe({ ...avance, ...extra }).map(p => [p.clave, p.kg]);

describe("Cuánto falta en Almacenes", () => {
  it("reparte el objetivo entre donde está cada kg", () => {
    expect(partes({})).toEqual([["almacenes", 500], ["camino", 100], ["aclarar", 5], ["listo", 120], ["sin", 75]]);
    expect(faltaEnAlmacenes(avance)).toBe(300);
  });

  it("si producción terminó, lo que no llegó al objetivo ya no se espera", () => {
    const termino = { ...avance, sin_mas_material: true };
    expect([partesDe(termino).some(p => p.clave === "sin"), faltaEnAlmacenes(termino)]).toEqual([false, 225]);
    expect([menosQueLoPedido(termino), menosQueLoPedido(avance), menosQueLoPedido({ ...termino, kg_objetivo: null })]).toEqual([75, 0, 0]);
    expect(faltaEnAlmacenes({ ...avance, kg_aceptados: "780.00", kg_en_camino: "0.00", kg_por_aclarar: "0.00", kg_listos: "0.00", completo: true })).toBe(0);
  });

  it("lo que otra área ya hizo está en proceso, no sin producir", () => {
    const enPlanta = { kg_aceptados: "0.00", kg_en_camino: "0.00", kg_por_aclarar: "0.00", kg_listos: "0.00", kg_en_proceso: "640.73" };
    expect(partes(enPlanta)).toEqual([["almacenes", 0], ["proceso", 640.73], ["sin", 159.27]]);
    expect(partes({ ...enPlanta, sin_mas_material: true })).toEqual([["almacenes", 0], ["proceso", 640.73]]);
  });

  it("al empezar dice que Almacenes no tiene nada, y sin peso no calcula", () => {
    expect(partes({ kg_aceptados: "0.00", kg_en_camino: "0.00", kg_por_aclarar: "0.00", kg_listos: "0.00" })).toEqual([["almacenes", 0], ["sin", 800]]);
    expect(faltaEnAlmacenes({ ...avance, kg_objetivo: null, kg_listos: null })).toBeNull();
  });

  it("marca en rojo lo atrasado, lo de hoy y lo de mañana", () => {
    const hoy = "2026-12-28";
    expect(["2026-12-27T00:00:00Z", "2026-12-29T00:00:00Z", "2026-12-30T00:00:00Z", null].map(f => plazo(f, hoy))).toEqual([
      { texto: "Atrasado, era el dom. 27/12", tono: "rechazado" }, { texto: "Para el mar. 29/12", tono: "rechazado" }, { texto: "Para el mié. 30/12", tono: "en_curso" }, { texto: "Sin fecha", tono: "neutral" },
    ]);
    expect(plazo("2026-12-27", hoy, true).tono).toBe("neutral");
  });

  it("conserva los enlaces de antes", () => {
    expect(["entregas", "historial", "avance", null, "x"].map(leerVista)).toEqual(["entregas", "notas", "avance", "entregas", "entregas"]);
  });
});
