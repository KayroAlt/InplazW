import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type { ColaTrabajo, CronogramaListado, TrabajoCola } from "./programacion.types";

const api = vi.hoisted(() => ({
  areas: vi.fn(), listar: vi.fn(), cola: vi.fn(), habilitar: vi.fn(), retirarHabilitacion: vi.fn(), reordenarCola: vi.fn(),
}));
vi.mock("./programacion.api", () => ({ programacionApi: api }));

import ColaProduccionPage from "./ColaProduccionPage";
import { addDays, lunesDe } from "./programacion.model";

const HOY = "2026-12-22";
const LUNES = lunesDe(HOY);
const ext1 = { id: 11, codigo: "EXT-01", nombre: "EXT-01", estado: "operativo" };
const ext2 = { id: 12, codigo: "EXT-02", nombre: "EXT-02", estado: "operativo" };

const cronograma = (extra: Partial<CronogramaListado> = {}): CronogramaListado => ({
  id: 50, numero: 100, area: { id: 1, nombre: "Extrusión" }, fecha_inicio: LUNES, fecha_fin: addDays(LUNES, 6), semana_iso: 52,
  corte_inicio: null, corte_fin: null, version: 0, estado: "publicado", estado_visual: "vigente", estado_visual_label: "Vigente",
  observaciones: "", motivo_ultimo_cambio: "", origen: null, creado_por: null, publicado_por: null, publicado_en: null,
  cerrado_por: null, cerrado_en: null, puede_cerrar: false, puede_reprogramar: true, puede_editar: false, ids: 2, kg_plan: "160", ...extra,
});
const trabajo = (id: number, numero: string, posicion: number | null, extra: Partial<TrabajoCola> = {}): TrabajoCola => ({
  id, referencia: `COLA-0000${id}`, jornada: HOY, version: 0, equipo: ext1, equipo_real: null, orden_produccion: { id, numero, estado: "aprobada_jefe" },
  pedido: null, producto: null, kg_habilitados: "30.00", kg_hechos: "0.00", kg_saldo: "30.00", estado: "habilitado",
  estado_label: "Habilitado", arrastre: false, posicion, puede_retirar: true, creado_por: "jefe", creado_en: HOY,
  liberado_en: null, motivo_liberacion: "", ...extra,
});
const cola = (trabajos: TrabajoCola[], extra: Partial<ColaTrabajo> = {}): ColaTrabajo => ({
  cronograma: cronograma(), version_consultada: 0, historico: false, jornada: HOY, jornada_etiqueta: "",
  jornadas: [{ fecha: HOY, etiqueta: "", hoy: true, pasada: false }, { fecha: addDays(HOY, 1), etiqueta: "", hoy: false, pasada: false }],
  maquinas: [{ equipo: ext1, dias: { [HOY]: "60" }, total: "60" }, { equipo: ext2, dias: {}, total: "0" }],
  equipo_filtrado: null, puede_habilitar: true, motivo_bloqueo: null,
  candidatos: [{ linea_id: 1, equipo: ext2, orden_produccion: { id: 7, numero: "OT-7", estado: "aprobada_jefe" }, pedido: null, producto: null,
    kg_plan: "100.00", kg_procesados: "40.00", kg_no_conformes: "0.00", kg_en_cola: "0.00", kg_habilitable: "60.00" }],
  trabajos, historial: trabajos,
  resumen: { kg_habilitados: "60", kg_hechos: "0", kg_saldo: "60", kg_arrastre: "0", kg_habilitable: "60", kg_cola_dia: "100", kg_hechos_dia: "68", cumplimiento_dia: 68 }, ...extra,
});

function abrir(url = "/produccion/cola") {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={client}><MemoryRouter initialEntries={[url]}><ColaProduccionPage /></MemoryRouter></QueryClientProvider>);
}
const areas = (puede = true) => ({
  areas: [{ id: 2, nombre: "Confección", maquinas: [] }, { id: 1, nombre: "Extrusión", maquinas: [ext1, ext2] }],
  jornada_operativa: HOY, puede_programar: puede,
});

