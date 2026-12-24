import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

const api = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn(), patch: vi.fn() }));
vi.mock("@/api/api.config", () => ({ api }));

import MaterialesPage from "./MaterialesPage";
import { costoMezcla, describirCargas, dividirEnCargas, leerNumero, repartir } from "./materiales.model";

const BASE = "/inventario/mezclado/";
const JEFE = { puede_gestionar: true, puede_ver_costos: true, puede_cambiar_costos: false };
const materia = (id: number, codigo: string, tipo: string, costo_kg: string | null) => ({
  id, codigo, nombre: `Material ${codigo}`, categoria: tipo === "R" ? "RECICLADO" : "VIRGEN", tipo, costo_kg, activo: true,
  subcategoria: "", color: "", marca: "", proveedor: "", unidad_medida: "kg", unidad_compra: "", unidad_venta: "", granel: "",
  cantidad_referencia: null, inventario_minimo: null, inventario_maximo: null, saldo_kg: null as string | null, comprometido_kg: "0.000",
});
const componentes = [
  { materia_prima: 1, codigo: "BD-C", nombre: "BD Convencional", porcentaje: "60.000", costo_kg: "30.0000" },
  { materia_prima: 2, codigo: "BD-RT", nombre: "BD Recuperado natural", porcentaje: "40.000", costo_kg: "18.0000" },
];
const mezcla = {
  id: 7, general: 4, codigo: "MZ-0001", nombre: "BD NATURAL C/REP", nombre_completo: "BD NATURAL C/REP R40MB0", activo: true, version: 1,
  sin_categoria: [], componentes, costo_kg: "25.2000", kg_disponibles: "0.000", usos: 0, kg_preparados: "0.000",
};
const general = {
  id: 4, nombre: "BD NATURAL C/REP", politica_costo: "promedio", costo_oficial: "25.2000",
  costos: { promedio: "25.2000", maximo: "25.2000", minimo: "25.2000", ultimo: null },
};
const orden = (alistados: number[]) => ({
  id: 3, numero: "A001", mezcla: { id: 7, codigo: "MZ-0001", nombre_completo: mezcla.nombre_completo }, estado: "programada",
  kg_previstos: "250.000", kg_reales: "0.000", fecha_programada: "2026-12-22", creado_en: "2026-12-22T12:00:00Z", creado_por: "Ignacio",
  observaciones: "", motivo_anulacion: "",
  materiales: [
    { id: 11, materia_prima: 1, codigo: "BD-C", nombre: "BD Convencional", color: "", porcentaje: "60.000", kg: "150.000", costo_kg: "30.0000" },
    { id: 12, materia_prima: 2, codigo: "BD-RT", nombre: "BD Recuperado natural", color: "", porcentaje: "40.000", kg: "100.000", costo_kg: "18.0000" },
  ],
  preparadas: [{
    id: 21, numero: 1, codigo: "A001-1", estado: "pendiente", kg_previstos: "250.000", kg_reales: null, diferencia: null,
    kg_materiales: ["150.000", "100.000"], alistados, observaciones: "", finalizada_por: null, finalizada_en: null,
  }],
});

let respuestas: Record<string, unknown>;
function abrir(vista: string, extra = "") {
  api.get.mockImplementation((url: string) => Promise.resolve(respuestas[url.replace(BASE, "")]));
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(<QueryClientProvider client={client}><MemoryRouter initialEntries={[`/produccion/materiales?vista=${vista}${extra}`]}><MaterialesPage /></MemoryRouter></QueryClientProvider>);
}

beforeEach(() => {
  api.get.mockReset();
  api.post.mockReset().mockResolvedValue({});
  api.patch.mockReset().mockResolvedValue({});
  respuestas = {
    "materias-primas/": { ...JEFE, materias_primas: [materia(1, "BD-C", "otro", "30.0000"), materia(2, "BD-RT", "R", null)] },
    "mezclas/": { ...JEFE, generales: [general], mezclas: [mezcla] },
    "ordenes/": { ...JEFE, capacidad_kg: "250.000", ordenes: [] },
    "necesidades/": {
      fecha: "2026-12-22", hoy: "2026-12-22",
      ids: [{
        orden_produccion: { id: 5, numero: "OT-00005", estado: "" }, pedido: null, producto: null, mezcla: 7,
        kg_por_procesar: "600.000", kg_entregados: "0.000", kg_por_suministrar: "600.000",
      }],
      mezclas: [{ mezcla: 7, kg_por_suministrar: "600.000", kg_disponibles: "0.000", kg_pendientes: "0.000", kg_por_preparar: "600.000" }],
    },
  };
});

