import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type { Entrega } from "./wip/wip.types";

const api = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn() }));
vi.mock("@/api/api.config", () => ({ api }));

import WipPage from "./WipPage";

const orden = { id: 5, numero: "OT-00005" };
const entrega: Entrega = {
  id: 9, numero: "WIP-00009", orden_produccion: orden, cliente: "Cliente Andino", origen: "Extrusión", destino: "Confección", es_nepa: false,
  kg: "50.00", kg_recibidos: null, kg_diferencia: null, estado: "en_transito", estado_label: "En tránsito", es_apertura: false,
  calidad_por: "Ana", observaciones: "", motivo: "", entregada_por: "Luis", entregada_en: "2026-12-22T15:00:00Z", cerrada_por: "", cerrada_en: null,
  diferencia_estado: "", diferencia_label: "", diferencia_nota: "", diferencia_por: "",
};
const listo = {
  operacion: 1, orden_produccion: orden, cliente: "Cliente Andino", producto: "Bolsa", origen: "Extrusión", destino: "Confección",
  kg: "1200.50", requiere_visto_bueno: true,
};

function abrir(respuestas: Record<string, unknown>, url = "/produccion/wip") {
  api.get.mockImplementation((ruta: string) => Promise.resolve(respuestas[ruta]));
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(<QueryClientProvider client={client}><MemoryRouter initialEntries={[url]}><WipPage /></MemoryRouter></QueryClientProvider>);
  return userEvent.setup();
}
const entregas = (extra = {}) => ({ "/produccion/wip/": { puede_ejecutar: true, listos: [listo], en_transito: [entrega], ...extra } });

describe("WipPage", () => {
  beforeEach(() => {
    api.get.mockReset();
    api.post.mockReset().mockResolvedValue({ exito: true, mensaje: "Hecho." });
  });

  it("entrega una parte con el visto bueno de Calidad", async () => {
    const user = abrir(entregas());
    await user.click(await screen.findByRole("button", { name: "Entregar OT-00005 a Confección" }));
    const confirmar = screen.getByRole("button", { name: "Confirmar entrega" });
    const cantidad = screen.getByLabelText("Kg por entregar");
    expect(cantidad).toHaveValue("1200,5");
    expect(confirmar).toBeDisabled();
    await user.type(screen.getByLabelText(/Visto bueno/), "Ana");
    await user.clear(cantidad);
    await user.type(cantidad, "1200,51");
    expect(confirmar).toBeDisabled();
    await user.clear(cantidad);
    await user.type(cantidad, "200");
    await user.click(confirmar);
    expect(api.post).toHaveBeenCalledWith("/produccion/wip/entregar/", { operacion: 1, kg: "200.00", calidad_por: "Ana", observaciones: "" });
    expect(await screen.findByRole("status")).toHaveTextContent("Hecho.");
  });

  it("no pide el visto bueno si la calidad final está aprobada", async () => {
    const user = abrir(entregas({ listos: [{ ...listo, requiere_visto_bueno: false }] }));
    await user.click(await screen.findByRole("button", { name: /Entregar OT/ }));
    expect(screen.queryByLabelText(/Visto bueno/)).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Confirmar entrega" })).toBeEnabled();
  });

  it("pide el motivo si llegan menos kg", async () => {
    const user = abrir(entregas());
    await user.click(await screen.findByRole("button", { name: "Recibir WIP-00009" }));
    const cantidad = screen.getByLabelText("Kg recibidos");
    await user.clear(cantidad);
    await user.type(cantidad, "48");
    const confirmar = screen.getByRole("button", { name: "Confirmar recepción" });
    expect(confirmar).toBeDisabled();
    await user.type(screen.getByLabelText("Motivo de la diferencia (2,00 kg menos)"), "Bobina dañada");
    await user.click(confirmar);
    expect(api.post).toHaveBeenCalledWith("/produccion/wip/9/recibir/", { kg: "48.00", motivo: "Bobina dañada" });
  });

  it("devuelve con motivo y muestra el error del servidor", async () => {
    api.post.mockRejectedValue({ details: { exito: false, mensaje: "La entrega WIP-00009 ya está recibida." } });
    const user = abrir(entregas());
    await user.click(await screen.findByRole("button", { name: "Devolver WIP-00009" }));
    await user.type(screen.getByLabelText("Motivo"), "Medida equivocada");
    await user.click(screen.getByRole("button", { name: "Confirmar devolución" }));
    expect(api.post).toHaveBeenCalledWith("/produccion/wip/9/devolver/", { motivo: "Medida equivocada" });
    expect(await screen.findByRole("alert")).toHaveTextContent("ya está recibida");
  });

  it("quien solo consulta no ve acciones", async () => {
    abrir(entregas({ puede_ejecutar: false }));
    expect(await screen.findByText("WIP-00009")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Entregar OT|Recibir|Devolver/ })).not.toBeInTheDocument();
  });

  it("filtra los movimientos y abre el kardex del ID", async () => {
    const user = abrir({
      "/produccion/wip/movimientos/": { total: 1, por_pagina: 50, movimientos: [{ ...entrega, estado: "recibida", kg_recibidos: "48.00", kg_diferencia: "2.00" }] },
      "/produccion/ejecucion/": { ids: [] },
      "/produccion/wip/kardex/5/": {
        orden_produccion: orden,
        almacenes: {
          aceptado: "20.00", por_recibir: "10.00", por_aclarar: "0.00",
          lineas: [{ fecha: "2026-12-22T16:00:00Z", tipo: "Recepción", referencia: "NEPA-00001", nota: "", entrada: "20.00", salida: null, sin_peso: false, saldo: "20.00" }],
        },
        areas: [{
          operacion: 1, etapa: "Extrusión", es_primera: true, recibido: null, producido: "80.00", no_conforme: "0.00", merma: "0.00",
          entregado: "50.00", en_transito: "0.00", por_procesar: null, saldo: "30.00",
          lineas: [{ fecha: "2026-12-22T15:00:00Z", tipo: "Producción", referencia: "L-1", nota: "", entrada: "80.00", salida: null, sin_peso: false, saldo: "80.00" }],
        }],
      },
    }, "/produccion/wip?vista=movimientos");
    expect(await screen.findByText("(−2,00)")).toBeInTheDocument();
    await user.selectOptions(screen.getByLabelText("Estado"), "recibida");
    await waitFor(() => expect(api.get).toHaveBeenCalledWith("/produccion/wip/movimientos/", { params: { estado: "recibida" } }));
    await user.click(await screen.findByRole("button", { name: "Kardex de OT-00005" }));
    const resumen = await screen.findByRole("region", { name: "Resumen por área" });
    expect(within(resumen).getByText("30,00")).toBeInTheDocument();
    expect(screen.getByText("Producción · L-1")).toBeInTheDocument();
    expect(within(resumen).getByText("Producto terminado · 10,00 kg por recibir")).toBeInTheDocument();
    expect(screen.getByText("Recepción · NEPA-00001")).toBeInTheDocument();
  });
});

