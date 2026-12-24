import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type { IdEjecucionDetalle, OperacionDetalle } from "./ejecucion.types";

const api = vi.hoisted(() => ({
  listar: vi.fn(), detalle: vi.fn(), crearRuta: vi.fn(), aprobarRuta: vi.fn(), cambiarMaquina: vi.fn(), iniciar: vi.fn(),
  registrarProduccion: vi.fn(), registrarMerma: vi.fn(), finalizar: vi.fn(), calidadFinal: vi.fn(), reabrir: vi.fn(),
}));
vi.mock("./ejecucion.api", () => ({ ejecucionApi: api }));

import EjecucionPage from "./EjecucionPage";
import { leerCantidad } from "./ejecucion.model";

const maquina = (id: number, codigo: string) => ({ id, codigo, nombre: codigo, estado: "operativo" });
const operacion = (extra: Partial<OperacionDetalle> = {}): OperacionDetalle => ({
  paso: "iniciar", motivo_cierre: "", mezcla: null,
  wip: { destino: "Confección", a_almacenes: false, aceptado: "0.00", por_aclarar: "0.00", falta_entregar: true, recibido: null, por_recibir: "0.00", por_procesar: null, entregado: "0.00", en_transito: "0.00", por_entregar: "0.00", puede_entregar: false, requiere_visto_bueno: true, de_paso: [] },
  id: 1, numero: 1, clave: "extrusion", etapa: "Extrusión", estado: "pendiente", equipo: maquina(11, "EXT-01"), maquina_programada: null,
  iniciada_en: null, finalizada_en: null, detenida: false, unidad_sugerida: "kg", requiere_peso: false, registros: 0, kg_producidos: "0.00",
  unidades_producidas: null, kg_merma: "0.00", calidad_final: null, reaperturas: [], resultados: [], mermas: [], alternativas: [], ...extra,
});
const id = (extra: Partial<IdEjecucionDetalle> = {}): IdEjecucionDetalle => ({
  orden_produccion: { id: 5, numero: "OT-00005", estado: "planificada" },
  pedido: { id: 2, numero: "PED-2", cliente: "Cliente Andino", fecha_entrega: null },
  producto: { detalle_id: 3, nombre: "Bolsa", medida: "40×60", material: "pebd", unidad: "bolsa" },
  avance_id: 0, importe_bs: null, kg_objetivo: "200.00", sin_kg_objetivo: false, objetivo: "10000.00", ruta_origen: "comercial",
  ruta: ["Extrusión", "Confección"], fases: [], lote: null, revision_comercial: "aceptada", revision_comercial_label: "Aceptada por Comercial",
  paso: "crear_ruta", paso_label: "Crear ruta", operacion_actual: null, operaciones: [], bloqueo: null,
  puede_gestionar: true, puede_ejecutar: true, ...extra,
});
const enProceso = (extra: Partial<OperacionDetalle> = {}, permisos = {}) => id({
  paso: "producir", paso_label: "En producción", operacion_actual: 1, operaciones: [operacion({ estado: "en_proceso", paso: "producir", ...extra })],
  fases: [{ etapa: "Extrusión", objetivo_kg: "200", hecho_kg: "50", pendiente_kg: "150", avance: 25, estado: "en_proceso" }], ...permisos,
});

function abrir(datos: IdEjecucionDetalle, url = "/produccion/ejecucion?id=5") {
  api.listar.mockResolvedValue({ puede_gestionar: datos.puede_gestionar, puede_ejecutar: datos.puede_ejecutar, ids: [datos] });
  api.detalle.mockResolvedValue(datos);
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={client}><MemoryRouter initialEntries={[url]}><EjecucionPage /></MemoryRouter></QueryClientProvider>);
}

