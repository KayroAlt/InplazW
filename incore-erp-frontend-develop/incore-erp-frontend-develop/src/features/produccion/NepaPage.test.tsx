import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type { AvanceNepa, Entrega, ListoNepa, NotaNepa } from "./wip/wip.types";

const api = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn() }));
vi.mock("@/api/api.config", () => ({ api }));

import NepaPage from "./NepaPage";

const orden = { id: 5, numero: "OT-00005", estado: "en_proceso" };
const deQuien = { orden_produccion: orden, cliente: "Cliente Andino", pedido: "PED-2", producto: "Bolsa 25×40" };
const listo: ListoNepa = {
  ...deQuien, operacion: 1, origen: "Confección", destino: "Almacenes", area_origen: null, motivo: "", kg: "120.00", requiere_visto_bueno: false,
  fecha_entrega: null, kg_objetivo: "200.00", kg_aceptados: "50.00", kg_en_transito: "30.00", unidades: 2400, bultos: 5, terminado: false,
};
const otro: ListoNepa = { ...listo, operacion: 2, orden_produccion: { id: 7, numero: "OT-00007" }, pedido: "PED-7", kg: "50.00", unidades: 1000, bultos: 2, terminado: true };
const deRefilado: ListoNepa = { ...listo, operacion: 3, orden_produccion: { id: 8, numero: "OT-00008" }, origen: "Refilado", kg: "80.00", unidades: 4, bultos: 4 };
const linea: Entrega = {
  ...deQuien, id: 9, numero: "NEPA-00009", origen: "Confección", destino: "Almacenes", es_nepa: true, bultos: 2, nota: 9, unidades: 600, sin_procesar: false, motivo_desvio: "",
  kg: "30.00", kg_recibidos: null, kg_diferencia: null, estado: "en_transito", estado_label: "En tránsito", es_apertura: false,
  calidad_por: "Ana", observaciones: "", motivo: "", entregada_por: "Luis", entregada_en: "2026-12-22T15:00:00Z", cerrada_por: "", cerrada_en: null,
  diferencia_estado: "", diferencia_label: "", diferencia_nota: "", diferencia_por: "",
};
const nota: NotaNepa = {
  id: 9, numero: "NEPA-00009", turno: "Diurno", recibio: "", origen: "Confección", estado: "en_transito", es_apertura: false, calidad_por: "Ana", observaciones: "", motivo: "",
  entregada_por: "Luis", entregada_en: "2026-12-22T15:00:00Z", cerrada_por: "", cerrada_en: null, kg: "70.00", bultos: 5,
  lineas: [linea, { ...linea, id: 10, orden_produccion: otro.orden_produccion, pedido: "PED-7", kg: "40.00", unidades: 800, bultos: 3 }],
};
const conDiferencia: Entrega = { ...linea, id: 8, nota: 8, numero: "NEPA-00008", estado: "recibida", kg_recibidos: "28.00", kg_diferencia: "2.00", motivo: "Falta un bulto", cerrada_por: "Nora", diferencia_estado: "pendiente" };
const avance: AvanceNepa = { ...deQuien, fecha_entrega: null, kg_objetivo: "200.00", kg_aceptados: "50.00", kg_en_camino: "30.00", kg_por_aclarar: "0.00", kg_listos: "120.00", kg_en_proceso: "0.00", sin_mas_material: false, completo: false, notas: 2 };
const completo: AvanceNepa = { ...avance, orden_produccion: { id: 6, numero: "OT-00006", estado: "completada" }, kg_aceptados: "196.00", kg_en_camino: "0.00", kg_listos: "0.00", sin_mas_material: true, completo: true, notas: 1 };

function abrir(extra = {}, url = "/produccion/nepa", rutas: Record<string, unknown> = {}) {
  const respuestas: Record<string, unknown> = {
    "/produccion/wip/nepa/": { puede_ejecutar: true, listos: [listo], en_transito: [nota], diferencias: [], avance: [avance, completo], ...extra },
    "/produccion/wip/notas/": { total: 2, por_pagina: 50, notas: [nota, { ...nota, id: 8, numero: "NEPA-00008", estado: "recibida", kg: "30.00", lineas: [conDiferencia] }] },
    "/produccion/wip/notas/9/": nota,
    ...rutas,
  };
  api.get.mockImplementation((ruta: string) => Promise.resolve(respuestas[ruta]));
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(<QueryClientProvider client={client}><MemoryRouter initialEntries={[url]}><Routes><Route path="/produccion/nepa" element={<NepaPage />} /></Routes></MemoryRouter></QueryClientProvider>);
  return userEvent.setup();
}
const boton = (name: string) => screen.findByRole("button", { name });
const marcar = (numero: string) => screen.findByRole("checkbox", { name: `Entregar ${numero}` });
const campo = (nombre: string, numero: string) => screen.getByRole("textbox", { name: `${nombre} de ${numero}` });
const enviado = (ruta: string, datos: object) => waitFor(() => expect(api.post).toHaveBeenCalledWith(`/produccion/wip/${ruta}/`, datos));