describe("ColaProduccionPage", () => {
  beforeEach(() => {
    Object.values(api).forEach(fn => fn.mockReset());
    api.areas.mockResolvedValue(areas());
    api.listar.mockResolvedValue([cronograma()]);
    api.cola.mockResolvedValue(cola([trabajo(1, "OT-1", 1), trabajo(2, "OT-2", 2), trabajo(3, "OT-3", null, { estado: "completado", estado_label: "Completado" })]));
  });

  it("abre Extrusión en la jornada actual y muestra todas las máquinas con sus trabajos abiertos", async () => {
    abrir();
    const tabla = await screen.findByRole("table", { name: "Cola habilitada por máquina" });
    expect(api.cola).toHaveBeenCalledWith(50, { jornada: HOY, historial: 1 });
    expect(within(tabla).getByText("EXT-02")).toBeInTheDocument();
    expect(within(tabla).getByText("Sin trabajos habilitados.")).toBeInTheDocument();
    expect(within(tabla).queryByText("OT-3")).not.toBeInTheDocument();
    expect(within(screen.getByRole("table", { name: "Historial de la semana" })).getByText("OT-3")).toBeInTheDocument();
  });

  it("envía el orden completo de la máquina al mover un trabajo", async () => {
    const user = userEvent.setup();
    api.reordenarCola.mockResolvedValue(cola([]));
    abrir();
    expect(await screen.findByRole("button", { name: /^Subir OT-1/ })).toBeDisabled();
    expect(screen.getByRole("button", { name: /^Bajar OT-2/ })).toBeDisabled();
    await user.click(screen.getByRole("button", { name: /^Subir OT-2/ }));
    await waitFor(() => expect(api.reordenarCola).toHaveBeenCalledWith(50, { jornada: HOY, equipo: 11, habilitaciones: [2, 1] }));
  });

  it("si la cola cambió muestra el motivo y la vuelve a consultar", async () => {
    const user = userEvent.setup();
    api.reordenarCola.mockRejectedValue({ details: { detail: "La cola de la máquina cambió." } });
    abrir();
    await user.click(await screen.findByRole("button", { name: /^Bajar OT-1/ }));
    expect(await screen.findByRole("alert")).toHaveTextContent("La cola de la máquina cambió.");
    await waitFor(() => expect(api.cola).toHaveBeenCalledTimes(2));
  });

  it("habilita kg en la jornada", async () => {
    const user = userEvent.setup();
    api.habilitar.mockResolvedValue({ ...cola([]), mensaje: "Jornada habilitada: 1 trabajo(s) en COLA-00009." });
    abrir();
    await user.type(await screen.findByLabelText("Kg a habilitar de OT-7"), "25,5");
    await user.click(screen.getByRole("button", { name: "Habilitar jornada" }));
    await waitFor(() => expect(api.habilitar).toHaveBeenCalledWith(50, { jornada: HOY, lineas: [{ orden_produccion: 7, kg: "25.50" }] }));
    expect(await screen.findByRole("status")).toHaveTextContent("COLA-00009");
  });

  it("en modo consulta no ofrece ordenar, habilitar ni retirar", async () => {
    api.areas.mockResolvedValue(areas(false));
    abrir();
    expect(await screen.findByText(/Modo consulta/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Subir|Bajar|Retirar|Habilitar jornada/ })).not.toBeInTheDocument();
  });

  it("sin cronograma publicado remite a Programación y no consulta la cola", async () => {
    api.listar.mockResolvedValue([cronograma({ estado: "borrador", estado_visual: "borrador" })]);
    abrir();
    expect(await screen.findByText(/está en borrador/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Ir a Programación" })).toHaveAttribute("href", "/produccion/programacion");
    expect(api.cola).not.toHaveBeenCalled();
  });

  it("respeta la jornada de la URL e ignora una fecha inválida", async () => {
    const manana = addDays(HOY, 1);
    api.cola.mockResolvedValue(cola([], { jornada: manana }));
    const { unmount } = abrir(`/produccion/cola?area=1&jornada=${manana}`);
    await waitFor(() => expect(api.cola).toHaveBeenCalledWith(50, { jornada: manana, historial: 1 }));
    unmount();
    abrir("/produccion/cola?jornada=2026-02-31");
    await waitFor(() => expect(api.cola).toHaveBeenLastCalledWith(50, { jornada: HOY, historial: 1 }));
  });

  it("avisa de trabajos sustituidos que no se han vuelto a habilitar", async () => {
    api.cola.mockResolvedValue(cola([trabajo(1, "OT-1", null, { estado: "sustituido", estado_label: "Versión sustituida" })]));
    abrir();
    expect(await screen.findByText(/1 trabajo\(s\) de una versión sustituida/)).toBeInTheDocument();
  });
});
