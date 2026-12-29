import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type { Entrega } from "./wip/wip.types";

const api = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn() }));
vi.mock("@/api/api.config", () => ({ api }));

import NepaPage from "./NepaPage";
import WipPage from "./WipPage";

// La ventana enfoca su primer campo en el siguiente cuadro: aquí, al instante, para no cortar lo que se escribe.
vi.stubGlobal("requestAnimationFrame", (enfocar: FrameRequestCallback) => { enfocar(0); return 0; });

const orden = { id: 5, numero: "OT-00005" };
const entrega: Entrega = {
  id: 9, numero: "WIP-00009", orden_produccion: orden, cliente: "Cliente Andino", origen: "Extrusión", destino: "Confección", es_nepa: false, producto: "Bolsa", bultos: 2, sin_procesar: false, motivo_desvio: "",
  kg: "50.00", kg_recibidos: null, kg_diferencia: null, estado: "en_transito", estado_label: "En tránsito", es_apertura: false,
  calidad_por: "Ana", observaciones: "", motivo: "", entregada_por: "Luis", entregada_en: "2026-12-22T15:00:00Z", cerrada_por: "", cerrada_en: null,
  diferencia_estado: "", diferencia_label: "", diferencia_nota: "", diferencia_por: "",
};
const listo = {
  operacion: 1, orden_produccion: orden, cliente: "Cliente Andino", producto: "Bolsa", origen: "Extrusión", destino: "Confección",
  kg: "1200.50", requiere_visto_bueno: true, area_origen: null, sin_procesar: false, motivo: "",
  destinos: [{ id: 7, nombre: "Refilado" }],
};
const areas = [{ id: 1, nombre: "Extrusión" }, { id: 7, nombre: "Refilado" }, { id: 2, nombre: "Confección" }];
const enRefilado = { ...listo, origen: "Refilado", area_origen: 7, kg: "50.00", motivo: "Bobina mal enrollada", destinos: [{ id: 1, nombre: "Extrusión" }] };

function abrir(respuestas: Record<string, unknown>, url = "/produccion/wip") {
  api.get.mockImplementation((ruta: string) => Promise.resolve(respuestas[ruta]));
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(<QueryClientProvider client={client}><MemoryRouter initialEntries={[url]}><Routes>
    <Route path="/produccion/wip" element={<WipPage />} />
    <Route path="/produccion/nepa" element={<NepaPage />} />
  </Routes></MemoryRouter></QueryClientProvider>);
  return userEvent.setup();
}
const entregas = (extra = {}) => ({ "/produccion/wip/": { puede_ejecutar: true, areas, listos: [listo], de_paso: [], otros: [], en_transito: [entrega], ...extra } });

