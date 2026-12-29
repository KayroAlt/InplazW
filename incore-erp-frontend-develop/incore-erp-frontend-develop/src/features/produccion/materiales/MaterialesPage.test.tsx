import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

const api = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn(), patch: vi.fn() }));
vi.mock("@/api/api.config", () => ({ api }));

import MaterialesPage from "./MaterialesPage";
import { costoMezcla, describirCargas, dividirEnCargas, leerKilos, leerNumero, leerVista, repartir } from "./materiales.model";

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
    "distribucion/": { ...JEFE, puede_recibir: false, puede_devolver: false, puede_recibir_devolucion: false, entregas: [], devoluciones: [], consumos: [] },
    "/inventario/tintas/": { puede_pedir: false, puede_entregar: true, articulos: [], pedidos: [], devoluciones: [], movimientos: [] },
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
    expect(describirCargas([250, 250, 100])).toBe("2 cargas de 250 kg y una de 100 kg");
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

  it("lee los miles con punto, como se muestran", () => {
    expect(leerKilos("1.250")).toBe(1250);
    expect(leerKilos("1.250,5")).toBe(1250.5);
    expect(leerKilos("0.125")).toBe(0.125);
    expect(leerKilos("12.5")).toBe(12.5);
    expect(leerKilos("-3")).toBeNull();
  });

  it("lleva los enlaces de antes a su pestaña nueva", () => {
    expect(["mezclas", "ordenes", "ejecucion", "distribucion", "kardex", "materias", "tintas", null].map(leerVista))
      .toEqual(["recetas", "hoy", "hoy", "hoy", "hoy", "materias", "tintas", "hoy"]);
  });
});

