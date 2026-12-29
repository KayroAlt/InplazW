import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, useLocation } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type { DetalleDia, FaltaPoner, MaquinaDia, ResumenAreaDia, TrabajoDia, TrabajosDia } from "./programacion.types";

const api = vi.hoisted(() => ({
  areas: vi.fn(), trabajosDia: vi.fn(), cola: vi.fn(), habilitar: vi.fn(), retirarHabilitacion: vi.fn(), reordenarCola: vi.fn(),
}));
vi.mock("./programacion.api", () => ({ programacionApi: api }));

import ColaProduccionPage from "./ColaProduccionPage";
import { addDays, lunesDe } from "./programacion.model";
import { kgTexto, leerKg } from "./trabajos-dia.model";

const HOY = "2026-12-22";
const LUNES = lunesDe(HOY);
const maquina = (n: number) => ({ id: 10 + n, codigo: `EXT-0${n}`, nombre: `EXT-0${n}`, estado: "operativo" });
const datosId = (id: number) => ({
  orden_produccion: { id, numero: `OT-${id}`, estado: "aprobada_jefe" },
  pedido: { id, numero: `PED-${id}`, cliente: "Cliente Andino", fecha_entrega: null } as TrabajoDia["pedido"],
  producto: { detalle_id: id, nombre: "Bolsa 40×50", medida: "", material: "bd", unidad: "kg" } as TrabajoDia["producto"],
});
const trabajo = (id: number, extra: Partial<TrabajoDia> = {}): TrabajoDia => ({
  ...datosId(id), habilitaciones: [id], kg_carga: "1000.00", kg_hechos: "0.00", kg_falta: "1000.00", kg_viene: "0.00",
  equipo_real: null, en_marcha: false, material: "listo", origen: null, ...extra,
});
const tarjeta = (n: number, extra: Partial<MaquinaDia> = {}): MaquinaDia => ({
  equipo: maquina(n), estado: "libre", parada: null, ajeno: null, en_plan: true, propuesta: null, trabajos: [], ...extra,
});
const falta = (id: number, n: number, extra: Partial<FaltaPoner> = {}): FaltaPoner => ({
  ...datosId(id), equipo: maquina(n), kg_quedan: "1200.50", kg_rechazados: "0.00", ...extra,
});
const detalle = (extra: Partial<DetalleDia> = {}): DetalleDia => ({
  area: { id: 1, nombre: "Extrusión" }, cronograma: { id: 50, numero: 100, version: 0 }, bloqueo: null, kg_rechazados: "0.00", sin_reponer: [],
  maquinas: [
    tarjeta(1, { estado: "trabajando", trabajos: [
      trabajo(1, { habilitaciones: [101, 102], kg_hechos: "250.00", kg_falta: "750.00", kg_viene: "300.00", en_marcha: true, material: null }), trabajo(2),
    ] }),
    tarjeta(2, { propuesta: 7 }),
  ],
  falta_poner: [falta(7, 2), falta(8, 1, { kg_quedan: "900.00", kg_rechazados: "200.00" })], ...extra,
});
const resumen = (id: number, nombre: string, extra: Partial<ResumenAreaDia> = {}): ResumenAreaDia => ({
  id, nombre, plan: "publicado", trabajos: 2, kg_carga: "2000.00", kg_hechos: "250.00", maquinas_libres: 1, ...extra,
});
const dia = (extra: Partial<TrabajosDia> = {}): TrabajosDia => ({
  jornada: HOY, hoy: HOY,
  dias: Array.from({ length: 7 }, (_, i) => ({ fecha: addDays(LUNES, i), kg_hechos: i ? "250.00" : "1900.00" })),
  areas: [resumen(2, "Confección", { plan: null, trabajos: 0, kg_carga: "0.00", kg_hechos: "0.00", maquinas_libres: 0 }), resumen(1, "Extrusión")],
  detalle: detalle(), ...extra,
});
const areas = (puede = true) => ({
  areas: [{ id: 2, nombre: "Confección", maquinas: [] }, { id: 1, nombre: "Extrusión", maquinas: [maquina(1), maquina(2)] }],
  jornada_operativa: HOY, puede_programar: puede,
});

