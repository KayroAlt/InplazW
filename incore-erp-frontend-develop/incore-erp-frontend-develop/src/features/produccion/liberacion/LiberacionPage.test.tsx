import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type { LiberacionListado, OrdenLiberacion } from "./liberacion.types";

const api = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn() }));
vi.mock("@/api/api.config", () => ({ api }));

import LiberacionPage from "./LiberacionPage";

const ORDENES = "/produccion/ordenes-produccion/";
const orden = (extra: Partial<OrdenLiberacion> = {}): OrdenLiberacion => ({
  orden_produccion: { id: 5, numero: "OT-00005", estado: "planificada" },
  pedido: { id: 2, numero: "PED-2", cliente: "Cliente Andino", fecha_entrega: "2027-01-11T00:00:00Z" },
  producto: { detalle_id: 3, nombre: "Bolsa", medida: "40×60", material: "pebd", unidad: "bolsa" },
  objetivo: "10000.00", kg_objetivo: "200.00", ruta: ["Extrusión", "Confección"], lote: "L-1", observaciones: "",
  ficha: [{ campo: "Micraje", valor: "50.00" }], paso: "aceptar", paso_label: "Por aceptar",
  revision: { estado: "pendiente", usuario: "", fecha: null, observaciones: "" },
  homologacion: {
    producto: { id: 9, codigo: "BLS-1", nombre: "Bolsa" }, estado: "pendiente", numero: "", usuario: "", fecha: null,
    observaciones: "", impreso: false,
  },
  ...extra,
});
const aceptada = (extra: Partial<OrdenLiberacion> = {}) => orden({
  paso: "homologar", paso_label: "Por homologar",
  revision: { estado: "aceptada", usuario: "Eva", fecha: "2026-12-22T12:00:00Z", observaciones: "" }, ...extra,
});

function abrir(ordenes: OrdenLiberacion[], permisos: Partial<LiberacionListado> = {}, url = "/produccion/liberacion?id=5") {
  api.get.mockResolvedValue({ puede_aceptar: false, puede_homologar: false, puede_reenviar: false, ...permisos, ordenes });
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(<QueryClientProvider client={client}><MemoryRouter initialEntries={[url]}><LiberacionPage /></MemoryRouter></QueryClientProvider>);
}

describe("LiberacionPage", () => {
  beforeEach(() => {
    api.get.mockReset();
    api.post.mockReset().mockResolvedValue({ exito: true, mensaje: "Hecho." });
  });

  it("Comercial acepta la orden y se refresca la lista", async () => {
    const user = userEvent.setup();
    abrir([orden()], { puede_aceptar: true }, "/produccion/liberacion");
    await user.click(await screen.findByRole("button", { name: "OT-00005" }));
    await user.click(screen.getByRole("button", { name: "Aceptar orden" }));
    expect(api.post).toHaveBeenCalledWith(`${ORDENES}5/revisar-comercialmente/`, { decision: "aceptar", observaciones: "" });
    expect(await screen.findByRole("status")).toHaveTextContent("Hecho.");
    await waitFor(() => expect(api.get).toHaveBeenCalledTimes(2));
  });

  it("el rechazo comercial exige motivo", async () => {
    const user = userEvent.setup();
    abrir([orden()], { puede_aceptar: true });
    await user.click(await screen.findByRole("button", { name: "Rechazar orden" }));
    const confirmar = screen.getByRole("button", { name: "Confirmar rechazo" });
    expect(confirmar).toBeDisabled();
    await user.type(screen.getByLabelText("Motivo del rechazo"), "Medida incorrecta");
    await user.click(confirmar);
    expect(api.post).toHaveBeenCalledWith(`${ORDENES}5/revisar-comercialmente/`, { decision: "rechazar", observaciones: "Medida incorrecta" });
  });

  it("el jefe reenvía una orden rechazada", async () => {
    const user = userEvent.setup();
    const revision = { estado: "rechazada" as const, usuario: "Eva", fecha: "2026-12-22T12:00:00Z", observaciones: "Medida" };
    abrir([orden({ paso: "rechazada", paso_label: "Rechazada por Comercial", revision })], { puede_reenviar: true });
    expect(await screen.findByText("Motivo: Medida")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Reenviar a Comercial" }));
    expect(api.post).toHaveBeenCalledWith(`${ORDENES}5/reenviar-revision-comercial/`, {});
  });

  it("Almacenes homologa con número y ve el error del backend", async () => {
    const user = userEvent.setup();
    api.post.mockRejectedValue({ details: { exito: false, mensaje: "El número de homologación PT-1 ya pertenece a otro producto." } });
    abrir([aceptada()], { puede_homologar: true });
    const boton = await screen.findByRole("button", { name: "Homologar" });
    expect(boton).toBeDisabled();
    await user.type(screen.getByLabelText("N.º de homologación"), " PT-1 ");
    await user.click(boton);
    expect(api.post).toHaveBeenCalledWith(`${ORDENES}5/homologar/`, { decision: "homologar", numero: "PT-1", observaciones: "" });
    expect(await screen.findByRole("alert")).toHaveTextContent("ya pertenece a otro producto");
  });

  it("no ofrece homologar antes de la aceptación ni sin permiso", async () => {
    abrir([orden()], { puede_homologar: true });
    expect(await screen.findByText(/Se habilita cuando Comercial acepta/)).toBeInTheDocument();
    expect(screen.getByText(/La acepta o rechaza el Ejecutivo Comercial/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Homologar|Aceptar orden/ })).not.toBeInTheDocument();
  });

  it("oculta las listas por defecto y las muestra con su filtro", async () => {
    const user = userEvent.setup();
    const lista = aceptada({ orden_produccion: { id: 6, numero: "OT-00006", estado: "planificada" }, paso: "lista", paso_label: "Lista para producir" });
    abrir([orden(), lista], {}, "/produccion/liberacion");
    const tabla = await screen.findByRole("table");
    expect(within(tabla).queryByText("OT-00006")).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Listas (1)" }));
    expect(within(tabla).getByText("OT-00006")).toBeInTheDocument();
    expect(within(tabla).queryByText("OT-00005")).not.toBeInTheDocument();
  });
});