describe("MaterialesPage", () => {
  const tarjeta = async (nombre: string) => within(await screen.findByRole("article", { name: nombre }));
  const opcion = async (user: ReturnType<typeof userEvent.setup>, nombre: string) => {
    await user.click(await screen.findByText("Más opciones"));
    await user.click(screen.getByRole("button", { name: nombre }));
  };

  it("muestra «—» sin costo y no ofrece cambiarlo al Jefe", async () => {
    const user = userEvent.setup();
    abrir("materias");
    await opcion(user, "Precios por kg y tabla completa");
    const fila = screen.getByText("BD-RT", { selector: "td" }).closest("tr")!;
    expect(within(fila).getByText("—", { selector: "td:nth-child(9)" })).toBeInTheDocument();
    expect(within(fila).getByRole("button", { name: "Ficha de BD-RT" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Precio de BD-RT" })).not.toBeInTheDocument();
  });

  it("anota una entrada sin precio y la primera cantidad", async () => {
    const user = userEvent.setup();
    abrir("materias");
    await user.click(await screen.findByRole("button", { name: "Entró más Material BD-C" }));
    expect(screen.queryByLabelText(/^Precio/)).not.toBeInTheDocument();
    await user.type(screen.getByLabelText(/¿Cuántos kg entraron/), "1.500,5");
    await user.click(screen.getByRole("button", { name: "Guardar" }));
    expect(api.post).toHaveBeenCalledWith(`${BASE}materias-primas/1/ingreso/`, { kg: "1500.5", costo_kg: null, observaciones: "" });
    await user.click(await screen.findByRole("button", { name: "Corregir cantidad de Material BD-RT" }));
    await user.type(screen.getByLabelText(/Kg que contaste/), "0");
    await user.click(screen.getByRole("button", { name: "Guardar" }));
    expect(api.post).toHaveBeenCalledWith(`${BASE}materias-primas/2/conteo/`, { kg_contados: "0", motivo: "Saldo inicial" });
  });

  it("corregir una cantidad ya contada exige el motivo", async () => {
    const user = userEvent.setup();
    respuestas["materias-primas/"] = { ...JEFE, materias_primas: [{ ...materia(1, "BD-C", "otro", null), saldo_kg: "400.000" }] };
    abrir("materias");
    await user.click(await screen.findByRole("button", { name: "Corregir cantidad de Material BD-C" }));
    await user.type(screen.getByLabelText(/Kg que contaste/), "390");
    expect(screen.getByText("Son 10 kg menos de lo que dice el sistema.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Guardar" })).toBeDisabled();
    await user.click(screen.getByRole("button", { name: "Se contó todo" }));
    await user.click(screen.getByRole("button", { name: "Guardar" }));
    expect(api.post).toHaveBeenCalledWith(`${BASE}materias-primas/1/conteo/`, { kg_contados: "390", motivo: "Se contó todo" });
  });

  it("avisa lo que hay que reponer y lo que no alcanza para preparar", async () => {
    const user = userEvent.setup();
    const virgen = { ...materia(1, "BD-C", "otro", "30.0000"), saldo_kg: "400.000", comprometido_kg: "100.000", inventario_minimo: "350.000" };
    respuestas["materias-primas/"] = { ...JEFE, materias_primas: [virgen, materia(2, "BD-RT", "R", null)] };
    abrir("materias");
    expect(await screen.findByText("Queda poco")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Por reponer (1)" }));
    expect(screen.queryByRole("article", { name: "Material BD-RT" })).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /^Mezclas de hoy/ }));
    // 600 kg al 60 % son 360 y hay 300 libres. La otra materia nunca se contó: no avisa.
    expect((await tarjeta("BD NATURAL C/REP R40MB0")).getByRole("note")).toHaveTextContent("No alcanza: Material BD-C (hay 400 kg y faltan 60).");
  });

  it("agrupa las recetas y solo Costos cambia el costo oficial", async () => {
    const user = userEvent.setup();
    abrir("mezclas");
    const boton = await screen.findByRole("button", { name: "BD NATURAL C/REP" });
    expect(screen.getByText("BD NATURAL C/REP R40MB0")).toBeInTheDocument();
    await user.click(boton);
    expect(screen.queryByText("BD NATURAL C/REP R40MB0")).not.toBeInTheDocument();
    await opcion(user, "Costo oficial y nombre de cada material");
    expect(screen.queryByLabelText("Costo oficial de BD NATURAL C/REP")).not.toBeInTheDocument();
  });

  it("cambia cómo se calcula el costo oficial", async () => {
    const user = userEvent.setup();
    respuestas["mezclas/"] = { ...JEFE, puede_cambiar_costos: true, generales: [general], mezclas: [mezcla] };
    abrir("recetas");
    await opcion(user, "Costo oficial y nombre de cada material");
    await user.selectOptions(screen.getByLabelText("Costo oficial de BD NATURAL C/REP"), "maximo");
    expect(api.post).toHaveBeenCalledWith(`${BASE}generales/4/politica/`, { politica_costo: "maximo" });
  });

  it("solo guarda una receta que suma 100 %", async () => {
    const user = userEvent.setup();
    abrir("recetas");
    await user.click(await screen.findByRole("button", { name: "Nueva receta" }));
    await user.type(screen.getByLabelText(/^Material y color/), "BD NATURAL");
    await user.click(await screen.findByRole("button", { name: /Material BD-C/ }));
    await user.click(screen.getByRole("button", { name: /Material BD-RT/ }));
    await user.type(screen.getByRole("textbox", { name: /Material BD-C/ }), "60");
    const reciclado = screen.getByRole("textbox", { name: /Material BD-RT/ });
    await user.type(reciclado, "39");
    const guardar = screen.getByRole("button", { name: "Guardar receta" });
    await user.click(guardar);
    expect(screen.getByRole("alert")).toHaveTextContent("Los porcentajes deben sumar 100%.");
    expect(api.post).not.toHaveBeenCalled();
    await user.clear(reciclado);
    await user.type(reciclado, "40");
    expect(screen.getByText("BD NATURAL R40MB0")).toBeInTheDocument();
    await user.click(guardar);
    expect(api.post).toHaveBeenCalledWith(`${BASE}mezclas/`, {
      nombre: "BD NATURAL", activo: true, componentes: [{ materia_prima: 1, porcentaje: "60" }, { materia_prima: 2, porcentaje: "40" }],
    });
  });

  it("empieza a preparar lo que falta, en cargas, y no deja pasarse", async () => {
    const user = userEvent.setup();
    abrir("hoy");
    const receta = await tarjeta("BD NATURAL C/REP R40MB0");
    expect(receta.getByText("Para OT-00005. Falta preparar 600 kg: 2 cargas de 250 kg y una de 100 kg.")).toBeInTheDocument();
    await user.click(receta.getByRole("button", { name: /^Preparar 600 kg/ }));
    const kilos = screen.getByLabelText(/^Kg de mezcla/);
    await user.clear(kilos);
    await user.type(kilos, "601");
    await user.click(screen.getByRole("button", { name: "Empezar" }));
    expect(screen.getByRole("alert")).toHaveTextContent("Como máximo 600 kg.");
    expect(api.post).not.toHaveBeenCalled();
    await user.clear(kilos);
    await user.type(kilos, "600");
    await user.click(screen.getByRole("button", { name: "Empezar" }));
    expect(api.post).toHaveBeenCalledWith(`${BASE}ordenes/`, { fecha: "2026-12-22", lineas: [{ mezcla: 7, kg: "600" }] });
  });

  it("asigna la receta elegida al trabajo", async () => {
    const user = userEvent.setup();
    const necesidades = respuestas["necesidades/"] as { ids: object[] };
    respuestas["necesidades/"] = { ...necesidades, ids: [{ ...necesidades.ids[0], mezcla: null }], mezclas: [] };
    abrir("ordenes");
    await user.click(await screen.findByRole("button", { name: "Elegir receta OT-00005" }));
    await user.click(screen.getByRole("button", { name: /BD NATURAL C\/REP R40MB0/ }));
    await user.click(screen.getByRole("button", { name: "Usar esta receta" }));
    expect(api.post).toHaveBeenCalledWith(`${BASE}necesidades/asignar/`, { orden_produccion: 5, mezcla: 7 });
    expect(await screen.findByRole("status")).toHaveTextContent("OT-00005 ya tiene receta");
  });

  it("termina la carga solo con todo marcado y hasta 250 kg", async () => {
    const user = userEvent.setup();
    respuestas["ordenes/"] = { ...JEFE, capacidad_kg: "250.000", ordenes: [orden([11])] };
    abrir("hoy");
    await user.click((await tarjeta("BD NATURAL C/REP R40MB0")).getByRole("button", { name: /^Preparar carga 1/ }));
    const peso = screen.getByLabelText(/¿Cuánto pesó en total/);
    const terminar = screen.getByRole("button", { name: "Terminar esta mezcla" });
    await user.type(peso, "249,5");
    await user.click(terminar);
    expect(screen.getByRole("alert")).toHaveTextContent("Falta marcar BD Recuperado natural.");
    respuestas["ordenes/"] = { ...JEFE, capacidad_kg: "250.000", ordenes: [orden([11, 12])] };
    await user.click(screen.getByRole("checkbox", { name: /BD Recuperado natural/ }));
    expect(api.post).toHaveBeenCalledWith(`${BASE}preparadas/21/alistar/`, { material: 12, listo: true });
    await user.clear(peso);
    await user.type(peso, "251");
    await user.click(terminar);
    expect(screen.getByRole("alert")).toHaveTextContent("Lo máximo por carga es 250 kg.");
    expect(api.post).toHaveBeenCalledTimes(1);
    await user.clear(peso);
    await user.type(peso, "249,5");
    await user.click(terminar);
    expect(api.post).toHaveBeenCalledWith(`${BASE}preparadas/21/finalizar/`, { kg_reales: "249.5", observaciones: "" });
  });

  it("avisa si el peso está lejos de lo previsto y deja corregirlo después", async () => {
    const user = userEvent.setup();
    respuestas["ordenes/"] = { ...JEFE, capacidad_kg: "250.000", ordenes: [orden([11, 12])] };
    abrir("hoy");
    await user.click((await tarjeta("BD NATURAL C/REP R40MB0")).getByRole("button", { name: /^Preparar carga 1/ }));
    await user.type(screen.getByLabelText(/¿Cuánto pesó en total/), "60");
    expect(screen.getByRole("note")).toHaveTextContent("Lo previsto era 250 kg y escribiste 60");
  });

  it("corrige el peso de una carga terminada con un motivo", async () => {
    const user = userEvent.setup();
    const hecha = orden([11, 12]);
    hecha.estado = "ejecutada";
    Object.assign(hecha.preparadas[0], { estado: "finalizada", kg_reales: "250.000", diferencia: "0.000" });
    respuestas["ordenes/"] = { ...JEFE, capacidad_kg: "250.000", ordenes: [hecha] };
    abrir("hoy");
    await user.click(await screen.findByRole("button", { name: "Cargas hechas y corregir su peso" }));
    await user.click(screen.getByRole("button", { name: "A001" }));
    await user.click(screen.getByRole("button", { name: "Corregir el peso de A001-1" }));
    await user.type(screen.getByLabelText(/Peso correcto/), "60");
    await user.click(screen.getByRole("button", { name: "Se escribió mal" }));
    await user.click(screen.getByRole("button", { name: "Corregir peso" }));
    expect(api.post).toHaveBeenCalledWith(`${BASE}preparadas/21/corregir-peso/`, { kg_reales: "60", motivo: "Se escribió mal" });
  });
});