const Ruta = () => { const l = useLocation(); return <i data-testid="ruta">{l.pathname + l.search}</i>; };
function abrir(url = "/produccion/cola") {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={client}><MemoryRouter initialEntries={[url]}><ColaProduccionPage /><Ruta /></MemoryRouter></QueryClientProvider>);
}
const ruta = () => screen.getByTestId("ruta").textContent;
const sigue = () => screen.findByRole("region", { name: "Qué sigue" });
const tarjetaDe = (nombre: string) => screen.findByRole("article", { name: nombre });

describe("Trabajos del día", () => {
  beforeEach(() => {
    Object.values(api).forEach(fn => fn.mockReset());
    api.areas.mockResolvedValue(areas());
    api.trabajosDia.mockResolvedValue(dia());
  });

  it("abre Extrusión en el día en curso y dice qué sigue", async () => {
    abrir();
    expect(await sigue()).toHaveTextContent("Hoy, martes 22 de diciembre");
    expect(api.trabajosDia).toHaveBeenCalledWith({ area: 1 });
    expect(await sigue()).toHaveTextContent("EXT-02 no tiene trabajo para hoy");
    expect(await sigue()).toHaveTextContent("Hecho hoy: 250 de 2.000 kg");
    expect(screen.getByRole("button", { name: /^Extrusión/ })).toHaveTextContent("13% hecho");
    expect(screen.getByRole("button", { name: /^Confección/ })).toHaveTextContent("Sin plan");
    expect(screen.getByRole("button", { name: "lunes 21 de diciembre" })).toHaveTextContent("1.900 kg hechos");
  });

  it("muestra cada máquina con sus trabajos en orden y lo que falta poner", async () => {
    abrir();
    const uno = await tarjetaDe("EXT-01");
    expect(uno).toHaveTextContent("Trabajando");
    expect(uno).toHaveTextContent("1. OT-1");
    expect(uno).toHaveTextContent("Hecho 250 de 1.000 kg · 300 kg vienen del día anterior");
    expect(uno).toHaveTextContent("2. OT-2");
    expect(await tarjetaDe("EXT-02")).toHaveTextContent("El plan tiene OT-7 para esta máquina.");
    expect(await tarjetaDe("OT-8")).toHaveTextContent("Calidad rechazó 200 kg: hay que volver a hacerlos.");
  });

  it("da trabajo a las máquinas libres con los kg que quedan, y se pueden corregir", async () => {
    const user = userEvent.setup();
    api.habilitar.mockResolvedValue({});
    abrir();
    await user.click(await screen.findByRole("button", { name: "Darle trabajo" }));
    const kg = screen.getByLabelText("Kg de OT-7");
    expect(kg).toHaveValue("1.200,5");
    await user.clear(kg);
    await user.type(kg, "1.300");
    await user.click(screen.getByRole("button", { name: "Poner para hoy" }));
    expect(screen.getByRole("alert")).toHaveTextContent("De OT-7 solo quedan 1.200,5 kg.");
    expect(api.habilitar).not.toHaveBeenCalled();
    await user.clear(kg);
    await user.type(kg, "1.000");
    await user.click(screen.getByRole("button", { name: "Poner para hoy" }));
    await waitFor(() => expect(api.habilitar).toHaveBeenCalledWith(50, { jornada: HOY, lineas: [{ orden_produccion: 7, kg: "1000.00" }] }));
    expect(await screen.findByRole("status")).toHaveTextContent("Listo para hoy: OT-7 en EXT-02 con 1.000 kg.");
  });

  it("pone un trabajo de la lista y muestra el motivo si el servidor lo rechaza", async () => {
    const user = userEvent.setup();
    api.habilitar.mockRejectedValue({ details: { detail: "Supera el saldo." } });
    abrir();
    await user.click(await screen.findByRole("button", { name: "Poner OT-8" }));
    await user.click(screen.getByRole("button", { name: "Poner en EXT-01 hoy" }));
    await waitFor(() => expect(api.habilitar).toHaveBeenCalledWith(50, { jornada: HOY, lineas: [{ orden_produccion: 8, kg: "900.00" }] }));
    expect(await within(await tarjetaDe("OT-8")).findByRole("alert")).toHaveTextContent("Supera el saldo.");
  });

  it("cambia el orden enviando todo lo pendiente de la máquina", async () => {
    const user = userEvent.setup();
    api.reordenarCola.mockResolvedValue({});
    abrir();
    await user.click(await screen.findByRole("button", { name: "Cambiar OT-2 de EXT-01" }));
    expect(screen.getByRole("button", { name: "Hacer después" })).toBeDisabled();
    await user.click(screen.getByRole("button", { name: "Hacer antes" }));
    await waitFor(() => expect(api.reordenarCola).toHaveBeenCalledWith(50, { jornada: HOY, equipo: 11, habilitaciones: [2, 101, 102] }));
  });

  it("si la cola cambió muestra el motivo y la vuelve a consultar", async () => {
    const user = userEvent.setup();
    api.reordenarCola.mockRejectedValue({ details: { detail: "La cola de la máquina cambió." } });
    abrir();
    await user.click(await screen.findByRole("button", { name: "Cambiar OT-1 de EXT-01" }));
    await user.click(screen.getByRole("button", { name: "Hacer después" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("La cola de la máquina cambió.");
    await waitFor(() => expect(api.trabajosDia).toHaveBeenCalledTimes(2));
  });

  it("quita un trabajo completo con su motivo", async () => {
    const user = userEvent.setup();
    api.retirarHabilitacion.mockResolvedValue({});
    abrir();
    await user.click(await screen.findByRole("button", { name: "Cambiar OT-1 de EXT-01" }));
    const quitar = screen.getByRole("button", { name: "Quitar 750 kg de EXT-01" });
    expect(quitar).toBeDisabled();
    await user.click(screen.getByRole("button", { name: "Falla de la máquina" }));
    await user.click(quitar);
    await waitFor(() => expect(api.retirarHabilitacion).toHaveBeenCalledWith(50, { habilitaciones: [101, 102], motivo: "Falla de la máquina" }, HOY));
    expect(await screen.findByRole("status")).toHaveTextContent("OT-1 salió de EXT-01.");
  });

  it("con todo repartido señala lo que está frenado y lleva a Ejecución", async () => {
    const user = userEvent.setup();
    api.trabajosDia.mockResolvedValue(dia({ detalle: detalle({
      area: { id: 1, nombre: "Flexografía" }, falta_poner: [],
      maquinas: [
        tarjeta(1, { estado: "espera_material", trabajos: [trabajo(1, { material: "sin_material", origen: "Extrusión" })] }),
        tarjeta(2, { estado: "detenida", parada: "Corte de luz", trabajos: [trabajo(2, { en_marcha: true, material: null })] }),
        tarjeta(3, { estado: "trabajando", ajeno: { numero: "OT-9", equipo: "EXT-01" } }),
      ],
    }) }));
    abrir();
    expect(await sigue()).toHaveTextContent("2 trabajos están frenados: OT-1 en EXT-01 y OT-2 en EXT-02.");
    expect(await tarjetaDe("EXT-01")).toHaveTextContent("Falta que llegue de Extrusión");
    expect(await tarjetaDe("EXT-02")).toHaveTextContent("Motivo: Corte de luz.");
    expect(await tarjetaDe("EXT-03")).toHaveTextContent("Está haciendo OT-9, que en el plan era de EXT-01.");
    await user.click(screen.getByRole("button", { name: "Ver OT-1 en Ejecución" }));
    expect(ruta()).toBe("/produccion/ejecucion?id=1");
  });

  it("un día pasado solo se consulta y permite volver a hoy", async () => {
    const user = userEvent.setup();
    api.trabajosDia.mockImplementation(({ jornada }) => Promise.resolve(jornada ? dia({
      jornada, detalle: detalle({ bloqueo: "No se habilitan jornadas pasadas.", falta_poner: [], maquinas: [tarjeta(1, { estado: null, trabajos: [trabajo(1, { kg_hechos: "900.00", kg_falta: "100.00" })] })] }),
      areas: [resumen(1, "Extrusión", { trabajos: 1, kg_carga: "1000.00", kg_hechos: "900.00", maquinas_libres: 0 })],
    }) : dia()));
    abrir(`/produccion/cola?jornada=${LUNES}`);
    expect(await sigue()).toHaveTextContent("Se hicieron 900 de 1.000 kg");
    expect(await sigue()).toHaveTextContent("Faltaron 100 kg, que pasaron solos al día siguiente.");
    expect(screen.queryByRole("button", { name: /^(Cambiar|Poner) OT/ })).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Volver a hoy" }));
    expect(await sigue()).toHaveTextContent("EXT-02 no tiene trabajo para hoy");
    expect(ruta()).toBe("/produccion/cola");
  });

  it("sin permiso para programar no ofrece poner, quitar ni ordenar", async () => {
    api.areas.mockResolvedValue(areas(false));
    abrir();
    expect(await sigue()).toHaveTextContent("EXT-02 no tiene trabajo para hoy");
    expect(screen.queryByRole("button", { name: /^(Cambiar|Poner) OT|Darle/ })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Abrir Pantalla de planta" })).toBeInTheDocument();
  });

  it("sin plan publicado lleva a Plan semanal", async () => {
    const user = userEvent.setup();
    api.trabajosDia.mockResolvedValue(dia({ detalle: null }));
    abrir("/produccion/cola?area=2");
    expect(await sigue()).toHaveTextContent("Falta publicar el plan de Confección");
    await user.click(screen.getByRole("button", { name: "Ir a Plan semanal" }));
    expect(ruta()).toBe("/produccion/programacion");
  });

  it("respeta el día y el área de la dirección e ignora una fecha inválida", async () => {
    const manana = addDays(HOY, 1);
    api.trabajosDia.mockResolvedValue(dia({ jornada: manana }));
    const { unmount } = abrir(`/produccion/cola?area=2&jornada=${manana}`);
    await waitFor(() => expect(api.trabajosDia).toHaveBeenCalledWith({ jornada: manana, area: 2 }));
    unmount();
    abrir("/produccion/cola?jornada=2026-02-31");
    await waitFor(() => expect(api.trabajosDia).toHaveBeenLastCalledWith({ area: 1 }));
  });

  it("«Todas» resume las áreas y abre la que se elija", async () => {
    const user = userEvent.setup();
    abrir("/produccion/cola?area=todas");
    expect(await tarjetaDe("Extrusión")).toHaveTextContent("Hecho 250 de 2.000 kg");
    expect(api.trabajosDia).toHaveBeenCalledWith({});
    expect(await tarjetaDe("Extrusión")).toHaveTextContent("1 máquina sin trabajo");
    expect(await tarjetaDe("Confección")).toHaveTextContent("Falta publicar su plan de la semana.");
    await user.click(screen.getByRole("button", { name: "Abrir Extrusión" }));
    expect(ruta()).toBe("/produccion/cola?area=1");
  });

  it("avisa qué hay que volver a poner cuando cambió el plan", async () => {
    api.trabajosDia.mockResolvedValue(dia({ detalle: detalle({ sin_reponer: ["OT-7", "OT-8"] }) }));
    abrir();
    expect(await screen.findByText("El plan cambió: vuelve a poner OT-7 y OT-8.")).toBeInTheDocument();
  });

  it("escribe y lee los kg con el mismo formato", () => {
    expect([kgTexto("900.00"), kgTexto("1234.50"), kgTexto("12.25"), kgTexto(100000)]).toEqual(["900", "1.234,5", "12,25", "100.000"]);
    expect(["1.234,5", "25,5", "25.5", "12.500", "0", "abc", ""].map(leerKg)).toEqual([1234.5, 25.5, 25.5, 12500, 0, null, null]);
  });
});
