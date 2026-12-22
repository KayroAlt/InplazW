import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { respuestaFixture } from "./__fixtures__/cartera.fixture";

const obtenerCarteraCompleta = vi.fn();
const definirCorte = vi.fn();

vi.mock("../pedidos-ids.api", () => ({
  pedidosIdsApi: {
    obtenerCartera: vi.fn(),
    definirCorte: (...args: unknown[]) => definirCorte(...args),
    obtenerCarteraCompleta: (...args: unknown[]) => obtenerCarteraCompleta(...args),
  },
}));

vi.mock("./pedidos-ids-pdf", () => ({ generarPdfSeguimientoPedido: vi.fn() }));

vi.mock("../ordenes-trabajo-api", () => ({
  ordenesTrabajoApi: { crearDesdePedido: vi.fn() },
}));

vi.mock("@/app/store/auth.store", () => {
  const state = {
    user: { id: 1, username: "jefe", first_name: "Jefe", last_name: "Producción" },
    roles: [{ id: 1, name: "Jefe de Producción" }],
    hasPermission: () => true,
  };
  return { useAuthStore: (selector: (s: typeof state) => unknown) => selector(state) };
});

import PedidosIdsPage from "../PedidosIdsPage";
import { generarPdfSeguimientoPedido } from "./pedidos-ids-pdf";
import { ordenesTrabajoApi } from "../ordenes-trabajo-api";

