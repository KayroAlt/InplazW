import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type { AvanceNepa, Entrega, ListoNepa } from "./wip/wip.types";

const api = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn() }));
vi.mock("@/api/api.config", () => ({ api }));

import NepaPage from "./NepaPage";

const orden = { id: 5, numero: "OT-00005", estado: "en_proceso" };
const deQuien = { orden_produccion: orden, cliente: "Cliente Andino", pedido: "PED-2", producto: "Bolsa 25×40" };
const listo: ListoNepa = {
  ...deQuien, operacion: 1, origen: "Confección", destino: "Almacenes", area_origen: null, motivo: "", kg: "120.00", requiere_visto_bueno: false,
  fecha_entrega: null, kg_objetivo: "200.00", kg_aceptados: "50.00", kg_en_transito: "30.00", paquetes: null,
};
const nota: Entrega = {
  ...deQuien, id: 9, numero: "NEPA-00009", origen: "Confección", destino: "Almacenes", es_nepa: true, bultos: 2, sin_procesar: false, motivo_desvio: "",
  kg: "30.00", kg_recibidos: null, kg_diferencia: null, estado: "en_transito", estado_label: "En tránsito", es_apertura: false,
  calidad_por: "Ana", observaciones: "", motivo: "", entregada_por: "Luis", entregada_en: "2026-12-22T15:00:00Z", cerrada_por: "", cerrada_en: null,
  diferencia_estado: "", diferencia_label: "", diferencia_nota: "", diferencia_por: "",
};
const conDiferencia: Entrega = { ...nota, id: 8, numero: "NEPA-00008", estado: "recibida", kg_recibidos: "28.00", kg_diferencia: "2.00", motivo: "Falta un bulto", cerrada_por: "Nora", diferencia_estado: "pendiente" };
const avance: AvanceNepa = { ...deQuien, fecha_entrega: null, kg_objetivo: "200.00", kg_aceptados: "50.00", kg_en_camino: "30.00", kg_por_aclarar: "0.00", kg_listos: "120.00", kg_en_proceso: "0.00", sin_mas_material: false, completo: false, notas: 2 };
const completo: AvanceNepa = { ...avance, orden_produccion: { id: 6, numero: "OT-00006", estado: "completada" }, kg_aceptados: "196.00", kg_en_camino: "0.00", kg_listos: "0.00", sin_mas_material: true, completo: true, notas: 1 };

function abrir(extra = {}, url = "/produccion/nepa", rutas: Record<string, unknown> = {}) {
  const respuestas: Record<string, unknown> = {
    "/produccion/wip/nepa/": { puede_ejecutar: true, listos: [listo], en_transito: [nota], diferencias: [], avance: [avance, completo], ...extra },
    "/produccion/wip/movimientos/": { total: 2, por_pagina: 50, movimientos: [nota, conDiferencia] },
    "/produccion/wip/9/": { ...nota, sigue: "", almacenes: { aceptado: "50.00", objetivo: "200.00" } },
    ...rutas,
  };
  api.get.mockImplementation((ruta: string) => Promise.resolve(respuestas[ruta]));
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(<QueryClientProvider client={client}><MemoryRouter initialEntries={[url]}><Routes><Route path="/produccion/nepa" element={<NepaPage />} /></Routes></MemoryRouter></QueryClientProvider>);
  return userEvent.setup();
}
const boton = (name: string) => screen.findByRole("button", { name });
/** El del formulario: arriba hay un filtro con el mismo nombre. */
const confirmarEntrega = () => within(screen.getByLabelText(/Kg que/).closest("form")!).getByRole("button", { name: "Entregar" });
const enviado = (ruta: string, datos: object) => waitFor(() => expect(api.post).toHaveBeenCalledWith(`/produccion/wip/${ruta}/`, datos));