describe("WipPage", () => {
  beforeEach(() => {
    api.get.mockReset();
    api.post.mockReset().mockResolvedValue({ exito: true, mensaje: "Hecho.", entrega: 12, numero: "WIP-00012" });
  });

  const desdeExtrusion = () => screen.findByRole("button", { name: "Entregar OT-00005 desde Extrusión" });
  const enviar = () => screen.getByRole("button", { name: "Entregar" });

  it("entrega una parte, con sus rollos y el visto bueno de Calidad, y abre el comprobante", async () => {
    const user = abrir({ ...entregas(), "/produccion/wip/12/": { ...entrega, id: 12, numero: "WIP-00012", sigue: "Almacenes" } });
    await user.click(await desdeExtrusion());
    const cantidad = screen.getByLabelText(/Kg que entregas/);
    expect(cantidad).toHaveValue("1.200,5");
    await user.click(enviar());
    expect(screen.getByRole("alert")).toHaveTextContent("Escribe cuántos rollos son.");
    await user.type(screen.getByLabelText(/Cuántos rollos/), "4");
    await user.click(enviar());
    expect(screen.getByRole("alert")).toHaveTextContent("Escribe quién de Calidad dio el visto bueno.");
    await user.type(screen.getByLabelText(/Calidad/), "Ana");
    await user.clear(cantidad);
    await user.type(cantidad, "1200,51");
    await user.click(enviar());
    expect(screen.getByRole("alert")).toHaveTextContent("Como máximo 1.200,5 kg.");
    expect(api.post).not.toHaveBeenCalled();
    await user.clear(cantidad);
    await user.type(cantidad, "200");
    expect(screen.getByText("Quedan 1.000,5 kg para otra entrega.")).toBeInTheDocument();
    await user.click(enviar());
    await waitFor(() => expect(api.post).toHaveBeenCalledWith("/produccion/wip/entregar/", { operacion: 1, kg: "200.00", bultos: 4, calidad_por: "Ana", observaciones: "" }));
    expect(await screen.findByRole("status")).toHaveTextContent("200 kg van en camino. Falta que Confección los reciba.");
    await user.click(screen.getByRole("button", { name: "Ver comprobante WIP-00012" }));
    expect(await screen.findByRole("article", { name: "Comprobante WIP-00012" })).toBeInTheDocument();
  });

  it("no pide el visto bueno si la calidad final está aprobada", async () => {
    const user = abrir(entregas({ listos: [{ ...listo, requiere_visto_bueno: false }] }));
    await user.click(await desdeExtrusion());
    expect(screen.queryByLabelText(/Calidad/)).not.toBeInTheDocument();
    await user.type(screen.getByLabelText(/Cuántos rollos/), "4");
    await user.click(enviar());
    await waitFor(() => expect(api.post).toHaveBeenCalledWith("/produccion/wip/entregar/", expect.objectContaining({ kg: "1200.50", calidad_por: "" })));
  });

  it("recibe todo con un toque", async () => {
    const user = abrir(entregas());
    await user.click(await screen.findByRole("button", { name: "Recibir WIP-00009" }));
    expect(screen.getByText("Cuenta 2 rollos y mira el peso.")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Sí, llegó todo" }));
    await waitFor(() => expect(api.post).toHaveBeenCalledWith("/produccion/wip/9/recibir/", { kg: "50.00", motivo: "" }));
    expect(await screen.findByRole("status")).toHaveTextContent("Confección recibió 50 kg de OT-00005.");
  });

  it("pide el motivo si llegan menos kg", async () => {
    const user = abrir(entregas());
    await user.click(await screen.findByRole("button", { name: "Llegó menos en WIP-00009" }));
    const cantidad = screen.getByLabelText(/Kg que llegaron/);
    const confirmar = screen.getByRole("button", { name: "Confirmar" });
    expect(confirmar).toBeDisabled();
    await user.click(screen.getByRole("button", { name: "Rollo dañado" }));
    await user.type(cantidad, "50");
    await user.click(confirmar);
    expect(screen.getByRole("alert")).toHaveTextContent("Debe ser menos de 50 kg.");
    await user.clear(cantidad);
    await user.type(cantidad, "48");
    expect(screen.getByText("Faltan 2 kg. Queda anotado en el comprobante.")).toBeInTheDocument();
    await user.click(confirmar);
    await waitFor(() => expect(api.post).toHaveBeenCalledWith("/produccion/wip/9/recibir/", { kg: "48.00", motivo: "Rollo dañado" }));
  });

  it("devuelve con motivo y muestra el error del servidor", async () => {
    api.post.mockRejectedValue({ details: { exito: false, mensaje: "La entrega WIP-00009 ya está recibida." } });
    const user = abrir(entregas());
    await user.click(await screen.findByRole("button", { name: "Devolver WIP-00009" }));
    await user.click(screen.getByRole("button", { name: "Otro motivo" }));
    await user.type(screen.getByLabelText("Escribe el motivo"), "Medida equivocada");
    await user.click(screen.getByRole("button", { name: "Devolver" }));
    await waitFor(() => expect(api.post).toHaveBeenCalledWith("/produccion/wip/9/devolver/", { motivo: "Medida equivocada" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("ya está recibida");
  });

  describe("con bobinas anotadas", () => {
    const bobinas = [{ id: 11, numero: "1", kg: "104.00" }, { id: 12, numero: "2", kg: "103.00" }, { id: 13, numero: "3", kg: "103.38" }];
    const conBobinas = { ...listo, kg: "310.38", bobinas };
    const casilla = (nombre: RegExp) => screen.getByRole("checkbox", { name: nombre });
    const entregado = (datos: object) => waitFor(() => expect(api.post).toHaveBeenCalledWith("/produccion/wip/entregar/", datos));

    it("marca las que pasan, sin escribir kilos ni rollos", async () => {
      const user = abrir(entregas({ listos: [conBobinas] }));
      expect(await screen.findByText("Bobinas 1, 2 y 3")).toBeInTheDocument();
      await user.click(await desdeExtrusion());
      expect(screen.queryByLabelText(/Kg que entregas|Cuántos rollos/)).not.toBeInTheDocument();
      expect(screen.getByText("3 de 3 · 310,38 kg")).toBeInTheDocument();
      await user.click(screen.getByRole("button", { name: "Quitar todas" }));
      await user.click(enviar());
      expect(screen.getByRole("alert")).toHaveTextContent("Marca las bobinas que pasan.");
      await user.click(casilla(/Bobina 1 · 104 kg/));
      await user.click(casilla(/Bobina 2 /));
      expect(screen.getByText("2 de 3 · 207 kg")).toBeInTheDocument();
      expect(screen.getByText("Se queda en Extrusión: bobina 3, 103,38 kg.")).toBeInTheDocument();
      await user.type(screen.getByLabelText(/Calidad/), "Ana");
      await user.click(enviar());
      await entregado({ operacion: 1, kg: "207.00", bultos: 2, bobinas: [11, 12], calidad_por: "Ana", observaciones: "" });
    });

    it("deja entregar por kilos lo que no tiene bobina", async () => {
      const user = abrir(entregas({ listos: [{ ...conBobinas, kg: "330.38" }] }));
      await user.click(await desdeExtrusion());
      await user.click(screen.getByRole("button", { name: "Entregar los 20 kg que no tienen bobina anotada" }));
      expect(screen.getByLabelText(/Kg que entregas/)).toHaveValue("20");
      await user.type(screen.getByLabelText(/Cuántos rollos/), "1");
      await user.type(screen.getByLabelText(/Calidad/), "Ana");
      await user.click(enviar());
      await entregado({ operacion: 1, kg: "20.00", bultos: 1, calidad_por: "Ana", observaciones: "" });
    });

    it("desde un área de paso descuenta la merma del peso", async () => {
      const user = abrir(entregas({ listos: [], de_paso: [{ ...enRefilado, kg: "207.00", bobinas: bobinas.slice(0, 2) }] }));
      await user.click(await screen.findByRole("button", { name: "Entregar OT-00005 desde Refilado" }));
      await user.click(casilla(/Bobina 2 /));
      await user.click(screen.getByRole("button", { name: "Una parte se perdió" }));
      await user.type(screen.getByLabelText(/Kg que se perdieron/), "4");
      expect(screen.getByLabelText(/Kg que entregas/)).toHaveValue("100");
      await user.type(screen.getByLabelText(/Calidad/), "Ana");
      await user.click(enviar());
      await entregado({ operacion: 1, kg: "100.00", bultos: 1, bobinas: [11], calidad_por: "Ana", observaciones: "", area_origen: 7, kg_merma: "4.00" });
    });

    it("al recibir se quita la que no llegó", async () => {
      const user = abrir(entregas({ en_transito: [{ ...entrega, kg: "207.00", bobinas: bobinas.slice(0, 2).map(b => ({ ...b, llego: true })) }] }));
      await user.click(await screen.findByRole("button", { name: "Llegó menos en WIP-00009" }));
      await user.click(casilla(/Bobina 1 /));
      expect(screen.getByLabelText(/Kg que llegaron/)).toHaveValue("103");
      await user.click(screen.getByRole("button", { name: "Falta un rollo" }));
      await user.click(screen.getByRole("button", { name: "Confirmar" }));
      await waitFor(() => expect(api.post).toHaveBeenCalledWith("/produccion/wip/9/recibir/", { kg: "103.00", motivo: "Falta un rollo", bobinas: [12] }));
    });
  });

  it("quien solo consulta no ve acciones", async () => {
    abrir(entregas({ puede_ejecutar: false, de_paso: [enRefilado] }));
    expect(await screen.findByRole("button", { name: "Ver comprobante WIP-00009" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Entregar OT|Recibir|Devolver|Llegó menos|merma|Mover/ })).not.toBeInTheDocument();
  });

  it("muestra solo lo del área elegida", async () => {
    const user = abrir(entregas({ de_paso: [enRefilado] }));
    await user.click(await screen.findByRole("button", { name: "Refilado" }));
    expect(screen.getByText("Nada viene en camino.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Entregar OT-00005 desde Refilado" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Entregar OT-00005 desde Extrusión" })).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Confección" }));
    expect(screen.getByRole("button", { name: "Recibir WIP-00009" })).toBeInTheDocument();
    expect(screen.getByText("No hay material listo para pasar.")).toBeInTheDocument();
  });

  it("manda material a un área fuera de la ruta, con motivo y sin pedir a Calidad", async () => {
    const user = abrir(entregas());
    await user.click(await desdeExtrusion());
    await user.click(within(screen.getByRole("group", { name: "¿A dónde va?" })).getByRole("button", { name: "Refilado" }));
    expect(screen.queryByLabelText(/Calidad/)).not.toBeInTheDocument();
    await user.type(screen.getByLabelText(/Cuántos rollos/), "1");
    await user.click(enviar());
    expect(screen.getByRole("alert")).toHaveTextContent("Elige por qué va a Refilado.");
    await user.click(screen.getByRole("button", { name: "Rollo mal enrollado" }));
    await user.click(enviar());
    await waitFor(() => expect(api.post).toHaveBeenCalledWith("/produccion/wip/entregar/", {
      operacion: 1, kg: "1200.50", bultos: 1, calidad_por: "", observaciones: "", destino: 7, motivo: "Rollo mal enrollado",
    }));
  });

  it("sigue desde el área de paso y descuenta la merma", async () => {
    const user = abrir(entregas({ de_paso: [enRefilado] }));
    expect(await screen.findByText("Pasó por Refilado: Bobina mal enrollada")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Entregar OT-00005 desde Refilado" }));
    await user.type(screen.getByLabelText(/Calidad/), "Ana");
    await user.type(screen.getByLabelText(/Cuántos rollos/), "1");
    await user.click(screen.getByRole("button", { name: "Una parte se perdió" }));
    await user.type(screen.getByLabelText(/se perdieron en Refilado/), "2");
    await user.click(enviar());
    expect(screen.getByRole("alert")).toHaveTextContent("hay más de 50 kg");
    const cantidad = screen.getByLabelText(/Kg que entregas/);
    await user.clear(cantidad);
    await user.type(cantidad, "48");
    await user.click(enviar());
    await waitFor(() => expect(api.post).toHaveBeenCalledWith("/produccion/wip/entregar/", {
      operacion: 1, kg: "48.00", bultos: 1, calidad_por: "Ana", observaciones: "", area_origen: 7, kg_merma: "2.00",
    }));
  });

  it("anota como merma lo que se perdió en el área de paso", async () => {
    const user = abrir(entregas({ de_paso: [enRefilado] }));
    await user.click(await screen.findByRole("button", { name: "Anotar desperdicio de OT-00005 en Refilado" }));
    await user.type(screen.getByLabelText(/Kg perdidos/), "50");
    await user.click(screen.getByRole("button", { name: "Corte de orillas" }));
    await user.click(screen.getByRole("button", { name: "Anotar desperdicio" }));
    await waitFor(() => expect(api.post).toHaveBeenCalledWith("/produccion/wip/merma-de-paso/", {
      operacion: 1, area_origen: 7, sin_procesar: false, kg: "50.00", motivo: "Corte de orillas",
    }));
  });

  it("mueve material sin trabajar eligiendo el área", async () => {
    const user = abrir(entregas({ otros: [{ ...listo, origen: "Confección", destino: "", kg: "70.00", sin_procesar: true, requiere_visto_bueno: false }] }));
    await user.click(await screen.findByRole("button", { name: "Mover otro material" }));
    await user.click(screen.getByRole("button", { name: /70 kg sin trabajar en Confección/ }));
    await user.type(screen.getByLabelText(/Cuántos paquetes/), "3");
    await user.click(enviar());
    expect(screen.getByRole("alert")).toHaveTextContent("Elige a dónde va.");
    await user.click(within(screen.getByRole("group", { name: "¿A dónde va?" })).getByRole("button", { name: "Refilado" }));
    await user.click(screen.getByRole("button", { name: "Hay que cortarlo" }));
    await user.click(enviar());
    await waitFor(() => expect(api.post).toHaveBeenCalledWith("/produccion/wip/entregar/", {
      operacion: 1, kg: "70.00", bultos: 3, calidad_por: "", observaciones: "", destino: 7, motivo: "Hay que cortarlo", sin_procesar: true,
    }));
  });

  it("muestra lo que hay en un área, cambia de área y abre un comprobante", async () => {
    const totales = { inicial: "10.00", entradas: "80.00", salidas: "60.00", saldo: "30.00", sin_peso: false };
    const linea = { nota: "", sin_peso: false, orden_produccion: orden };
    const user = abrir({
      "/produccion/wip/kardex-area/": {
        ...totales, areas: [{ id: 1, nombre: "Extrusión", kg: "30.00", ids: 1 }, { id: 7, nombre: "Refilado", kg: "0.00", ids: 0 }], area: { id: 1, nombre: "Extrusión" },
        desde: "2026-12-18", hasta: "2026-12-24", ids: [{ ...totales, orden_produccion: orden, producto: "Bolsa", cliente: "Cliente Andino", por_trabajar: "18.00", listo: "12.00" }],
        lineas: [
          { ...linea, fecha: "2026-12-22T15:00:00Z", tipo: "Producción", referencia: "L-1", entrada: "80.00", salida: null, saldo: "90.00", entrega: null, otra_area: "" },
          { ...linea, fecha: "2026-12-22T16:00:00Z", tipo: "Entrega", referencia: "WIP-00009", entrada: null, salida: "60.00", saldo: "30.00", entrega: 9, otra_area: "Confección" },
        ],
      },
      "/produccion/wip/9/": { ...entrega, sigue: "Almacenes" },
    }, "/produccion/wip?vista=area");
    const hay = await screen.findByRole("region", { name: "Lo que hay" });
    expect(within(hay).getByText("18 kg por trabajar, 12 kg listos para entregar")).toBeInTheDocument();
    const movimientos = within(screen.getByRole("region", { name: "Entradas y salidas" }));
    expect(movimientos.getAllByRole("row").map(f => f.textContent)).toEqual([
      "MovimientoKgQueda", expect.stringMatching(/^Entregó a Confección.*−6030$/), expect.stringMatching(/^Produjo.*Lote L-1\+8090$/),
    ]);
    await user.click(screen.getByRole("button", { name: /^Refilado/ }));
    await waitFor(() => expect(api.get).toHaveBeenCalledWith("/produccion/wip/kardex-area/", { params: expect.objectContaining({ area: 7 }) }));
    await user.click(await screen.findByRole("button", { name: "Otras fechas" }));
    expect(screen.getByLabelText("Desde")).toBeInTheDocument();
    await user.click(movimientos.getByRole("button", { name: "WIP-00009" }));
    expect(await screen.findByText("Es la última área, después sale por NEPA")).toBeInTheDocument();
  });

  it("busca un comprobante y vuelve a la misma búsqueda", async () => {
    const conDiferencia = { ...entrega, estado: "recibida", kg_recibidos: "48.00", kg_diferencia: "2.00", motivo: "Rollo dañado", cerrada_por: "Elena", cerrada_en: "2026-12-22T15:30:00Z" };
    const user = abrir({
      "/produccion/wip/movimientos/": { total: 1, por_pagina: 50, movimientos: [conDiferencia] },
      "/produccion/wip/9/": { ...conDiferencia, sigue: "Refilado" },
    }, "/produccion/wip?vista=movimientos");
    expect(await screen.findByText("50 kg entregados, 48 kg recibidos")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Con diferencia" }));
    await waitFor(() => expect(api.get).toHaveBeenCalledWith("/produccion/wip/movimientos/", { params: { tipo: "areas", con_diferencia: 1 } }));
    await user.type(screen.getByLabelText("Buscar"), "refil");
    await waitFor(() => expect(api.get).toHaveBeenCalledWith("/produccion/wip/movimientos/", { params: { tipo: "areas", con_diferencia: 1, busqueda: "refil" } }));
    await user.click(await screen.findByRole("button", { name: "Ver comprobante WIP-00009" }));
    const hoja = within(await screen.findByRole("article", { name: "Comprobante WIP-00009" }));
    for (const texto of ["Extrusión → Confección", "Después va a Refilado", "2 rollos", "Ana", "2 kg menos", "Motivo de la diferencia: rollo dañado", "Luis", "Elena", "22/12/2026, 11:30"]) {
      expect(hoja.getByText(texto)).toBeInTheDocument();
    }
    await user.click(screen.getByRole("button", { name: "Volver" }));
    expect(await screen.findByLabelText("Buscar")).toHaveValue("refil");
  });

  it("separa los lotes de los traspasos en el recorrido de un ID", async () => {
    const traspaso = { entrega: 9, numero: "WIP-00009", kg: "50.00", kg_diferencia: "2.00", estado: "recibida", es_nepa: false, es_apertura: false, origen: "Extrusión", destino: "Confección" };
    const parada = { de_paso: false, kg_recibio: "0.00", recibio: [], kg_produjo: "0.00", produjo: [], kg_perdio: "0.00", perdio: [], kg_entrego: "0.00", entrego: [] };
    const linea = { fecha: "2026-12-22T15:00:00Z", nota: "", entrada: "80.00", salida: null, sin_peso: false, saldo: "80.00", entrega: null, otra_area: "" };
    const user = abrir({
      "/produccion/ejecucion/": { ids: [] },
      "/produccion/wip/9/": { ...entrega, sigue: "Almacenes" },
      "/produccion/wip/kardex/5/": {
        orden_produccion: orden, producto: { nombre: "Bolsa" }, pedido: { cliente: "Cliente Andino" }, kg_objetivo: "100.00",
        almacenes: { aceptado: "20.00", por_recibir: "10.00", por_aclarar: "0.00", lineas: [{ ...linea, tipo: "Recepción", referencia: "NEPA-00001", entrada: "20.00", saldo: "20.00" }] },
        de_paso: [],
        areas: [{
          operacion: 1, etapa: "Extrusión", es_primera: true, recibido: null, producido: "80.00", no_conforme: "0.00", merma: "0.00",
          entregado: "50.00", en_transito: "0.00", por_procesar: null, saldo: "30.00", lineas: [{ ...linea, tipo: "Producción", referencia: "L-1" }],
        }],
        recorrido: [
          { ...parada, area: "Extrusión", saldo: "30.00", kg_produjo: "80.00", produjo: [{ lote: "L-1", kg: "80.00" }], kg_entrego: "50.00", entrego: [traspaso] },
          { ...parada, area: "Confección", saldo: "48.00", kg_recibio: "48.00", recibio: [{ ...traspaso, kg: "48.00" }] },
          { ...parada, area: "Refilado", saldo: "0.00", de_paso: true },
        ],
      },
    }, "/produccion/wip?vista=kardex&id=5");
    const extrusion = within(await screen.findByRole("region", { name: "Extrusión" }));
    expect(extrusion.getByText("Lote L-1")).toBeInTheDocument();
    expect(extrusion.getByText("Tiene 30 kg")).toBeInTheDocument();
    expect(within(screen.getByRole("region", { name: "Confección" })).getByText("2 kg menos")).toBeInTheDocument();
    expect(within(screen.getByRole("region", { name: "Refilado" })).getByText("Todavía no tiene nada de este ID.")).toBeInTheDocument();
    expect(within(screen.getByRole("region", { name: "Almacenes" })).getByText("10 kg por recibir.")).toBeInTheDocument();
    expect(screen.getByText("Producción · L-1")).toBeInTheDocument();
    await user.click(extrusion.getByRole("button", { name: "WIP-00009" }));
    expect(await screen.findByRole("article", { name: "Comprobante WIP-00009" })).toBeInTheDocument();
  });
});

describe("NEPA", () => {
  const listoNepa = {
    ...listo, destinos: undefined, origen: "Confección", destino: "Almacenes", kg: "120.00", requiere_visto_bueno: false,
    pedido: "PED-2", fecha_entrega: null, kg_objetivo: "200.00", kg_aceptados: "50.00", kg_en_transito: "30.00",
  };
  const nepa: Entrega = { ...entrega, numero: "NEPA-00009", origen: "Confección", destino: "Almacenes", es_nepa: true };
  const abrirNepa = (extra = {}) => abrir(
    { "/produccion/wip/nepa/": { puede_ejecutar: true, listos: [listoNepa], en_transito: [nepa], diferencias: [], ...extra } },
    "/produccion/nepa",
  );

  beforeEach(() => {
    api.get.mockReset();
    api.post.mockReset().mockResolvedValue({ exito: true, mensaje: "Hecho." });
  });

  it("es una pantalla aparte y el enlace antiguo lleva a ella", async () => {
    abrir({ "/produccion/wip/nepa/": { puede_ejecutar: true, listos: [listoNepa], en_transito: [], diferencias: [] } }, "/produccion/wip?vista=nepa");
    expect(await screen.findByRole("heading", { name: "NEPA", level: 1 })).toBeInTheDocument();
    expect(await screen.findByRole("button", { name: "Entregar OT-00005" })).toBeInTheDocument();
  });

  it("su historial solo pide entregas a Almacenes", async () => {
    abrir({ "/produccion/wip/movimientos/": { total: 1, por_pagina: 50, movimientos: [nepa] } }, "/produccion/nepa?vista=historial");
    expect(await screen.findByText("NEPA-00009")).toBeInTheDocument();
    expect(api.get).toHaveBeenCalledWith("/produccion/wip/movimientos/", { params: { tipo: "nepa" } });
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
    await waitFor(() => expect(api.post).toHaveBeenCalledWith("/produccion/wip/entregar/", { operacion: 1, kg: "100.00", calidad_por: "", observaciones: "" }));
  });

  it("sin peso por unidad pide los kg de la balanza", async () => {
    const user = abrirNepa({ listos: [{ ...listoNepa, kg: null, kg_objetivo: null }] });
    await user.click(await screen.findByRole("button", { name: "Entregar OT-00005" }));
    const confirmar = screen.getByRole("button", { name: "Confirmar entrega" });
    expect(confirmar).toBeDisabled();
    await user.type(screen.getByLabelText("Kg por entregar"), "28,5");
    await user.click(confirmar);
    await waitFor(() => expect(api.post).toHaveBeenCalledWith("/produccion/wip/entregar/", expect.objectContaining({ kg: "28.50" })));
  });

  it("rechaza con motivo", async () => {
    const user = abrirNepa();
    await user.click(await screen.findByRole("button", { name: "Rechazar NEPA-00009" }));
    const confirmar = screen.getByRole("button", { name: "Confirmar rechazo" });
    expect(confirmar).toBeDisabled();
    await user.type(screen.getByLabelText("Motivo"), "Mal selladas");
    await user.click(confirmar);
    await waitFor(() => expect(api.post).toHaveBeenCalledWith("/produccion/wip/9/devolver/", { motivo: "Mal selladas" }));
  });

  it("aclara los kg que faltaron", async () => {
    const user = abrirNepa({ diferencias: [{ ...nepa, estado: "recibida", kg_recibidos: "48.00", kg_diferencia: "2.00", motivo: "Faltó un paquete", diferencia_estado: "pendiente" }] });
    await user.click(await screen.findByRole("button", { name: "Aclarar NEPA-00009" }));
    await user.type(screen.getByLabelText("Explicación"), "Estaba en la mesa");
    const guardar = screen.getByRole("button", { name: "Guardar" });
    expect(guardar).toBeDisabled();
    await user.click(screen.getByRole("radio", { name: /Están en Confección/ }));
    await user.click(guardar);
    await waitFor(() => expect(api.post).toHaveBeenCalledWith("/produccion/wip/9/aclarar/", { resultado: "retornada", nota: "Estaba en la mesa" }));
  });
});
