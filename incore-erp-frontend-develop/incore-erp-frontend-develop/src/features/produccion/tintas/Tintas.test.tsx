import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type { Articulo, PedidoTintas, TintasAlmacen as DatosAlmacen, TintasEtapa as DatosEtapa } from "./tintas.types";

const http = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn(), patch: vi.fn() }));
vi.mock("@/api/api.config", () => ({ api: http }));

import { TintasAlmacen } from "./TintasAlmacen";
import { TintasEtapa } from "./TintasEtapa";

const BASE = "/inventario/tintas/";
const azul: Articulo = { clave: "tinta-1", tipo: "tinta", codigo: "TIN-0001", nombre: "Azul proceso", unidad: "kg", color: "Azul", clase: "PA", clase_label: "PA", proveedor: "", activo: true, saldo: "5.00" };
const alcohol: Articulo = { ...azul, clave: "solvente-2", tipo: "solvente", codigo: "SOL-0001", nombre: "Alcohol", color: "", clase: "alcohol", clase_label: "Alcohol", saldo: "50.00" };
const pedido = (extra: Partial<PedidoTintas> = {}): PedidoTintas => ({
  id: 7, numero: "PT-00001", estado: "pendiente", estado_label: "Por entregar", operacion: 3, orden_produccion: { id: 5, numero: "OT-00005" }, maquina: "FLEX-01",
  observaciones: "", pedido_por: "ana", pedido_en: "2026-01-05T13:00:00Z", entregado_por: null, entregado_en: null, motivo_entrega: "", recibido_por: null,
  recibido_en: null, motivo_recepcion: "", motivo_anulacion: "",
  lineas: [
    { id: 11, camara: 1, articulo: azul, pedida: "7.00", entregada: null, recibida: null },
    { id: 12, camara: 1, articulo: alcohol, pedida: "8.00", entregada: null, recibida: null },
  ], ...extra,
});
const etapa = (extra: Partial<DatosEtapa> = {}): DatosEtapa => ({
  puede_pedir: true, puede_entregar: false, admite_pedidos: true, articulos: [azul, alcohol],
  propuesta: [{ camara: 1, color: "Azul", tinta: "tinta-1", solvente: "solvente-2" }, { camara: 2, color: "Rojo", tinta: null, solvente: null }],
  pedidos: [], en_area: [], devoluciones: [], ...extra,
});
const almacen = (extra: Partial<DatosAlmacen> = {}): DatosAlmacen => ({
  puede_pedir: false, puede_entregar: true, articulos: [azul, alcohol], pedidos: [], devoluciones: [], movimientos: [], ...extra,
});

function abrir(datos: DatosEtapa | DatosAlmacen, pantalla: ReactNode) {
  http.get.mockResolvedValue(datos);
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(<QueryClientProvider client={client}>{pantalla}</QueryClientProvider>);
  return userEvent.setup();
}

/** La ventana enfoca su primer campo en el siguiente cuadro; escribir antes perdería teclas. */
const enfocado = (label: string | RegExp) => waitFor(() => expect(screen.getByLabelText(label)).toHaveFocus());

beforeEach(() => Object.values(http).forEach(fn => fn.mockReset().mockResolvedValue({})));

