import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";

import type { Entrega } from "../../wip/wip.types";
import type { AreaReporte, Renglon, ReporteId } from "./reporte.types";

const http = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn() }));
vi.mock("@/api/api.config", () => ({ default: http, api: http }));

import EjecucionPage from "../EjecucionPage";
import { avance, descuadre, duracion, observaciones, parada, saldoArea } from "./reporte.model";
import { pdfReporte } from "./reporte-pdf";

const maquina = (id: number, codigo: string) => ({ id, codigo, nombre: codigo, estado: "operativo" });
const renglon = (extra: Partial<Renglon> = {}): Renglon => ({
  fecha: "2026-12-26", turno: "Diurno", operadores: "Luis Rojas", bultos: 5, unidades: null, kg: "208.40", no_conforme: "0.00", desperdicio: "6.20", ...extra,
});
const traspaso = (extra: Partial<Entrega> = {}): Entrega => ({
  id: 32, numero: "WIP-00032", orden_produccion: { id: 5, numero: "OT-00005" }, cliente: "", producto: "Bolsa", origen: "Extrusión", destino: "Confección",
  es_nepa: false, sin_procesar: false, motivo_desvio: "", kg: "165.90", bultos: 4, kg_recibidos: "164.70", kg_diferencia: "1.20", estado: "recibida", estado_label: "Recibida",
  es_apertura: false, calidad_por: "Rosa", observaciones: "", motivo: "La balanza marca distinto", entregada_por: "Luis", entregada_en: "2026-12-27T23:20:00Z", cerrada_por: "Ana",
  cerrada_en: "2026-12-28T11:15:00Z", diferencia_estado: "", diferencia_label: "", diferencia_nota: "", diferencia_por: "", ...extra,
});
const area = (extra: Partial<AreaReporte> = {}): AreaReporte => ({
  id: 1, clave: "extrusion", etapa: "Extrusión", estado: "completada", equipo: maquina(3, "EXT-03"), maquina_programada: maquina(1, "EXT-01"),
  iniciada_en: "2026-12-26T11:10:00Z", finalizada_en: "2026-12-27T22:50:00Z", detenida: false, unidades_producidas: null, destino: "Confección",
  calidad: { resultado: "aprobado", observaciones: "", usuario: "Rosa Vela", fecha: "2026-12-27T22:55:00Z" },
  kg_recibido: "640.00", kg_producido: "208.40", kg_no_conforme: "0.00", kg_desperdicio: "6.20", desperdicio_tipos: [{ tipo: "color_malo", nombre: "Color malo", kg: "6.20" }], kg_por_entregar: "0.00", kg_por_procesar: null,
  produccion: [renglon()], traspasos: [traspaso()], paradas: [{ id: 1, motivo: "Cambio de malla", inicio: "2026-12-26T15:00:00Z", fin: "2026-12-26T15:25:00Z", minutos: 25, usuario: "" }], notas: [], ...extra,
});
const confeccion = area({
  id: 2, clave: "confeccion", etapa: "Confección", estado: "en_proceso", equipo: maquina(9, "CONF-04"), maquina_programada: null, finalizada_en: null, unidades_producidas: "2500.00", destino: "Almacenes",
  calidad: null, kg_recibido: "164.70", kg_producido: "102.30", kg_desperdicio: "2.00", desperdicio_tipos: [{ tipo: "recorte", nombre: "Recorte", kg: "2.00" }], kg_por_entregar: "102.30", kg_por_procesar: "60.40",
  produccion: [renglon({ operadores: "", turno: "", kg: "102.30", desperdicio: "2.00", no_conforme: "3.00" })], traspasos: [], paradas: [],
});
const reporte = (extra: Partial<ReporteId> = {}): ReporteId => ({
  orden_produccion: { id: 5, numero: "OT-00005", estado: "en_proceso" }, pedido: { id: 2, numero: "PED-2", cliente: "Cliente Andino", fecha_entrega: "2026-12-31" },
  producto: { detalle_id: 3, nombre: "Bolsa", medida: "40×60", material: "pebd", unidad: "bolsa" }, objetivo: "15000", kg_objetivo: "600.00", ruta: ["Extrusión", "Confección"],
  paso: "producir", paso_label: "En producción", generado_en: "2026-12-28T18:30:00Z", kg_terminado: "102.30", kg_falta: "497.70", porcentaje: 17.1, kg_almacenes: "0.00",
  cuadre: { entrada: "640.00", es_mezcla: true, sin_cuadrar: "0.00", partes: [{ clave: "area", nombre: "En Confección", kg: "162.70" }, { clave: "desperdicio", nombre: "Desperdicio", kg: "8.20" }, { clave: "sobrante", nombre: "Mezcla sin usar", kg: "425.40" }] },
  desperdicio_tipos: [{ tipo: "color_malo", nombre: "Color malo", kg: "6.20" }, { tipo: "recorte", nombre: "Recorte", kg: "2.00" }],
  areas: [area(), confeccion], ...extra,
});