describe("NepaPage", () => {
  beforeEach(() => {
    api.get.mockReset();
    api.post.mockReset().mockResolvedValue({ exito: true, mensaje: "Hecho.", nota: 12, numero: "NEPA-00012" });
  });

  it("resume cada pestaña y dice dónde están los kg", async () => {
    abrir();
    expect(await screen.findByText("1 ID por entregar, 1 nota por recibir")).toBeInTheDocument();
    expect(screen.getByText("1 de 2 sin terminar")).toBeInTheDocument();
    expect(await screen.findByText("2 guardadas")).toBeInTheDocument();
    expect(screen.queryByRole("region", { name: "Diferencias por aclarar" })).not.toBeInTheDocument();
  });

  it("entrega dos ID de un área en una sola nota", async () => {
    const user = abrir({ listos: [listo, otro, deRefilado] });
    await user.click(await marcar("OT-00005"));
    await user.click(await marcar("OT-00007"));
    await user.click(screen.getByRole("button", { name: "Entregar 2 ID" }));
    await enviado("notas", { lineas: [{ operacion: 1, unidades: 2400, kg: "120.00", bultos: 5 }, { operacion: 2, unidades: 1000, kg: "50.00", bultos: 2 }], calidad_por: "", observaciones: "" });
    expect(await screen.findByRole("status")).toHaveTextContent("2 ID van en camino con 170 kg. Falta que Almacenes reciba la nota.");
    expect(screen.getByRole("button", { name: "Ver nota NEPA-00012" })).toBeInTheDocument();
  });

  it("marcar un ID de otra área empieza otra nota", async () => {
    const user = abrir({ listos: [listo, otro, deRefilado] });
    await user.click(await marcar("OT-00005"));
    await user.click(await marcar("OT-00008"));
    expect(await marcar("OT-00005")).not.toBeChecked();
    await user.click(screen.getByRole("button", { name: "Entregar 1 ID" }));
    await enviado("notas", { lineas: [{ operacion: 3, unidades: 4, kg: "80.00", bultos: 4 }], calidad_por: "", observaciones: "" });
  });

  it("un ID abierto se entrega por partes y propone los kg y la UFE", async () => {
    const user = abrir();
    await user.click(await marcar("OT-00005"));
    await user.clear(campo("Unidades", "OT-00005"));
    await user.type(campo("Unidades", "OT-00005"), "1000");
    expect([campo("Kg", "OT-00005"), campo("UFE", "OT-00005")].map(c => (c as HTMLInputElement).value)).toEqual(["50", "3"]);
    expect(screen.getByText("Entrega parcial: quedan 1.400 bolsas y 70 kg en el área.")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Entregar 1 ID" }));
    await enviado("notas", { lineas: [{ operacion: 1, unidades: 1000, kg: "50.00", bultos: 3 }], calidad_por: "", observaciones: "" });
  });

  it("si lo contado no coincide con lo anotado, no sale y lleva a corregir", async () => {
    const user = abrir({ listos: [otro] });
    await user.click(await marcar("OT-00007"));
    await user.clear(campo("Kg", "OT-00007"));
    await user.type(campo("Kg", "OT-00007"), "48");
    expect(screen.getByText(/faltan 2 kg/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Corregir OT-00007" })).toHaveAttribute("href", "/produccion/ejecucion?id=7");
    await user.click(screen.getByRole("button", { name: "Entregar 1 ID" }));
    expect(screen.getByRole("alert")).toHaveTextContent("OT-00007 no coincide con lo anotado. Corrígelo antes de entregar.");
    expect(api.post).not.toHaveBeenCalled();
  });

  it("pide las tres cantidades y el visto bueno de Calidad si falta", async () => {
    const user = abrir({ listos: [{ ...listo, kg: null, bultos: null, requiere_visto_bueno: true }] });
    expect(await screen.findByText("2.400 bolsas, se pesa al entregar")).toBeInTheDocument();
    await user.click(await marcar("OT-00005"));
    const entregar = screen.getByRole("button", { name: "Entregar 1 ID" });
    await user.type(campo("Kg", "OT-00005"), "28,5");
    await user.click(entregar);
    expect(screen.getByRole("alert")).toHaveTextContent("Completa las tres cantidades de OT-00005.");
    await user.type(campo("UFE", "OT-00005"), "4");
    await user.click(entregar);
    expect(screen.getByRole("alert")).toHaveTextContent("Escribe quién de Calidad dio el visto bueno.");
    await user.type(screen.getByLabelText(/Calidad/), "Ana");
    await user.click(entregar);
    await enviado("notas", { lineas: [{ operacion: 1, unidades: 2400, kg: "28.50", bultos: 4 }], calidad_por: "Ana", observaciones: "" });
  });

  it("lo que está de paso en otra área sale de esa área", async () => {
    const user = abrir({ listos: [{ ...listo, origen: "Refilado", area_origen: 7, motivo: "Hay que cortarlo", unidades: 3, bultos: 3 }] });
    expect(await screen.findByText("Está fuera de la ruta: hay que cortarlo")).toBeInTheDocument();
    await user.click(await marcar("OT-00005"));
    await user.click(screen.getByRole("button", { name: "Entregar 1 ID" }));
    await enviado("notas", { lineas: [{ operacion: 1, area_origen: 7, unidades: 3, kg: "120.00", bultos: 3 }], calidad_por: "", observaciones: "" });
  });

  it("Almacenes recibe la nota completa y dice quién la recibió", async () => {
    const user = abrir();
    await user.click(await boton("Recibir NEPA-00009"));
    await user.click(screen.getByRole("button", { name: "Autorizar y recibir" }));
    expect(screen.getByRole("alert")).toHaveTextContent("Escribe quién recibió el producto.");
    await user.type(screen.getByLabelText("¿Quién recibió el producto?"), "Omar");
    await user.click(screen.getByRole("button", { name: "Autorizar y recibir" }));
    await enviado("notas/9/recibir", { recibio: "Omar" });
    expect(await screen.findByRole("status")).toHaveTextContent("Almacenes recibió 70 kg. Entrega cerrada.");
  });

  it("no recibe con un motivo y muestra el error del servidor", async () => {
    api.post.mockRejectedValueOnce({ details: { exito: false, mensaje: "La nota NEPA-00009 ya está recibida." } });
    const user = abrir();
    await user.click(await boton("No recibir NEPA-00009"));
    const confirmar = screen.getByRole("button", { name: "Confirmar que no se recibe" });
    expect(confirmar).toBeDisabled();
    await user.click(screen.getByRole("button", { name: "Sin etiqueta" }));
    await user.click(confirmar);
    expect(await screen.findByRole("alert")).toHaveTextContent("ya está recibida");
    await user.click(confirmar);
    await enviado("notas/9/no-recibir", { motivo: "Sin etiqueta" });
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
    expect(await marcar("OT-00005")).toBeInTheDocument();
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
    expect(screen.queryByRole("button", { name: /^(Recibir|No recibir|Aclarar) .*0/ })).not.toBeInTheDocument();
    expect(screen.queryByRole("checkbox")).not.toBeInTheDocument();
  });

  it("dice cuánto falta de cada pedido y lleva a sus notas", async () => {
    const user = abrir({}, "/produccion/nepa?vista=avance");
    const tabla = await screen.findByRole("table");
    expect(within(tabla).getByText("150 kg")).toBeInTheDocument();
    expect(within(tabla).getByRole("img", { name: "OT-00005: en almacenes 50 kg, en camino 30 kg, listo 120 kg" })).toBeInTheDocument();
    expect(within(tabla).queryByText("OT-00006")).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Terminados" }));
    expect(screen.getByText("OT-00006")).toBeInTheDocument();
    expect(screen.getByText("Terminado")).toBeInTheDocument();
    expect(screen.getByText("4 kg menos que lo pedido")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Todos" }));
    await user.click(screen.getByRole("button", { name: "Ver las notas de OT-00005" }));
    await waitFor(() => expect(api.get).toHaveBeenCalledWith("/produccion/wip/notas/", { params: { busqueda: "OT-00005" } }));
  });

  it("el enlace antiguo del historial abre las notas; de ahí a la hoja y de vuelta", async () => {
    const user = abrir({}, "/produccion/nepa?vista=historial");
    expect(await screen.findByText("Diferencia por aclarar")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Recibidas" }));
    await waitFor(() => expect(api.get).toHaveBeenCalledWith("/produccion/wip/notas/", { params: { estado: "recibida" } }));
    await user.click(screen.getByRole("button", { name: "Ver nota NEPA-00009" }));
    const hoja = await screen.findByRole("article", { name: "Nota NEPA-00009" });
    expect(within(hoja).getByText("Autorizó, encargado de Almacenes")).toBeInTheDocument();
    expect(within(hoja).getByText("Cliente Andino, pedido PED-7")).toBeInTheDocument();
    expect(within(hoja).getByRole("row", { name: "Total 1.400 70 5" })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Volver" }));
    expect(await screen.findByRole("button", { name: "Recibidas" })).toHaveAttribute("aria-pressed", "true");
  });
});