describe("TintasEtapa", () => {
  it("pide por cámara con la tinta y el solvente propuestos", async () => {
    const user = abrir(etapa(), <TintasEtapa etapa={3} />);
    await user.click(await screen.findByRole("button", { name: "Pedir a Almacenes" }));
    const enviar = screen.getByRole("button", { name: "Enviar pedido" });
    await user.click(enviar);
    expect(screen.getByRole("alert")).toHaveTextContent("Escribe cuánto necesitas");
    const uno = within(screen.getByRole("group", { name: "Cámara 1 · Azul" }));
    expect(uno.getByLabelText("Tinta")).toHaveValue("tinta-1");
    await user.type(uno.getByLabelText("Kg de tinta"), "6,4");
    await user.type(uno.getByLabelText("Kg de solvente"), "5,5");
    const dos = within(screen.getByRole("group", { name: "Cámara 2 · Rojo" }));
    await user.type(dos.getByLabelText("Kg de tinta"), "3");
    await user.click(enviar);
    expect(screen.getByRole("alert")).toHaveTextContent("Elige la tinta de la cámara 2");
    await user.clear(dos.getByLabelText("Kg de tinta"));
    await user.click(enviar);
    await waitFor(() => expect(http.post).toHaveBeenCalledWith(`${BASE}pedidos/`, {
      operacion: 3, observaciones: "",
      lineas: [{ camara: 1, articulo: "tinta-1", cantidad: "6.4" }, { camara: 1, articulo: "solvente-2", cantidad: "5.5" }],
    }));
    await waitFor(() => expect(screen.queryByRole("form", { name: "Pedir tintas y solventes" })).not.toBeInTheDocument());
  });

  it("recibe lo entregado y pide motivo si falta", async () => {
    const p = pedido({ estado: "entregado", estado_label: "En tránsito" });
    p.lineas = p.lineas.map(l => ({ ...l, entregada: l.pedida }));
    const user = abrir(etapa({ pedidos: [p] }), <TintasEtapa etapa={3} />);
    await user.click(await screen.findByRole("button", { name: "Recibir PT-00001" }));
    await enfocado(/Azul proceso/);
    const tinta = screen.getByLabelText(/Azul proceso/);
    const confirmar = screen.getByRole("button", { name: "Confirmar recepción" });
    expect(tinta).toHaveValue("7");
    expect(confirmar).toBeEnabled();
    await user.clear(tinta);
    await user.type(tinta, "6,5");
    expect(confirmar).toBeDisabled();
    await user.type(screen.getByLabelText("Motivo de la diferencia"), "Derrame");
    await user.click(confirmar);
    await waitFor(() => expect(http.post).toHaveBeenCalledWith(`${BASE}pedidos/7/recibir/`, { lineas: [{ linea: 11, cantidad: "6.5" }, { linea: 12, cantidad: "8" }], motivo: "Derrame" }));
  });

  it("no suma dos veces lo que ya se escribió a mano en la cámara", async () => {
    const p = pedido({ estado: "entregado", estado_label: "En tránsito" });
    p.lineas = p.lineas.map(l => ({ ...l, entregada: l.pedida }));
    const antes = pedido({ id: 6, estado: "recibido", lineas: [{ id: 9, camara: 1, articulo: alcohol, pedida: "2.00", entregada: "2.00", recibida: "2.00" }] });
    // La tinta la escribió a mano; el solvente viene de otro pedido ya recibido.
    const user = abrir(etapa({ pedidos: [p, antes] }), <TintasEtapa etapa={3} camaras={[{ camara: 1, tinta_inicial: "7.000", solvente_inicial: "2.000" }]} />);
    await user.click(await screen.findByRole("button", { name: "Recibir PT-00001" }));
    await user.click(screen.getByRole("checkbox", { name: /La cámara 1 ya tiene 7,00 kg escritos a mano/ }));
    await user.click(screen.getByRole("button", { name: "Confirmar recepción" }));
    await waitFor(() => expect(http.post).toHaveBeenCalledWith(`${BASE}pedidos/7/recibir/`, { lineas: [{ linea: 11, cantidad: "7" }, { linea: 12, cantidad: "8" }], motivo: "", incluidas: [11] }));
  });

  it("devuelve el sobrante con el peso final propuesto", async () => {
    const user = abrir(etapa({ en_area: [{ articulo: azul, recibida: "7.00", devuelta: "0.00", por_devolver: "7.00", sugerida: "4.50" }] }), <TintasEtapa etapa={3} />);
    await user.click(await screen.findByRole("button", { name: "Devolver Azul proceso" }));
    await enfocado("Cantidad (kg)");
    expect(screen.getByLabelText("Cantidad (kg)")).toHaveValue("4,5");
    await user.click(screen.getByRole("button", { name: "Enviar a Almacenes" }));
    await waitFor(() => expect(http.post).toHaveBeenCalledWith(`${BASE}devoluciones/`, { operacion: 3, articulo: "tinta-1", cantidad: "4.5", motivo: "Sobrante del trabajo" }));
  });

  it("no deja pedir en una etapa terminada", async () => {
    abrir(etapa({ admite_pedidos: false }), <TintasEtapa etapa={3} />);
    expect(await screen.findByText(/Todavía no se pidió nada/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Pedir a Almacenes" })).not.toBeInTheDocument();
  });
});

describe("TintasAlmacen", () => {
  it("propone lo que alcanza con lo que hay y exige motivo", async () => {
    const user = abrir(almacen({ pedidos: [pedido()] }), <TintasAlmacen />);
    await user.click(await screen.findByRole("button", { name: "Entregar PT-00001" }));
    expect(screen.getByLabelText(/Azul proceso, cámara 1/)).toHaveValue("5");
    const entregar = screen.getByRole("button", { name: "Entregar" });
    expect(entregar).toBeDisabled();
    await user.click(screen.getByRole("button", { name: "No hay más" }));
    await user.click(entregar);
    await waitFor(() => expect(http.post).toHaveBeenCalledWith(`${BASE}pedidos/7/entregar/`, { lineas: [{ linea: 11, cantidad: "5" }, { linea: 12, cantidad: "8" }], motivo: "No hay más" }));
  });

  it("no entrega más de lo pedido ni de lo que hay", async () => {
    const user = abrir(almacen({ pedidos: [pedido()] }), <TintasAlmacen />);
    await user.click(await screen.findByRole("button", { name: "Entregar PT-00001" }));
    const tinta = screen.getByLabelText(/Azul proceso, cámara 1/);
    await user.clear(tinta);
    await user.type(tinta, "7");
    await user.click(screen.getByRole("button", { name: "Entregar" }));
    expect(screen.getByRole("alert")).toHaveTextContent("Solo hay 5 kg de Azul proceso.");
    await user.clear(tinta);
    await user.type(tinta, "8");
    await user.click(screen.getByRole("button", { name: "Entregar" }));
    expect(screen.getByRole("alert")).toHaveTextContent("Solo pidieron 7 kg de Azul proceso.");
    expect(http.post).not.toHaveBeenCalled();
  });

  it("añade una tinta con lo que hay y corrige una cantidad", async () => {
    const user = abrir(almacen(), <TintasAlmacen />);
    await user.click(await screen.findByText("Más opciones"));
    await user.click(screen.getByRole("button", { name: "Añadir tinta o solvente" }));
    await enfocado("Tipo");
    await user.type(screen.getByLabelText("Nombre"), "Rojo cálido");
    expect(screen.getByRole("button", { name: "Guardar" })).toBeDisabled();
    await user.type(screen.getByLabelText("Color"), "Rojo");
    await user.type(screen.getByLabelText("Saldo actual (kg)"), "12,5");
    await user.click(screen.getByRole("button", { name: "Guardar" }));
    await waitFor(() => expect(http.post).toHaveBeenCalledWith(`${BASE}articulos/`, expect.objectContaining({ tipo: "tinta", nombre: "Rojo cálido", color: "Rojo", codigo: "", saldo: "12.5" })));
    await user.click(await screen.findByRole("button", { name: "Corregir cantidad de Alcohol" }));
    await user.type(screen.getByLabelText(/Lo que contaste/), "0");
    await user.click(screen.getByRole("button", { name: "Se contó todo" }));
    await user.click(screen.getByRole("button", { name: "Guardar" }));
    await waitFor(() => expect(http.post).toHaveBeenCalledWith(`${BASE}articulos/solvente-2/ajuste/`, { contado: "0", motivo: "Se contó todo" }));
  });

  it("solo muestra lo cerrado si se pide", async () => {
    const user = abrir(almacen({ puede_entregar: false, pedidos: [pedido({ estado: "recibido", estado_label: "Recibido" })] }), <TintasAlmacen />);
    expect(await screen.findByText("No hay pedidos por entregar.")).toBeInTheDocument();
    await user.click(screen.getByText("Más opciones"));
    await user.click(screen.getByRole("button", { name: "Todos los pedidos" }));
    expect(screen.getByText("PT-00001")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Entregar|Entró más/ })).not.toBeInTheDocument();
  });
});