function abrir(datos: ReporteId, url = "/produccion/ejecucion?id=5&vista=reporte") {
  http.get.mockImplementation((ruta: string) => Promise.resolve(ruta.endsWith("/reporte/") ? datos : { puede_gestionar: true, puede_ejecutar: true, ids: [] }));
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={client}><MemoryRouter initialEntries={[url]}><EjecucionPage /></MemoryRouter></QueryClientProvider>);
}

describe("Reporte de producción", () => {
  it("muestra cuánto falta, dónde están los kg y lo de cada área", async () => {
    abrir(reporte());
    expect(await screen.findByRole("heading", { level: 1 })).toHaveTextContent("OT-00005 · Bolsa · 40×60");
    expect(http.get).toHaveBeenCalledWith("/produccion/ejecucion/5/reporte/");
    expect(screen.getByRole("region", { name: "Cuánto falta" })).toHaveTextContent("497,70 kgVan 102,30 de 600,00 kg pedidos, el 17 %.Almacenes todavía no recibió nada.");
    expect(within(screen.getByRole("region", { name: "Dónde están los kg" })).getAllByRole("listitem").map(x => x.textContent))
      .toEqual(["En Confección162,70 kg", "Desperdicio8,20 kg", "Mezcla sin usar425,40 kg"]);
    expect(screen.getByRole("region", { name: "Dónde están los kg" })).toHaveTextContent("Desperdicio por tipo. Color malo, a reciclaje: 6,20 kg · Recorte: 2,00 kg");
    const extrusion = screen.getByRole("region", { name: "Extrusión" });
    for (const texto of ["programada en EXT-01", "26/12 07:10 a 27/12 18:50", "25 min", "cambio de malla", "Aprobado, Rosa Vela", "Desperdicio. Color malo, a reciclaje: 6,20 kg", "1,20 menos", "Sobraron 425,40 kg de mezcla."]) {
      expect(extrusion).toHaveTextContent(texto);
    }
    const conf = screen.getByRole("region", { name: "Confección" });
    for (const texto of ["Sin anotar", "3,00 no conformes", "2.500", "Todavía no entregó nada.", "60,40 kg por trabajar y 102,30 kg listos para entregar"]) expect(conf).toHaveTextContent(texto);
  });

  it("deja ver una sola área y el comprobante de un traspaso", async () => {
    abrir(reporte());
    await userEvent.click(await screen.findByRole("button", { name: "Extrusión" }));
    expect(screen.queryByRole("region", { name: "Confección" })).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "WIP-00032" }));
    expect(screen.getByText(/Motivo de la diferencia: la balanza marca distinto/)).toBeVisible();
    expect(screen.getByRole("link", { name: /Abrir el comprobante/ })).toHaveAttribute("href", "/produccion/wip?vista=comprobante&wip=32");
    await userEvent.click(screen.getByRole("button", { name: "WIP-00032" }));
    expect(screen.queryByRole("link", { name: /Abrir el comprobante/ })).toBeNull();
  });

  it("un ID sin ruta lo dice en lugar de mostrar tablas vacías", async () => {
    abrir(reporte({ areas: [], cuadre: null, desperdicio_tipos: [], kg_terminado: "0.00", paso: "crear_ruta" }));
    expect(await screen.findByText(/Todavía no tiene ruta/)).toBeVisible();
    expect(screen.getByText("Todavía no entró material.")).toBeVisible();
  });
});

