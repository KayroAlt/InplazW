import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { MaquinaPanel, PanelArea } from "./programacion.types";

const api = vi.hoisted(() => ({ areas: vi.fn(), panel: vi.fn() }));
vi.mock("./programacion.api", () => ({ programacionApi: api }));

import PanelAeropuertoPage from "./PanelAeropuertoPage";

const equipo = (id: number, codigo: string) => ({ id, codigo, nombre: codigo, estado: "operativo" });
const trabajo = (extra: Partial<NonNullable<MaquinaPanel["trabajo"]>> = {}): NonNullable<MaquinaPanel["trabajo"]> => ({
  orden_produccion: { id: 1, numero: "OT-1", estado: "en_proceso" }, producto: null, arrastre: false,
  kg_meta: "200.00", kg_hechos: "50.00", kg_faltan: "150.00", destino: "Confección", entrega: null,
  material: { estado: "listo", estado_label: "Listo", kg_disponibles: "150.00", kg_en_transito: "0.00" }, ...extra,
});
const maquina = (extra: Partial<MaquinaPanel> = {}): MaquinaPanel => ({
  equipo: equipo(11, "EXT-01"), estado: "trabajando", iniciada_en: null, ultimo_registro_en: null, parada: null, trabajo: trabajo(), ...extra,
});
const libre = maquina({ equipo: equipo(12, "EXT-02"), estado: "libre", trabajo: null });
const panel = (extra: Partial<PanelArea> = {}): PanelArea => ({
  area: { id: 1, nombre: "Extrusión" }, jornada: "2026-12-22", cronograma: { id: 50, numero: 100, version: 0 },
  kg_meta: "200.00", kg_hechos: "50.00", maquinas: [maquina(), libre], siguientes: [], ...extra,
});
const haceMin = (min: number) => new Date(Date.now() - min * 60_000).toISOString();

function abrir(url = "/produccion/panel") {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(<QueryClientProvider client={client}><MemoryRouter initialEntries={[url]}><PanelAeropuertoPage /></MemoryRouter></QueryClientProvider>);
  return client;
}

describe("PanelAeropuertoPage", () => {
  beforeEach(() => {
    api.areas.mockReset().mockResolvedValue({
      areas: [{ id: 2, nombre: "Confección", maquinas: [equipo(21, "CONF-01")] }, { id: 1, nombre: "Extrusión", maquinas: [equipo(11, "EXT-01")] }],
      jornada_operativa: "2026-12-22", puede_programar: false,
    });
    api.panel.mockReset().mockResolvedValue(panel());
  });

  afterEach(() => vi.useRealTimers());

  it("abre Extrusión con el estado, el avance y el destino de cada máquina", async () => {
    abrir();
    const fila = await screen.findByRole("listitem", { name: "EXT-01" });
    expect(api.panel).toHaveBeenCalledWith(1);
    for (const texto of ["Trabajando", "OT-1", "150", "50 de 200 kg", "25%", "Va a Confección"]) {
      expect(within(fila).getByText(texto)).toBeInTheDocument();
    }
    expect(within(fila).getByRole("progressbar")).toHaveAttribute("aria-valuenow", "25");
    const resumen = within(screen.getByRole("list", { name: "Resumen de máquinas" })).getAllByRole("listitem");
    expect(resumen.map(li => li.textContent)).toEqual(["1 Trabajando", "0 Detenidas", "0 Esperan material", "0 Por empezar", "1 Libres"]);
  });

  it("dice por qué no avanza cada máquina", async () => {
    api.panel.mockResolvedValue(panel({
      maquinas: [
        maquina({ estado: "detenida", parada: { motivo: "Falla mecánica", inicio: haceMin(95) } }),
        maquina({
          equipo: equipo(12, "EXT-02"), estado: "espera_material",
          trabajo: trabajo({
            entrega: { fecha: "2026-12-20", dias: -2 },
            material: { estado: "en_transito", estado_label: "En camino", kg_disponibles: "0.00", kg_en_transito: "80.00" },
          }),
        }),
        maquina({ equipo: equipo(13, "EXT-03"), estado: "libre", trabajo: null }),
        maquina({ equipo: equipo(14, "EXT-04"), trabajo: trabajo({ kg_hechos: "200.00", kg_faltan: "0.00" }) }),
      ],
      siguientes: [{ equipo: equipo(13, "EXT-03"), orden_produccion: { id: 9, numero: "OT-9", estado: "" }, producto: null, kg: "30.00", habilitado: false, material: null }],
    }));
    abrir();
    expect(await screen.findByText("Falla mecánica · hace 1 h 35 min")).toBeInTheDocument();
    expect(screen.getByText("Material: 80 kg en camino")).toBeInTheDocument();
    expect(screen.getByText("Atrasado 2 días")).toBeInTheDocument();
    expect(screen.getByText("Siguiente: OT-9 · 30 kg · falta habilitarlo")).toBeInTheDocument();
    expect(screen.getByText("Meta cumplida")).toBeInTheDocument();
  });

  it("un ID sin peso no muestra kg vacíos", async () => {
    api.panel.mockResolvedValue(panel({ maquinas: [maquina({ trabajo: trabajo({ kg_meta: null, kg_hechos: null, kg_faltan: null }) })] }));
    abrir();
    expect(await screen.findByText("Sin peso registrado")).toBeInTheDocument();
    expect(screen.queryByText(/—/)).not.toBeInTheDocument();
    expect(screen.queryByRole("progressbar")).not.toBeInTheDocument();
  });

  it("rota las áreas solo si se pide", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    abrir("/produccion/panel?rotar=1");
    await screen.findByText("OT-1");
    expect(api.panel).not.toHaveBeenCalledWith(2);
    await act(() => vi.advanceTimersByTimeAsync(15_000));
    expect(api.panel).toHaveBeenLastCalledWith(2);
    await act(async () => screen.getByRole("button", { name: "Dejar de rotar" }).click());
    api.panel.mockClear();
    await act(() => vi.advanceTimersByTimeAsync(20_000));
    expect(api.panel).not.toHaveBeenCalledWith(1);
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
    api.panel.mockResolvedValue(panel({ cronograma: null, maquinas: [libre] }));
    abrir();
    expect(await screen.findByText(/Sin cronograma vigente/)).toBeInTheDocument();
  });
});