describe("EjecucionPage", () => {
  beforeEach(() => {
    Object.values(api).forEach(fn => fn.mockReset());
    for (const fn of [api.crearRuta, api.aprobarRuta, api.cambiarMaquina, api.iniciar, api.registrarProduccion, api.registrarMerma, api.finalizar, api.calidadFinal, api.reabrir]) {
      fn.mockResolvedValue({ exito: true, mensaje: "Hecho." });
    }
  });

  it("elige un ID de la lista y crea su ruta", async () => {
    const user = userEvent.setup();
    abrir(id(), "/produccion/ejecucion");
    expect(await screen.findByText(/Elige un ID/)).toBeInTheDocument();
    expect(api.detalle).not.toHaveBeenCalled();
    await user.click(screen.getByRole("button", { name: "OT-00005" }));
    await user.click(await screen.findByRole("button", { name: "Crear ruta" }));
    expect(api.crearRuta).toHaveBeenCalledWith(5);
    expect(await screen.findByRole("status")).toHaveTextContent("Hecho.");
    await waitFor(() => expect(api.detalle).toHaveBeenCalledTimes(2));
  });

  it("muestra el motivo cuando el backend rechaza la acción", async () => {
    const user = userEvent.setup();
    api.crearRuta.mockRejectedValue({ details: { exito: false, mensaje: "La orden de producción ya tiene una ruta activa.", orden_ruta: 1 } });
    abrir(id());
    await user.click(await screen.findByRole("button", { name: "Crear ruta" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("ya tiene una ruta activa");
  });

  it("cambia la máquina antes de aprobar y avisa si el cronograma usa otra", async () => {
    const user = userEvent.setup();
    abrir(id({
      paso: "aprobar", paso_label: "Aprobar ruta",
      operaciones: [operacion({
        maquina_programada: maquina(12, "EXT-02"),
        alternativas: [{ ...maquina(11, "EXT-01"), recomendada: true }, { ...maquina(12, "EXT-02"), recomendada: false }],
      })],
    }));
    expect(await screen.findByText(/El cronograma publicado lo tiene en EXT-02/)).toBeInTheDocument();
    expect(screen.getByText(/Puedes elegir EXT-02/)).toBeInTheDocument();
    await user.selectOptions(screen.getByLabelText("Máquina de Extrusión"), "12");
    expect(api.cambiarMaquina).toHaveBeenCalledWith(1, 12);
    await waitFor(() => expect(screen.getByRole("button", { name: "Aprobar ruta" })).toBeEnabled());
    await user.click(screen.getByRole("button", { name: "Aprobar ruta" }));
    expect(api.aprobarRuta).toHaveBeenCalledWith(5);
  });

  it("no inicia Extrusión sin mezcla recibida y lleva a recibirla", async () => {
    abrir(id({
      paso: "iniciar", operacion_actual: 1,
      operaciones: [operacion({ mezcla: { disponible: null, en_transito: "100.00", impide_iniciar: "Hay 100 kg de mezcla en camino." } })],
    }));
    expect(await screen.findByText(/Hay 100 kg de mezcla en camino/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Ir a Distribución" })).toHaveAttribute("href", "/produccion/materiales?vista=distribucion");
    expect(screen.getByRole("button", { name: "Iniciar Extrusión" })).toBeDisabled();
  });

  it("explica que la máquina programada no es viable", async () => {
    abrir(id({
      paso: "aprobar", paso_label: "Aprobar ruta",
      operaciones: [operacion({ maquina_programada: maquina(13, "EXT-03"), alternativas: [{ ...maquina(11, "EXT-01"), recomendada: true }] })],
    }));
    expect(await screen.findByText(/EXT-03 no figura como viable/)).toBeInTheDocument();
  });

  it("registra bobinas y envía el total", async () => {
    const user = userEvent.setup();
    abrir(enProceso());
    await user.click(await screen.findByRole("button", { name: "Registrar producción" }));
    const form = screen.getByRole("form", { name: "Registrar producción" });
    await user.type(within(form).getByLabelText("Bobina 1 (kg)"), "25,5");
    await user.click(within(form).getByRole("button", { name: "Bobina" }));
    await user.type(within(form).getByLabelText("Bobina 2 (kg)"), "30");
    expect(within(form).getByText("Total: 55,50 kg")).toBeInTheDocument();
    await user.click(within(form).getByRole("button", { name: "Guardar producción" }));
    expect(api.registrarProduccion).toHaveBeenCalledWith(1, {
      cantidad: "55.50", unidad_medida: "kg", bobinas: [{ peso: "25.50" }, { peso: "30.00" }], codigo_lote: "", observaciones: "",
    });
    await waitFor(() => expect(screen.queryByRole("form")).not.toBeInTheDocument());
  });

  it("pide el peso de las unidades cuando el ID se vende por kilo", async () => {
    const user = userEvent.setup();
    abrir(enProceso({ clave: "confeccion", etapa: "Confección", unidad_sugerida: "unidad", requiere_peso: true }));
    await user.click(await screen.findByRole("button", { name: "Registrar producción" }));
    await user.type(screen.getByLabelText("Cantidad"), "4000");
    await user.click(screen.getByRole("button", { name: "Guardar producción" }));
    expect(screen.getByRole("alert")).toHaveTextContent("peso en kg");
    expect(api.registrarProduccion).not.toHaveBeenCalled();
    await user.type(screen.getByLabelText("Peso (kg)"), "80");
    await user.click(screen.getByRole("button", { name: "Guardar producción" }));
    expect(api.registrarProduccion).toHaveBeenCalledWith(1, expect.objectContaining({ cantidad: "4000.00", unidad_medida: "unidad", peso_kg: "80.00" }));
  });

  it("confirma antes de finalizar y avisa de lo que falta", async () => {
    const user = userEvent.setup();
    abrir(enProceso({ registros: 1 }));
    await user.click(await screen.findByRole("button", { name: "Finalizar etapa" }));
    expect(api.finalizar).not.toHaveBeenCalled();
    expect(screen.getByText(/Faltan 150,0 kg/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Confirmar y finalizar" }));
    expect(api.finalizar).not.toHaveBeenCalled();
    expect(screen.getByRole("alert")).toHaveTextContent("menos del objetivo");
    await user.type(screen.getByLabelText("Motivo"), "Se acabó la mezcla");
    await user.click(screen.getByRole("button", { name: "Confirmar y finalizar" }));
    expect(api.finalizar).toHaveBeenCalledWith(1, "Se acabó la mezcla");
  });

  it("la calidad final exige motivo si no se aprueba", async () => {
    const user = userEvent.setup();
    abrir(id({ paso: "calidad", operacion_actual: 1, operaciones: [operacion({ estado: "completada", paso: "calidad", registros: 1 })] }));
    await user.selectOptions(await screen.findByLabelText("Calidad final"), "rechazado");
    await user.click(screen.getByRole("button", { name: "Registrar calidad" }));
    expect(api.calidadFinal).not.toHaveBeenCalled();
    await user.type(screen.getByLabelText("Observaciones"), "Micraje");
    await user.click(screen.getByRole("button", { name: "Registrar calidad" }));
    expect(api.calidadFinal).toHaveBeenCalledWith(1, { resultado: "rechazado", observaciones: "Micraje" });
  });

  it("el jefe reabre una etapa rechazada con motivo", async () => {
    const user = userEvent.setup();
    const calidad_final = { resultado: "rechazado", observaciones: "Micraje", usuario: "Jefe", fecha: "2026-12-22T15:00:00Z" } as const;
    const rechazada = { paso: "calidad", operacion_actual: 1, operaciones: [operacion({ estado: "completada", paso: "calidad", registros: 1, calidad_final })] } as const;
    const { unmount } = abrir(id({ ...rechazada, operaciones: [...rechazada.operaciones] }));
    await user.click(await screen.findByRole("button", { name: "Reabrir etapa" }));
    expect(screen.getByRole("alert")).toHaveTextContent("qué se debe corregir");
    expect(api.reabrir).not.toHaveBeenCalled();
    await user.type(screen.getByLabelText("Motivo"), "Repetir con 40 micras");
    await user.click(screen.getByRole("button", { name: "Reabrir etapa" }));
    expect(api.reabrir).toHaveBeenCalledWith(1, "Repetir con 40 micras");
    unmount();
    abrir(id({ ...rechazada, operaciones: [...rechazada.operaciones], puede_gestionar: false }));
    expect(await screen.findByText(/Pendiente de la calidad final/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Reabrir etapa" })).not.toBeInTheDocument();
  });

  it("muestra al operador por qué se reabrió la etapa", async () => {
    abrir(enProceso({ reaperturas: [{ id: 1, motivo: "Repetir con 40 micras", rechazo: "Micraje", usuario: "Jefe", fecha: "2026-12-22T15:00:00Z" }] }));
    expect(await screen.findByText(/Repetir con 40 micras\. Rechazo de Calidad: Micraje/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Reabrir etapa" })).not.toBeInTheDocument();
  });

  it("el operador registra pero no crea rutas; la consulta no escribe", async () => {
    const operador = { puede_gestionar: false, puede_ejecutar: true };
    const { unmount } = abrir(id(operador));
    expect(await screen.findByText("La crea el Jefe de Producción.")).toBeInTheDocument();
    unmount();
    const segunda = abrir(enProceso({}, operador));
    expect(await screen.findByRole("button", { name: "Registrar producción" })).toBeInTheDocument();
    segunda.unmount();
    abrir(enProceso({}, { puede_gestionar: false, puede_ejecutar: false }));
    expect(await screen.findByText(/La registra un Operador/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Registrar|Finalizar/ })).not.toBeInTheDocument();
  });

  it("bloquea el inicio cuando falta la aceptación comercial", async () => {
    abrir(id({ paso: "iniciar", operacion_actual: 1, operaciones: [operacion()], bloqueo: "Orden de trabajo: pendiente de revisión comercial." }));
    expect(await screen.findByText(/pendiente de revisión comercial/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Iniciar Extrusión" })).toBeDisabled();
  });
});

describe("leerCantidad", () => {
  it.each([["25,5", 25.5], ["1.500", 1500], ["1.500,25", 1500.25], ["10.5", 10.5], ["1500", 1500], ["0", null], ["-3", null], ["abc", null], ["", null]])(
    "%s → %s", (texto, esperado) => expect(leerCantidad(texto)).toBe(esperado),
  );
});
