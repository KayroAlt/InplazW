import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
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
    kg_consumo_real: "80.000", kg_registrado: "50.000", kg_en_area: "30.000",
  }],
};

function abrir(permisos: Partial<typeof NADIE>) {
  const p = { ...NADIE, ...permisos };
  const respuestas: Record<string, unknown> = {
    "materias-primas/": { ...p, materias_primas: [] },
    "mezclas/": { ...p, mezclas: [{ ...mezcla, nombre_completo: "BD NATURAL R0MB0", activo: true, componentes: [] }] },
    "distribucion/": { ...p, ...DATOS },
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

describe("Distribución", () => {
  it("el Jefe entrega hasta el saldo y no confirma la recepción", async () => {
    const user = userEvent.setup();
    abrir({ puede_gestionar: true, puede_devolver: true });
    await user.click(await screen.findByRole("button", { name: "Entregar a OT-00005" }));
    expect(screen.getByLabelText("Kg")).toHaveValue("90");
    await user.click(screen.getByRole("button", { name: "Registrar salida" }));
    expect(api.post).toHaveBeenCalledWith(`${BASE}kardex/salida/`, { orden_produccion: 5, kg: "90", observaciones: "" });
    expect(screen.queryByRole("button", { name: "Recibir SAL-00001" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Recibir DEV-00001" })).not.toBeInTheDocument();
  });

  it("el Operador recibe con diferencia solo si indica el motivo", async () => {
    const user = userEvent.setup();
    abrir({ puede_recibir: true, puede_devolver: true });
    await user.click(await screen.findByRole("button", { name: "Recibir SAL-00001" }));
    const kilos = screen.getByLabelText("Kg recibidos");
    const confirmar = screen.getByRole("button", { name: "Confirmar recepción" });
    await user.clear(kilos);
    await user.type(kilos, "201");
    expect(confirmar).toBeDisabled();
    await user.clear(kilos);
    await user.type(kilos, "198,5");
    expect(confirmar).toBeDisabled();
    await user.type(screen.getByLabelText(/Motivo de la diferencia/), "Bolsa rota");
    await user.click(confirmar);
    expect(api.post).toHaveBeenCalledWith(`${BASE}distribucion/31/recibir/`, { kg_recibidos: "198.5", motivo: "Bolsa rota" });
  });

  it("devuelve hasta lo que queda sin consumir", async () => {
    const user = userEvent.setup();
    abrir({ puede_devolver: true });
    const consumo = await screen.findByRole("region", { name: "Consumo por ID" });
    expect(within(consumo).getByText("80,000")).toBeInTheDocument();
    await user.click(within(consumo).getByRole("button", { name: "Devolver de OT-00005" }));
    await user.type(screen.getByLabelText("Motivo"), "Sobrante");
    await user.type(screen.getByLabelText("Kg por devolver"), "31");
    expect(screen.getByRole("button", { name: "Emitir devolución" })).toBeDisabled();
    await user.clear(screen.getByLabelText("Kg por devolver"));
    await user.type(screen.getByLabelText("Kg por devolver"), "30");
    await user.click(screen.getByRole("button", { name: "Emitir devolución" }));
    expect(api.post).toHaveBeenCalledWith(`${BASE}devoluciones/`, { orden_produccion: 5, kg: "30", motivo: "Sobrante" });
  });

  it("Almacenes recibe la devolución", async () => {
    const user = userEvent.setup();
    abrir({ puede_recibir_devolucion: true });
    await user.click(await screen.findByRole("button", { name: "Recibir DEV-00001" }));
    await user.click(screen.getByRole("button", { name: "Confirmar recepción" }));
    expect(api.post).toHaveBeenCalledWith(`${BASE}devoluciones/41/recibir/`, { kg_recibidos: "20", motivo: "" });
    expect(screen.queryByRole("button", { name: "Anular DEV-00001" })).not.toBeInTheDocument();
  });
});
