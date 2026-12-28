import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

const api = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn(), patch: vi.fn() }));
vi.mock("@/api/api.config", () => ({ api }));

import MaterialesPage from "./MaterialesPage";

const BASE = "/inventario/mezclado/";
const NADIE = {
  puede_gestionar: false, puede_ver_costos: false, puede_cambiar_costos: false,
  puede_recibir: false, puede_devolver: false, puede_recibir_devolucion: false,
};
const orden = { id: 5, numero: "OT-00005" };
const mezcla = { id: 7, codigo: "MZ-0001", nombre: "BD NATURAL" };
const DATOS = {
  entregas: [{ id: 31, referencia: "SAL-00001", orden_produccion: orden, mezcla, kg: "200.000", fecha: "2026-12-22T14:00:00Z", entregado_por: "Ignacio", observaciones: "", recepcion: null }],
  devoluciones: [{
    id: 41, numero: "DEV-00001", orden_produccion: orden, mezcla, kg: "20.000", motivo: "Sobrante", estado: "pendiente", kg_recibidos: null,
    diferencia: null, nota_cierre: "", emitida_por: "Operador", emitida_en: "2026-12-22T15:00:00Z", cerrada_por: null, cerrada_en: null,
  }],
  consumos: [{
    orden_produccion: orden, mezcla, kg_entregado: "300.000", kg_en_transito: "200.000", kg_recibido: "100.000", kg_devuelto: "20.000",
    kg_consumo_real: "80.000", kg_registrado: "50.000", kg_en_area: "30.000", terminado: false,
  }],
};

function abrir(permisos: Partial<typeof NADIE>, datos: Partial<typeof DATOS> = {}) {
  const p = { ...NADIE, ...permisos };
  const respuestas: Record<string, unknown> = {
    "materias-primas/": { ...p, materias_primas: [] },
    "mezclas/": { ...p, mezclas: [{ ...mezcla, nombre_completo: "BD NATURAL R0MB0", activo: true, componentes: [] }] },
    "distribucion/": { ...p, ...DATOS, ...datos },
    "ordenes/": { ...p, capacidad_kg: "250.000", ordenes: [] },
    "/inventario/tintas/": { puede_pedir: false, puede_entregar: false, articulos: [], pedidos: [], devoluciones: [], movimientos: [] },
    "necesidades/": {
      fecha: "2026-12-22", hoy: "2026-12-22",
      ids: [{ orden_produccion: orden, pedido: null, producto: null, mezcla: 7, kg_por_procesar: "150", kg_entregados: "0", kg_por_suministrar: "150.000" }],
      mezclas: [{ mezcla: 7, kg_por_suministrar: "150.000", kg_disponibles: "90.000", kg_pendientes: "0", kg_por_preparar: "60.000" }],
    },
  };
  api.get.mockImplementation((url: string) => Promise.resolve(respuestas[url.replace(BASE, "")]));
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(<QueryClientProvider client={client}><MemoryRouter initialEntries={["/produccion/materiales?vista=distribucion"]}><MaterialesPage /></MemoryRouter></QueryClientProvider>);
}

beforeEach(() => {
  api.get.mockReset();
  api.post.mockReset().mockResolvedValue({});
});

describe("Trabajos de Extrusión", () => {
  it("el Jefe entrega hasta lo que hay y no confirma la llegada", async () => {
    const user = userEvent.setup();
    abrir({ puede_gestionar: true, puede_devolver: true }, { entregas: [] });
    await user.click(await screen.findByRole("button", { name: "Entregar parte OT-00005" }));
    const kilos = screen.getByLabelText(/¿Cuántos kg le llevas/);
    expect(kilos).toHaveValue("90");
    await user.clear(kilos);
    await user.type(kilos, "91");
    await user.click(screen.getByRole("button", { name: "Entregar" }));
    expect(screen.getByRole("alert")).toHaveTextContent("Como máximo 90 kg.");
    await user.clear(kilos);
    await user.type(kilos, "90");
    await user.click(screen.getByRole("button", { name: "Entregar" }));
    expect(api.post).toHaveBeenCalledWith(`${BASE}kardex/salida/`, { orden_produccion: 5, kg: "90", observaciones: "" });
    expect(screen.queryByRole("button", { name: /^Ya volvió/ })).not.toBeInTheDocument();
  });

  it("lo que va en camino solo lo confirma quien recibe", async () => {
    abrir({ puede_gestionar: true });
    expect(await screen.findByText("Van 200 kg. ¿Ya llegaron?")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Recibir OT-00005" })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Quitar esta entrega: OT-00005" })).toBeInTheDocument();
  });

  it("recibe todo con un toque", async () => {
    const user = userEvent.setup();
    abrir({ puede_recibir: true });
    await user.click(await screen.findByRole("button", { name: "Confirmar que llegó" }));
    await user.click(screen.getByRole("button", { name: "Sí, llegó todo" }));
    expect(api.post).toHaveBeenCalledWith(`${BASE}distribucion/31/recibir/`, { kg_recibidos: "200", motivo: "" });
  });

  it("recibe menos solo si indica el motivo", async () => {
    const user = userEvent.setup();
    abrir({ puede_recibir: true });
    await user.click(await screen.findByRole("button", { name: "Recibir OT-00005" }));
    await user.click(screen.getByRole("button", { name: "Llegó menos" }));
    const kilos = screen.getByLabelText(/Kg que llegaron/);
    const confirmar = screen.getByRole("button", { name: "Confirmar" });
    await user.type(kilos, "201");
    expect(confirmar).toBeDisabled();
    await user.click(screen.getByRole("button", { name: "Bolsa rota" }));
    await user.click(confirmar);
    expect(screen.getByRole("alert")).toHaveTextContent("Debe ser menos de 200 kg.");
    expect(api.post).not.toHaveBeenCalled();
    await user.clear(kilos);
    await user.type(kilos, "198,5");
    await user.click(confirmar);
    expect(api.post).toHaveBeenCalledWith(`${BASE}distribucion/31/recibir/`, { kg_recibidos: "198.5", motivo: "Bolsa rota" });
  });

  it("devuelve hasta lo que queda sin usar", async () => {
    const user = userEvent.setup();
    abrir({ puede_devolver: true });
    await user.click(await screen.findByRole("button", { name: "Devolver mezcla: OT-00005" }));
    const kilos = screen.getByLabelText(/Kg que devuelves/);
    await user.type(kilos, "31");
    await user.click(screen.getByRole("button", { name: "Cambió la mezcla" }));
    await user.click(screen.getByRole("button", { name: "Devolver" }));
    expect(screen.getByRole("alert")).toHaveTextContent("Como máximo 30 kg.");
    await user.clear(kilos);
    await user.type(kilos, "30");
    await user.click(screen.getByRole("button", { name: "Devolver" }));
    expect(api.post).toHaveBeenCalledWith(`${BASE}devoluciones/`, { orden_produccion: 5, kg: "30", motivo: "Cambió la mezcla" });
  });

  it("Almacenes confirma lo que vuelve", async () => {
    const user = userEvent.setup();
    abrir({ puede_recibir_devolucion: true });
    await user.click(await screen.findByRole("button", { name: "Ya volvió OT-00005" }));
    await user.click(screen.getByRole("button", { name: "Sí, volvió todo" }));
    expect(api.post).toHaveBeenCalledWith(`${BASE}devoluciones/41/recibir/`, { kg_recibidos: "20", motivo: "" });
    expect(screen.queryByRole("button", { name: /^No se devolvió/ })).not.toBeInTheDocument();
  });
});