describe("NepaPage", () => {
  beforeEach(() => {
    api.get.mockReset();
    api.post.mockReset().mockResolvedValue({ exito: true, mensaje: "Hecho.", entrega: 12, numero: "NEPA-00012" });
  });

  it("resume cada pestaña y dice dónde están los kg", async () => {
    abrir();
    expect(await screen.findByText("1 por entregar, 1 por recibir, 0 por aclarar")).toBeInTheDocument();
    expect(screen.getByText("1 de 2 sin terminar")).toBeInTheDocument();
    expect(await screen.findByText("2 guardadas")).toBeInTheDocument();
    expect(screen.getByRole("img", { name: "OT-00005: en almacenes 50 kg, en camino 30 kg, listo 120 kg" })).toBeInTheDocument();
    expect(screen.queryByRole("region", { name: "Diferencias por aclarar" })).not.toBeInTheDocument();
  });

  it("entrega una parte, sin obligar a contar los paquetes", async () => {
    const user = abrir();
    await user.click(await boton("Entregar OT-00005"));
    const cantidad = screen.getByLabelText(/Kg que entregas/);
    expect(cantidad).toHaveValue("120");
    await user.clear(cantidad);
    await user.type(cantidad, "120,5");
    await user.click(confirmarEntrega());
    expect(screen.getByRole("alert")).toHaveTextContent("Como máximo 120 kg.");
    await user.clear(cantidad);
    await user.type(cantidad, "100");
    expect(screen.getByText("Quedan 20 kg para otra entrega.")).toBeInTheDocument();
    await user.click(confirmarEntrega());
    await enviado("entregar", { operacion: 1, kg: "100.00", calidad_por: "", observaciones: "" });
    expect(await screen.findByRole("status")).toHaveTextContent("100 kg de OT-00005 van en camino. Falta que Almacenes los reciba.");
    expect(screen.getByRole("button", { name: "Ver nota NEPA-00012" })).toBeInTheDocument();
  });

  it("anota los paquetes y pide el visto bueno de Calidad si falta", async () => {
    const user = abrir({ listos: [{ ...listo, requiere_visto_bueno: true }] });
    await user.click(await boton("Entregar OT-00005"));
    await user.type(screen.getByLabelText(/Cuántos paquetes/), "4,5");
    await user.click(confirmarEntrega());
    expect(screen.getByRole("alert")).toHaveTextContent("Escribe cuántos paquetes son con un número entero");
    await user.clear(screen.getByLabelText(/Cuántos paquetes/));
    await user.type(screen.getByLabelText(/Cuántos paquetes/), "4");
    await user.click(confirmarEntrega());
    expect(screen.getByRole("alert")).toHaveTextContent("Escribe quién de Calidad dio el visto bueno.");
    await user.type(screen.getByLabelText(/Calidad/), "Ana");
    await user.click(confirmarEntrega());
    await enviado("entregar", { operacion: 1, kg: "120.00", calidad_por: "Ana", observaciones: "", bultos: 4 });
  });

  it("propone los paquetes que ya anotó el área, solo si se entrega todo", async () => {
    const user = abrir({ listos: [{ ...listo, paquetes: 3 }] });
    await user.click(await boton("Entregar OT-00005"));
    const paquetes = screen.getByLabelText(/Cuántos paquetes/);
    expect(paquetes).toHaveValue("3");
    await user.clear(screen.getByLabelText(/Kg que entregas/));
    await user.type(screen.getByLabelText(/Kg que entregas/), "100");
    expect(paquetes).toHaveValue("");
    await user.clear(screen.getByLabelText(/Kg que entregas/));
    await user.type(screen.getByLabelText(/Kg que entregas/), "120");
    await user.click(confirmarEntrega());
    await enviado("entregar", { operacion: 1, kg: "120.00", calidad_por: "", observaciones: "", bultos: 3 });
  });

  it("deja borrar los paquetes propuestos", async () => {
    const user = abrir({ listos: [{ ...listo, paquetes: 3 }] });
    await user.click(await boton("Entregar OT-00005"));
    await user.clear(screen.getByLabelText(/Cuántos paquetes/));
    await user.click(confirmarEntrega());
    await enviado("entregar", { operacion: 1, kg: "120.00", calidad_por: "", observaciones: "" });
  });

  it("sin peso por unidad pide los kg de la balanza", async () => {
    const user = abrir({ listos: [{ ...listo, kg: null, kg_objetivo: null }], avance: [{ ...avance, kg_objetivo: null, kg_listos: null }] });
    await user.click(await boton("Entregar OT-00005"));
    await user.click(confirmarEntrega());
    expect(screen.getByRole("alert")).toHaveTextContent("Escribe cuántos kg.");
    await user.type(screen.getByLabelText(/Kg que marca la balanza/), "28,5");
    await user.click(confirmarEntrega());
    await enviado("entregar", { operacion: 1, kg: "28.50", calidad_por: "", observaciones: "" });
  });

  it("lo que está de paso en otra área sale de esa área", async () => {
    const user = abrir({ listos: [{ ...listo, origen: "Refilado", area_origen: 7, motivo: "Hay que cortarlo" }] });
    expect(await screen.findByText("Salen de Refilado, fuera de la ruta: hay que cortarlo")).toBeInTheDocument();
    await user.click(await boton("Entregar OT-00005 desde Refilado"));
    await user.click(confirmarEntrega());
    await enviado("entregar", { operacion: 1, kg: "120.00", calidad_por: "", observaciones: "", area_origen: 7 });
  });

  it("recibe todo con un toque", async () => {
    const user = abrir();
    await user.click(await boton("Recibir NEPA-00009"));
    expect(screen.getByText("Cuenta 2 paquetes y mira el peso.")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Sí, llegó todo" }));
    await enviado("9/recibir", { kg: "30.00", motivo: "" });
  });

  it("recibe lo que llegó y deja lo demás por aclarar", async () => {
    const user = abrir();
    await user.click(await boton("Llegó menos en NEPA-00009"));
    await user.type(screen.getByLabelText(/Kg que llegaron/), "30");
    await user.click(screen.getByRole("button", { name: "Falta un bulto" }));
    await user.click(screen.getByRole("button", { name: "Confirmar" }));
    expect(screen.getByRole("alert")).toHaveTextContent("Debe ser menos de 30 kg.");
    await user.clear(screen.getByLabelText(/Kg que llegaron/));
    await user.type(screen.getByLabelText(/Kg que llegaron/), "28");
    expect(screen.getByText("Faltan 2 kg. Quedan por aclarar con Confección.")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Confirmar" }));
    await enviado("9/recibir", { kg: "28.00", motivo: "Falta un bulto" });
  });

  it("rechaza con motivo y muestra el error del servidor", async () => {
    api.post.mockRejectedValueOnce({ details: { exito: false, mensaje: "La entrega NEPA-00009 ya está recibida." } });
    const user = abrir();
    await user.click(await boton("Rechazar NEPA-00009"));
    const rechazar = screen.getByRole("button", { name: "Rechazar" });
    expect(rechazar).toBeDisabled();
    await user.click(screen.getByRole("button", { name: "Otro motivo" }));
    await user.type(screen.getByLabelText("Escribe el motivo"), "Mal selladas");
    await user.click(rechazar);
    expect(await screen.findByRole("alert")).toHaveTextContent("ya está recibida");
    await user.click(rechazar);
    await enviado("9/devolver", { motivo: "Mal selladas" });
  });

  it("aclara los kg que faltaron", async () => {
    const user = abrir({ diferencias: [conDiferencia] });
    await user.click(await boton("Aclarar 2 kg de NEPA-00008"));
    await user.click(screen.getByRole("button", { name: "Guardar" }));
    expect(screen.getByRole("alert")).toHaveTextContent("Elige qué pasó con los 2 kg.");
    await user.click(screen.getByRole("radio", { name: /Están en Confección/ }));
    await user.type(screen.getByLabelText("Explicación"), "Estaba en la mesa");
    await user.click(screen.getByRole("button", { name: "Guardar" }));
    await enviado("8/aclarar", { resultado: "retornada", nota: "Estaba en la mesa" });
  });

  it("busca por pedido y deja ver una sola parte", async () => {
    const user = abrir();
    await user.type(await screen.findByRole("searchbox"), "ped-2");
    expect(screen.getByRole("button", { name: "Entregar OT-00005" })).toBeInTheDocument();
    await user.type(screen.getByRole("searchbox"), "9");
    expect(screen.getAllByText("Nada coincide con lo que buscas.")).toHaveLength(2);
    await user.clear(screen.getByRole("searchbox"));
    await user.click(screen.getByRole("button", { name: "Recibir" }));
    expect(screen.queryByRole("region", { name: "Producción entrega" })).not.toBeInTheDocument();
    expect(screen.getByRole("region", { name: "Almacenes recibe" })).toBeInTheDocument();
  });

  it("quien solo consulta no ve acciones, pero sí la nota", async () => {
    abrir({ puede_ejecutar: false, diferencias: [conDiferencia] });
    expect(await boton("Ver nota NEPA-00009")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /^(Entregar|Recibir|Rechazar|Aclarar|Llegó menos) .*0/ })).not.toBeInTheDocument();
  });

  it("dice cuánto falta de cada pedido y lleva a sus notas", async () => {
    const user = abrir({}, "/produccion/nepa?vista=avance");
    const tabla = await screen.findByRole("table");
    expect(within(tabla).getByText("150 kg")).toBeInTheDocument();
    expect(within(tabla).queryByText("OT-00006")).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Terminados" }));
    expect(screen.getByText("OT-00006")).toBeInTheDocument();
    expect(screen.getByText("Terminado")).toBeInTheDocument();
    expect(screen.getByText("4 kg menos que lo pedido")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Todos" }));
    await user.click(screen.getByRole("button", { name: "Ver las notas de OT-00005" }));
    await waitFor(() => expect(api.get).toHaveBeenCalledWith("/produccion/wip/movimientos/", { params: { tipo: "nepa", busqueda: "OT-00005" } }));
  });

  it("el enlace antiguo del historial abre las notas; de ahí a la hoja y de vuelta", async () => {
    const user = abrir({}, "/produccion/nepa?vista=historial");
    expect(await screen.findByText("28 de 30 kg")).toBeInTheDocument();
    expect(screen.getByText("Diferencia por aclarar")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Con diferencia" }));
    await waitFor(() => expect(api.get).toHaveBeenCalledWith("/produccion/wip/movimientos/", { params: { tipo: "nepa", con_diferencia: 1 } }));
    await user.click(screen.getByRole("button", { name: "Ver nota NEPA-00009" }));
    const hoja = await screen.findByRole("article", { name: "Comprobante NEPA-00009" });
    expect(within(hoja).getByText("Almacenes ya aceptó 50 de los 200 kg de este ID")).toBeInTheDocument();
    expect(within(hoja).getByText("PED-2")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Volver" }));
    expect(await screen.findByRole("button", { name: "Con diferencia" })).toHaveAttribute("aria-pressed", "true");
  });
});