function renderPage(path = "/produccion/pedidos-ids") {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[path]}>
        <Routes>
          <Route path="/produccion/pedidos-ids" element={<PedidosIdsPage />} />
          <Route path="/produccion/pedidos-ids/:id" element={<PedidosIdsPage />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe("PedidosIdsPage (prototipo INCORE)", () => {
  beforeEach(() => {
    obtenerCarteraCompleta.mockReset();
    obtenerCarteraCompleta.mockResolvedValue(respuestaFixture());
  });

  it("muestra encabezado, tarjetas de estado y riesgo y la cartera", async () => {
    renderPage();
    expect(await screen.findByRole("heading", { name: "Pedidos e IDs" })).toBeInTheDocument();
    const estados = screen.getByRole("region", { name: "Pedidos por estado" });
    expect(within(estados).getByRole("button", { name: /Pedidos\s*6/ })).toHaveAttribute("aria-pressed", "true");
    expect(within(estados).getByRole("button", { name: /Atrasados\s*1/ })).toBeInTheDocument();
    expect(screen.getByRole("region", { name: "Alertas de entrega" })).toBeInTheDocument();
    expect(screen.getByText("PED-2026-0001")).toBeInTheDocument();
    expect(screen.getByText("1–6 de 6 pedidos")).toBeInTheDocument();
    expect(obtenerCarteraCompleta).toHaveBeenCalledWith({});
  });

  it("filtra al pulsar una tarjeta de estado", async () => {
    const user = userEvent.setup();
    renderPage();
    await screen.findByText("PED-2026-0001");
    await user.click(screen.getByRole("button", { name: /Atrasados\s*1/ }));
    expect(screen.getByText("1–1 de 1 pedidos")).toBeInTheDocument();
    expect(screen.getByText("PED-2026-0003")).toBeInTheDocument();
    expect(screen.queryByText("PED-2026-0001")).not.toBeInTheDocument();
  });

  it("expande un pedido, muestra sus IDs y el avance por áreas", async () => {
    const user = userEvent.setup();
    renderPage();
    await user.click(await screen.findByRole("button", { name: "Expandir pedido PED-2026-0001" }));
    expect(screen.getByText("3 ID · detalle del pedido")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Ver áreas del ID ID-100" }));
    const areas = screen.getByRole("region", { name: "Avance por áreas del ID ID-100" });
    expect(within(areas).getByText("Extrusión")).toBeInTheDocument();
    expect(within(areas).getByText("Completada")).toBeInTheDocument();
    await user.click(within(areas).getByRole("button", { name: "PDF seguimiento" }));
    expect(generarPdfSeguimientoPedido).toHaveBeenCalledWith(expect.objectContaining({ numero: "PED-2026-0001" }), expect.objectContaining({ idId: 100 }));
  });

  it("busca por número de ID", async () => {
    const user = userEvent.setup();
    renderPage();
    await screen.findByText("PED-2026-0001");
    await user.type(screen.getByRole("searchbox", { name: /Buscar pedido/ }), "ID-104");
    expect(screen.getByText("PED-2026-0003")).toBeInTheDocument();
    expect(screen.getByText("1–1 de 1 pedidos")).toBeInTheDocument();
  });

  it("envía el rango de fechas al backend al elegir un periodo", async () => {
    const user = userEvent.setup();
    renderPage();
    await screen.findByText("PED-2026-0001");
    await user.selectOptions(screen.getByLabelText("Fecha de entrega"), "hoy");
    const ultimaLlamada = obtenerCarteraCompleta.mock.calls.at(-1)?.[0];
    expect(ultimaLlamada).toEqual({ desde: expect.any(String), hasta: expect.any(String) });
    expect(ultimaLlamada.desde).toBe(ultimaLlamada.hasta);
  });

  it("abre «+ ID» con los productos del pedido", async () => {
    const user = userEvent.setup();
    renderPage();
    await screen.findByText("PED-2026-0004");
    const fila = screen.getByText("PED-2026-0004").closest("tr")!;
    await user.click(within(fila).getByRole("button", { name: "+ ID" }));
    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByText("Agregar ID · PED-2026-0004")).toBeInTheDocument();
    expect(within(dialog).getByText("Bolsa natural con fuelle")).toBeInTheDocument();
  });

  it("al generar un ID la ventana sigue abierta y muestra el resultado", async () => {
    const user = userEvent.setup();
    vi.mocked(ordenesTrabajoApi.crearDesdePedido).mockResolvedValue({ exito: true, numero_orden: "OP-050", mensaje: "" });
    renderPage();
    await screen.findByText("PED-2026-0004");
    const fila = screen.getByText("PED-2026-0004").closest("tr")!;
    await user.click(within(fila).getByRole("button", { name: "+ ID" }));
    const dialog = await screen.findByRole("dialog");
    await user.click(within(dialog).getByRole("button", { name: "Generar ID" }));
    expect(await within(dialog).findByRole("status")).toHaveTextContent("Se generó el ID OP-050");
    expect(ordenesTrabajoApi.crearDesdePedido).toHaveBeenCalledWith(41, "ID creado desde Pedidos e IDs", 2250);
  });

  it("marca «Cortar a medida» con un ancho menor que el de la bobina", async () => {
    const user = userEvent.setup();
    const datos = respuestaFixture();
    const pedido = datos.results.find(p => p.id === 3)!;
    pedido.productos[0].corte = { ancho: null, ancho_bobina: "80.00", editable: true };
    obtenerCarteraCompleta.mockResolvedValue(datos);
    definirCorte.mockResolvedValue({ exito: true, mensaje: "Corte guardado." });
    renderPage("/produccion/pedidos-ids/3");
    await user.click((await screen.findAllByRole("button", { name: "Cortar a medida" }))[0]);
    const dialog = await screen.findByRole("dialog");
    await user.click(within(dialog).getByRole("checkbox", { name: "Cortar a medida" }));
    await user.type(within(dialog).getByLabelText("Ancho final (cm)"), "80");
    await user.click(within(dialog).getByRole("button", { name: "Guardar" }));
    expect(within(dialog).getByRole("alert")).toHaveTextContent("menor que el de la bobina (80 cm)");
    await user.clear(within(dialog).getByLabelText("Ancho final (cm)"));
    await user.type(within(dialog).getByLabelText("Ancho final (cm)"), "30,5");
    await user.click(within(dialog).getByRole("button", { name: "Guardar" }));
    expect(definirCorte).toHaveBeenCalledWith(pedido.productos[0].id, "30.50");
    expect(await screen.findByText("Corte guardado.")).toBeInTheDocument();
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("con la ruta creada el corte solo se consulta", async () => {
    const datos = respuestaFixture();
    datos.results.find(p => p.id === 3)!.productos[0].corte = { ancho: "30.00", ancho_bobina: "80.00", editable: false };
    obtenerCarteraCompleta.mockResolvedValue(datos);
    renderPage("/produccion/pedidos-ids/3");
    expect((await screen.findAllByText("Corte a medida: 30 cm")).length).toBeGreaterThan(0);
    expect(screen.queryByRole("button", { name: /corte a medida/i })).not.toBeInTheDocument();
  });

  it("con /:id muestra solo ese pedido expandido", async () => {
    renderPage("/produccion/pedidos-ids/3");
    expect(await screen.findByRole("heading", { name: "Detalle de pedido e IDs" })).toBeInTheDocument();
    expect(screen.getByText("PED-2026-0003")).toBeInTheDocument();
    expect(screen.queryByText("PED-2026-0001")).not.toBeInTheDocument();
    expect(screen.getByText("1 ID · detalle del pedido")).toBeInTheDocument();
  });
});