describe("cálculo de preparadas", () => {
  it("divide en cargas de 250 kg", () => {
    expect(dividirEnCargas(600)).toEqual([250, 250, 100]);
    expect(dividirEnCargas(1000)).toEqual([250, 250, 250, 250]);
    expect(describirCargas([250, 250, 100], String)).toBe("2 × 250 kg + 100 kg");
  });

  it("reparte sin perder gramos", () => {
    expect(repartir(100, [33.333, 33.333, 33.334]).reduce((s, n) => s + n, 0)).toBeCloseTo(100, 6);
    expect(repartir(250, [60, 40])).toEqual([150, 100]);
  });

  it("no inventa el costo si falta uno y lee la coma decimal", () => {
    expect(costoMezcla(componentes)).toBeCloseTo(25.2);
    expect(costoMezcla([...componentes, { porcentaje: "1", costo_kg: null }])).toBeNull();
    expect(leerNumero("12,5")).toBe(12.5);
    expect(leerNumero("1.000,5")).toBeNull();
  });
});

describe("MaterialesPage", () => {
  it("muestra «—» sin costo y no ofrece cambiarlo al Jefe", async () => {
    abrir("materias");
    const fila = (await screen.findByText("BD-RT")).closest("tr")!;
    expect(within(fila).getByText("—", { selector: "td:nth-child(9)" })).toBeInTheDocument();
    expect(within(fila).getByRole("button", { name: "Editar BD-RT" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Costo de BD-RT" })).not.toBeInTheDocument();
  });

  it("registra un ingreso sin precio y el saldo inicial", async () => {
    const user = userEvent.setup();
    abrir("materias");
    await user.click(await screen.findByRole("button", { name: "Ingreso de BD-C" }));
    expect(screen.queryByLabelText(/^Precio/)).not.toBeInTheDocument();
    await user.type(screen.getByLabelText("Cantidad que entra (kg)"), "500,5");
    await user.click(screen.getByRole("button", { name: "Guardar ingreso" }));
    expect(api.post).toHaveBeenCalledWith(`${BASE}materias-primas/1/ingreso/`, { kg: "500.5", costo_kg: null, observaciones: "" });
    await user.click(await screen.findByRole("button", { name: "Contar BD-RT" }));
    await user.type(screen.getByLabelText("Cantidad contada (kg)"), "0");
    expect(screen.getByLabelText("Motivo")).toHaveValue("Saldo inicial");
    await user.click(screen.getByRole("button", { name: "Guardar conteo" }));
    expect(api.post).toHaveBeenCalledWith(`${BASE}materias-primas/2/conteo/`, { kg_contados: "0", motivo: "Saldo inicial" });
  });

  it("avisa lo que hay que reponer y lo que no alcanza para preparar", async () => {
    const user = userEvent.setup();
    const virgen = { ...materia(1, "BD-C", "otro", "30.0000"), saldo_kg: "400.000", comprometido_kg: "100.000", inventario_minimo: "350.000" };
    respuestas["materias-primas/"] = { ...JEFE, materias_primas: [virgen, materia(2, "BD-RT", "R", null)] };
    abrir("materias");
    expect(await screen.findByText("Bajo el mínimo")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Por reponer (1)" }));
    expect(screen.queryByText("BD-RT")).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Órdenes de preparada" }));
    await user.click(await screen.findByRole("button", { name: "Añadir" }));
    // 600 kg al 60 % son 360 y hay 300 libres. La otra materia nunca se contó: no avisa.
    expect(screen.getByRole("note")).toHaveTextContent("Faltan: Material BD-C, 60,000 kg.");
  });

  it("agrupa las composiciones y solo Costos cambia el costo oficial", async () => {
    const user = userEvent.setup();
    abrir("mezclas");
    const boton = await screen.findByRole("button", { name: "BD NATURAL C/REP" });
    expect(screen.queryByLabelText("Costo oficial de BD NATURAL C/REP")).not.toBeInTheDocument();
    expect(screen.getByText("BD NATURAL C/REP R40MB0")).toBeInTheDocument();
    await user.click(boton);
    expect(screen.queryByText("BD NATURAL C/REP R40MB0")).not.toBeInTheDocument();
  });

  it("cambia cómo se calcula el costo oficial", async () => {
    const user = userEvent.setup();
    respuestas["mezclas/"] = { ...JEFE, puede_cambiar_costos: true, generales: [general], mezclas: [mezcla] };
    abrir("mezclas");
    await user.selectOptions(await screen.findByLabelText("Costo oficial de BD NATURAL C/REP"), "maximo");
    expect(api.post).toHaveBeenCalledWith(`${BASE}generales/4/politica/`, { politica_costo: "maximo" });
  });

  it("solo guarda una mezcla que suma 100 %", async () => {
    const user = userEvent.setup();
    abrir("mezclas");
    await user.click(await screen.findByRole("button", { name: "Nueva mezcla" }));
    await user.type(screen.getByLabelText(/^Material general/), "BD NATURAL");
    await screen.findByRole("option", { name: /BD-C/ });
    await user.selectOptions(screen.getByLabelText("Materia prima 1"), "1");
    await user.type(screen.getByLabelText("Porcentaje 1"), "60");
    await user.click(screen.getByRole("button", { name: "Añadir materia prima" }));
    await user.selectOptions(screen.getByLabelText("Materia prima 2"), "2");
    await user.type(screen.getByLabelText("Porcentaje 2"), "39");
    const guardar = screen.getByRole("button", { name: "Guardar mezcla" });
    expect(guardar).toBeDisabled();
    await user.clear(screen.getByLabelText("Porcentaje 2"));
    await user.type(screen.getByLabelText("Porcentaje 2"), "40");
    expect(screen.getByText("BD NATURAL R40MB0")).toBeInTheDocument();
    await user.click(guardar);
    expect(api.post).toHaveBeenCalledWith(`${BASE}mezclas/`, {
      nombre: "BD NATURAL", activo: true, componentes: [{ materia_prima: 1, porcentaje: "60" }, { materia_prima: 2, porcentaje: "40" }],
    });
  });

  it("programa lo que falta en cargas y no deja pasarse", async () => {
    const user = userEvent.setup();
    api.post.mockResolvedValue({ ordenes: [{ numero: "A001" }] });
    abrir("ordenes");
    await user.click(await screen.findByRole("button", { name: "Añadir" }));
    expect(screen.getByText("2 × 250 kg + 100 kg")).toBeInTheDocument();
    expect(screen.getByRole("columnheader", { name: "Prep. 3" })).toBeInTheDocument();
    const kilos = screen.getByLabelText(/^Kg de/);
    await user.clear(kilos);
    await user.type(kilos, "601");
    expect(screen.getByRole("button", { name: "Guardar órdenes" })).toBeDisabled();
    await user.clear(kilos);
    await user.type(kilos, "600");
    await user.click(screen.getByRole("button", { name: "Guardar órdenes" }));
    expect(api.post).toHaveBeenCalledWith(`${BASE}ordenes/`, { fecha: "2026-12-22", lineas: [{ mezcla: 7, kg: "600" }] });
    expect(await screen.findByRole("status")).toHaveTextContent("A001");
  });

  it("asigna la mezcla elegida al ID", async () => {
    const user = userEvent.setup();
    const necesidades = respuestas["necesidades/"] as { ids: object[] };
    respuestas["necesidades/"] = { ...necesidades, ids: [{ ...necesidades.ids[0], mezcla: null }], mezclas: [] };
    abrir("ordenes");
    await user.selectOptions(await screen.findByLabelText("Mezcla de OT-00005"), "7");
    expect(api.post).toHaveBeenCalledWith(`${BASE}necesidades/asignar/`, { orden_produccion: 5, mezcla: 7 });
  });

  it("finaliza solo con todo alistado y hasta 250 kg", async () => {
    const user = userEvent.setup();
    respuestas["ordenes/"] = { ...JEFE, capacidad_kg: "250.000", ordenes: [orden([11])] };
    abrir("ejecucion", "&orden=3");
    await user.type(await screen.findByLabelText("Peso real (kg)"), "249,5");
    const finalizar = screen.getByRole("button", { name: "Finalizar" });
    expect(finalizar).toBeDisabled();
    respuestas["ordenes/"] = { ...JEFE, capacidad_kg: "250.000", ordenes: [orden([11, 12])] };
    await user.click(screen.getByRole("checkbox", { name: /BD Recuperado natural/ }));
    expect(api.post).toHaveBeenCalledWith(`${BASE}preparadas/21/alistar/`, { material: 12, listo: true });
    expect(await screen.findByText("2/2 alistados")).toBeInTheDocument();
    await user.clear(screen.getByLabelText("Peso real (kg)"));
    await user.type(screen.getByLabelText("Peso real (kg)"), "251");
    expect(screen.getByText("El máximo por preparada es 250 kg.")).toBeInTheDocument();
    await user.clear(screen.getByLabelText("Peso real (kg)"));
    await user.type(screen.getByLabelText("Peso real (kg)"), "249,5");
    await user.click(finalizar);
    expect(api.post).toHaveBeenCalledWith(`${BASE}preparadas/21/finalizar/`, { kg_reales: "249.5", observaciones: "" });
  });
});