describe("textos del reporte", () => {
  it("paradas, saldo y descuadre", () => {
    expect([duracion(0), duracion(60), duracion(85)]).toEqual(["0 min", "1 h", "1 h 25 min"]);
    const abierta = { id: 2, motivo: "Corte de luz", inicio: "2026-12-28T15:00:00Z", fin: null, minutos: null, usuario: "" };
    expect(parada([abierta]).total).toBe("detenida ahora");
    expect(parada([...area().paradas, abierta])).toEqual({ total: "25 min, detenida ahora", motivos: "cambio de malla, corte de luz" });
    expect(saldoArea(area({ kg_por_procesar: "-4.00" }), 0)).toContain("Se anotaron 4,00 kg más");
    expect(saldoArea(area({ kg_por_entregar: null }), 0)).toContain("sin peso");
    expect(descuadre(reporte({ cuadre: { ...reporte().cuadre!, sin_cuadrar: "-10.00" } }))).toContain("10,00 kg más de los que entraron");
  });

  it("dice cuánta mezcla faltó en el camino", () => {
    const r = reporte({ mezcla_faltante: [{ kg: "5.00", referencia: "SAL-00012", destino: "Extrusión", motivo: "Bolsa rota" }] });
    expect(observaciones(r)[0]).toBe("SAL-00012: faltaron 5,00 kg de mezcla al llegar a Extrusión, bolsa rota.");
  });

  it("al terminar dice cuánto se hizo, y sin peso no inventa kg", () => {
    expect(avance(reporte({ paso: "completada", kg_terminado: "602.40", porcentaje: 100.4, kg_almacenes: "602.40" })))
      .toEqual({ titulo: "Terminado", valor: "602,40 kg", detalle: "Se hicieron 602,40 de 600,00 kg pedidos, el 100\u00a0%.", almacenes: "Almacenes recibió 602,40 kg." });
    expect(avance(reporte({ kg_objetivo: null, kg_falta: null })).valor).toBe("Sin peso");
  });

  it("las observaciones juntan diferencias, paradas, máquina y notas", () => {
    expect(observaciones(reporte({ areas: [area({ notas: ["Limpieza de color"] })] }))).toEqual([
      "Extrusión estaba programada en EXT-01 y se hizo en EXT-03.", "WIP-00032: llegaron 1,20 kg menos, la balanza marca distinto.",
      "Paradas de Extrusión: 26/12 cambio de malla, 25 min.", "Extrusión: Limpieza de color",
    ]);
  });
});

describe("impresión", () => {
  const texto = (r: ReporteId) => pdfReporte(r).output();

  it("un ID normal entra en una hoja carta con las tres firmas", () => {
    const doc = pdfReporte(reporte());
    expect(doc.getNumberOfPages()).toBe(1);
    expect([doc.internal.pageSize.getWidth(), doc.internal.pageSize.getHeight()].map(Math.round)).toEqual([216, 279]);
    for (const firma of ["Vo. Bo. Producci", "Almacenes", "Vo. Bo. Administraci", "Hoja 1 de 1"]) expect(texto(reporte())).toContain(firma);
  });

  it("imprime los kilos de cada tipo de desperdicio", () => {
    expect(texto(reporte())).toContain("Desperdicio por tipo. Color malo, a reciclaje: 6,20 kg \xb7 Recorte: 2,00 kg");
    expect(texto(reporte({ desperdicio_tipos: [] }))).not.toContain("por tipo");
  });

  it("uno largo pasa de hoja y repite los títulos de la tabla", () => {
    const largo = reporte({ areas: [area({ produccion: Array.from({ length: 80 }, (_, i) => renglon({ operadores: `Operador ${i}` })) })] });
    expect(pdfReporte(largo).getNumberOfPages()).toBe(2);
    expect(texto(largo).match(/\(Operador\)/g)).toHaveLength(2);
    expect(texto(largo)).toContain("Operador 79");
  });
});
