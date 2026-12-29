import { describe, expect, it } from "vitest";

import type { AvanceNepa, Entrega, ListoNepa, NotaNepa } from "../wip/wip.types";
import { conUnidades, estadoNota, faltaEnAlmacenes, leerVista, menosQueLoPedido, partesDe, plazo, revisar, textoDiferencia, textoUnidades, todo } from "./nepa.model";
import { pdfNota } from "./nota-pdf";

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

describe("Las tres cantidades de un ID", () => {
  const listo: ListoNepa = {
    orden_produccion: { id: 5, numero: "OT-5" }, pedido: "", cliente: "", producto: "Bolsa", fecha_entrega: null, operacion: 1, origen: "Confección", destino: "Almacenes", area_origen: null, motivo: "",
    kg: "250.00", requiere_visto_bueno: false, kg_objetivo: null, kg_aceptados: "0.00", kg_en_transito: "0.00", unidades: 5000, bultos: 5, terminado: true,
  };
  const abierto = { ...listo, terminado: false };

  it("propone todo lo anotado y, al bajar las unidades, lo que les toca", () => {
    expect(todo(listo)).toEqual({ unidades: "5.000", kg: "250", bultos: "5" });
    expect(conUnidades(abierto, todo(abierto), "2100")).toEqual({ unidades: "2100", kg: "105", bultos: "3" });
    expect(conUnidades(abierto, todo(abierto), "6000")).toEqual({ ...todo(abierto), unidades: "6000" });
    expect(todo({ ...listo, unidades: null, kg: null, bultos: null })).toEqual({ unidades: "", kg: "", bultos: "" });
  });

  it("un ID terminado sale completo o no sale", () => {
    expect(revisar(listo, todo(listo))).toEqual({ linea: { unidades: 5000, kg: "250.00", bultos: 5 } });
    const menos = revisar(listo, { unidades: "4900", kg: "245", bultos: "5" });
    expect([menos.linea, menos.corregir]).toEqual([null, "Ya terminó y sin entregar hay 5.000 bolsas y 250 kg: faltan 100 bolsas y 5 kg. Corrige lo anotado antes de entregar."]);
  });

  it("un ID abierto admite una parte, pero nunca más de lo anotado", () => {
    expect(revisar(abierto, { unidades: "4900", kg: "245", bultos: "5" })).toEqual({ linea: { unidades: 4900, kg: "245.00", bultos: 5 }, queda: "Entrega parcial: quedan 100 bolsas y 5 kg en el área." });
    expect(revisar(abierto, { unidades: "5000", kg: "250,5", bultos: "5" }).corregir).toBe("Sin entregar hay 5.000 bolsas y 250 kg. Si hay más, anótalo primero en Producción.");
    expect(revisar(abierto, { unidades: "10,5", kg: "2", bultos: "1" })).toEqual({ linea: null });
    expect(revisar(abierto, { ...todo(abierto), bultos: "" }).linea).toBeNull();
  });

  it("cuenta bolsas en Confección y bobinas en las demás áreas", () => {
    expect([textoUnidades(1, "Confección"), textoUnidades(1500, "Confección"), textoUnidades(1, "Extrusión"), textoUnidades(3, "Refilado")]).toEqual(["1 bolsa", "1.500 bolsas", "1 bobina", "3 bobinas"]);
  });
});

describe("Nota", () => {
  const linea: Entrega = {
    id: 1, numero: "NEPA-00007", orden_produccion: { id: 5, numero: "OT-00005" }, cliente: "Cliente Sur", producto: "Bolsa", origen: "Confección", destino: "Almacenes", es_nepa: true, sin_procesar: false,
    motivo_desvio: "", kg: "50.00", bultos: 2, unidades: 1000, kg_recibidos: null, kg_diferencia: null, estado: "en_transito", estado_label: "En tránsito", es_apertura: false, calidad_por: "Ana", observaciones: "",
    motivo: "", entregada_por: "Luis", entregada_en: "2026-12-22T15:00:00Z", cerrada_por: "", cerrada_en: null, diferencia_estado: "", diferencia_label: "", diferencia_nota: "", diferencia_por: "",
  };
  const nota: NotaNepa = {
    id: 7, numero: "NEPA-00007", turno: "Diurno", recibio: "", origen: "Confección", estado: "en_transito", es_apertura: false, calidad_por: "Ana", observaciones: "", motivo: "",
    entregada_por: "Luis", entregada_en: "2026-12-22T15:00:00Z", cerrada_por: "", cerrada_en: null, kg: "50.00", bultos: 2, lineas: [linea],
  };
  const faltaron: Entrega = { ...linea, estado: "recibida", kg_recibidos: "48.00", kg_diferencia: "2.00", motivo: "Falta un bulto", diferencia_estado: "pendiente" };

  it("dice cómo está, también las de antes con una diferencia", () => {
    expect([nota, { ...nota, estado: "recibida" as const }, { ...nota, estado: "devuelta" as const }, { ...nota, estado: "recibida" as const, lineas: [faltaron] }].map(n => estadoNota(n).texto))
      .toEqual(["Falta recibir", "Recibida", "No recibida", "Diferencia por aclarar"]);
    expect([textoDiferencia(linea), textoDiferencia(faltaron)]).toEqual(["", "Faltaron 2 kg de OT-00005, por aclarar. Falta un bulto"]);
    expect(textoDiferencia({ ...faltaron, diferencia_estado: "retornada", diferencia_nota: "Estaba en la mesa" })).toBe("Faltaron 2 kg de OT-00005, volvieron a Confección. Falta un bulto. Estaba en la mesa");
  });

  it("diez ID con textos largos caben en la media hoja oficio", () => {
    const largo = "Producto con un nombre muy largo que ocupa varias líneas ".repeat(6);
    const doc = pdfNota({ ...nota, observaciones: largo, estado: "recibida", recibio: largo, cerrada_por: "Nora", lineas: Array.from({ length: 10 }, (_, i) => ({ ...linea, id: i, producto: largo })) });
    expect([doc.getNumberOfPages(), Math.round(doc.internal.pageSize.getWidth()), Math.round(doc.internal.pageSize.getHeight())]).toEqual([1, 165, 216]);
    expect(pdfNota({ ...nota, bultos: null, lineas: [{ ...linea, unidades: null, bultos: null }] }).getNumberOfPages()).toBe(1);
  });
});
