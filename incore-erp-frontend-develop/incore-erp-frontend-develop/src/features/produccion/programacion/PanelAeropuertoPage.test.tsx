import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type { PanelArea, TrabajoPanel } from "./programacion.types";

const api = vi.hoisted(() => ({ areas: vi.fn(), panel: vi.fn() }));
vi.mock("./programacion.api", () => ({ programacionApi: api }));

import PanelAeropuertoPage from "./PanelAeropuertoPage";

const maquina = (id: number, codigo: string) => ({ id, codigo, nombre: codigo, estado: "operativo" });
const trabajo = (extra: Partial<TrabajoPanel> = {}): TrabajoPanel => ({
  id: 1, equipo: maquina(11, "EXT-01"), equipo_real: null, orden_produccion: { id: 1, numero: "OT-1", estado: "en_proceso" }, pedido: null, producto: null,
  posicion: 1, arrastre: false, kg_habilitados: "200.00", kg_hechos: "50.00", kg_saldo: "150.00", destino: "Confección",
  material: { estado: "parcial", estado_label: "Parcial", kg_disponibles: "100.00", kg_en_transito: "50.00" }, ...extra,
});
const panel = (extra: Partial<PanelArea> = {}): PanelArea => ({
  area: { id: 1, nombre: "Extrusión" }, jornada: "2026-12-22", jornada_etiqueta: "",
  cronograma: { id: 50, numero: 100, version: 0 }, trabajos: [trabajo()], siguientes: [], completados: [],
  maquinas_libres: [maquina(12, "EXT-02")], ...extra,
});

function abrir(url = "/produccion/panel") {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(<QueryClientProvider client={client}><MemoryRouter initialEntries={[url]}><PanelAeropuertoPage /></MemoryRouter></QueryClientProvider>);
  return client;
}

describe("PanelAeropuertoPage", () => {
  beforeEach(() => {
    api.areas.mockReset().mockResolvedValue({
      areas: [{ id: 2, nombre: "Confección", maquinas: [] }, { id: 1, nombre: "Extrusión", maquinas: [] }],
      jornada_operativa: "2026-12-22", puede_programar: false,
    });
    api.panel.mockReset().mockResolvedValue(panel());
  });

  it("abre Extrusión con los kg, el material y el destino de cada trabajo", async () => {
    abrir();
    const tabla = await screen.findByRole("table", { name: "Trabajos activos" });
    expect(api.panel).toHaveBeenCalledWith(1);
    for (const texto of ["EXT-01", "OT-1", "200,0", "50,0", "150,0", "Parcial", "100,0 kg en el área · 50,0 kg en camino", "Confección"]) {
      expect(within(tabla).getByText(texto)).toBeInTheDocument();
    }
    expect(screen.getByText(/Máquinas libres: EXT-02/)).toBeInTheDocument();
  });

  it("avisa si el ID se trabaja en otra máquina", async () => {
    api.panel.mockResolvedValue(panel({ trabajos: [trabajo({ equipo_real: maquina(12, "EXT-02") })], maquinas_libres: [] }));
    abrir();
    expect(await screen.findByText("Se trabaja en EXT-02")).toBeInTheDocument();
  });

  it("cambia de área y respeta la de la URL", async () => {
    abrir("/produccion/panel?area=2");
    await waitFor(() => expect(api.panel).toHaveBeenCalledWith(2));
    await userEvent.click(screen.getByRole("button", { name: "Extrusión" }));
    await waitFor(() => expect(api.panel).toHaveBeenLastCalledWith(1));
  });

  it("si falla la actualización conserva los datos y avisa", async () => {
    const client = abrir();
    await screen.findByText("OT-1");
    api.panel.mockRejectedValue(new Error("Network Error"));
    await client.refetchQueries({ queryKey: ["produccion", "programacion", "panel"] });
    expect(await screen.findByRole("alert")).toHaveTextContent(/Sin conexión con el sistema\. Datos de las \d\d:\d\d/);
    expect(screen.getByText("OT-1")).toBeInTheDocument();
  });

  it("sin cronograma vigente lo dice", async () => {
    api.panel.mockResolvedValue(panel({ cronograma: null, trabajos: [] }));
    abrir();
    expect(await screen.findByText(/Sin cronograma vigente/)).toBeInTheDocument();
    expect(screen.queryByText(/sin trabajo habilitado/)).not.toBeInTheDocument();
  });
});