describe("NEPA", () => {
  const listoNepa = {
    ...listo, origen: "Confección", destino: "Almacenes", kg: "120.00", requiere_visto_bueno: false,
    pedido: "PED-2", fecha_entrega: null, kg_objetivo: "200.00", kg_aceptados: "50.00", kg_en_transito: "30.00",
  };
  const nepa: Entrega = { ...entrega, numero: "NEPA-00009", origen: "Confección", destino: "Almacenes", es_nepa: true };
  const abrirNepa = (extra = {}) => abrir(
    { "/produccion/wip/nepa/": { puede_ejecutar: true, listos: [listoNepa], en_transito: [nepa], diferencias: [], ...extra } },
    "/produccion/wip?vista=nepa",
  );

  beforeEach(() => {
    api.get.mockReset();
    api.post.mockReset().mockResolvedValue({ exito: true, mensaje: "Hecho." });
  });

  it("propone todo lo que falta y calcula lo que queda", async () => {
    const user = abrirNepa();
    expect(await screen.findByRole("progressbar", { name: "Aceptado de OT-00005" })).toHaveAttribute("aria-valuenow", "25");
    expect(screen.getByText("50,00 de 200,00 kg")).toBeInTheDocument();
    expect(screen.queryByRole("region", { name: "Diferencias por aclarar" })).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Entregar OT-00005" }));
    const cantidad = screen.getByLabelText("Kg por entregar");
    expect(cantidad).toHaveValue("120");
    await user.clear(cantidad);
    await user.type(cantidad, "100");
    expect(screen.getByText("Quedan 20,00 kg para otra entrega.")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Confirmar entrega" }));
    expect(api.post).toHaveBeenCalledWith("/produccion/wip/entregar/", { operacion: 1, kg: "100.00", calidad_por: "", observaciones: "" });
  });

  it("sin peso por unidad pide los kg de la balanza", async () => {
    const user = abrirNepa({ listos: [{ ...listoNepa, kg: null, kg_objetivo: null }] });
    await user.click(await screen.findByRole("button", { name: "Entregar OT-00005" }));
    const confirmar = screen.getByRole("button", { name: "Confirmar entrega" });
    expect(confirmar).toBeDisabled();
    await user.type(screen.getByLabelText("Kg por entregar"), "28,5");
    await user.click(confirmar);
    expect(api.post).toHaveBeenCalledWith("/produccion/wip/entregar/", expect.objectContaining({ kg: "28.50" }));
  });

  it("rechaza con motivo", async () => {
    const user = abrirNepa();
    await user.click(await screen.findByRole("button", { name: "Rechazar NEPA-00009" }));
    const confirmar = screen.getByRole("button", { name: "Confirmar rechazo" });
    expect(confirmar).toBeDisabled();
    await user.type(screen.getByLabelText("Motivo"), "Mal selladas");
    await user.click(confirmar);
    expect(api.post).toHaveBeenCalledWith("/produccion/wip/9/devolver/", { motivo: "Mal selladas" });
  });

  it("aclara los kg que faltaron", async () => {
    const user = abrirNepa({ diferencias: [{ ...nepa, estado: "recibida", kg_recibidos: "48.00", kg_diferencia: "2.00", motivo: "Faltó un paquete", diferencia_estado: "pendiente" }] });
    await user.click(await screen.findByRole("button", { name: "Aclarar NEPA-00009" }));
    await user.type(screen.getByLabelText("Explicación"), "Estaba en la mesa");
    const guardar = screen.getByRole("button", { name: "Guardar" });
    expect(guardar).toBeDisabled();
    await user.click(screen.getByRole("radio", { name: /Están en Confección/ }));
    await user.click(guardar);
    expect(api.post).toHaveBeenCalledWith("/produccion/wip/9/aclarar/", { resultado: "retornada", nota: "Estaba en la mesa" });
  });
});
