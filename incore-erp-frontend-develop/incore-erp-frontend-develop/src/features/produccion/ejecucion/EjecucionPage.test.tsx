import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type { Entrega } from "../wip/wip.types";
import type { IdEjecucionDetalle, OperacionDetalle } from "./ejecucion.types";

const api = vi.hoisted(() => ({
  listar: vi.fn(), detalle: vi.fn(), crearRuta: vi.fn(), aprobarRuta: vi.fn(), cambiarMaquina: vi.fn(), iniciar: vi.fn(),
  finalizar: vi.fn(), calidadFinal: vi.fn(), reabrir: vi.fn(),
}));
vi.mock("./ejecucion.api", () => ({ ejecucionApi: api }));
const http = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn() }));
vi.mock("@/api/api.config", () => ({ default: http, api: http }));

import EjecucionPage from "./EjecucionPage";
import { leerCantidad, nombreProducto } from "./ejecucion.model";

const maquina = (id: number, codigo: string) => ({ id, codigo, nombre: codigo, estado: "operativo" });
const operacion = (extra: Partial<OperacionDetalle> = {}): OperacionDetalle => ({
  paso: "iniciar", motivo_cierre: "", mezcla: null,
  wip: { destino: "Confección", a_almacenes: false, aceptado: "0.00", por_aclarar: "0.00", falta_entregar: true, recibido: null, por_recibir: "0.00", por_procesar: null, entregado: "0.00", en_transito: "0.00", por_entregar: "0.00", puede_entregar: false, requiere_visto_bueno: true, de_paso: [] },
  id: 1, numero: 1, clave: "extrusion", etapa: "Extrusión", estado: "pendiente", equipo: maquina(11, "EXT-01"), maquina_programada: null, ocupada_por: null,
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

function abrir(datos: IdEjecucionDetalle, url = "/produccion/ejecucion?id=5", otros: IdEjecucionDetalle[] = []) {
  api.listar.mockResolvedValue({ puede_gestionar: datos.puede_gestionar, puede_ejecutar: datos.puede_ejecutar, ids: [datos, ...otros] });
  api.detalle.mockResolvedValue(datos);
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={client}><MemoryRouter initialEntries={[url]}><EjecucionPage /></MemoryRouter></QueryClientProvider>);
}

describe("EjecucionPage", () => {
  beforeEach(() => {
    Object.values(api).forEach(fn => fn.mockReset());
    http.get.mockReset().mockResolvedValue({ listos: [], en_transito: [] });
    http.post.mockReset().mockResolvedValue({ exito: true, mensaje: "Recibido." });
    for (const fn of [api.crearRuta, api.aprobarRuta, api.cambiarMaquina, api.iniciar, api.finalizar, api.calidadFinal, api.reabrir]) {
      fn.mockResolvedValue({ exito: true, mensaje: "Hecho." });
    }
  });

  it("elige un ID de la lista y crea su ruta", async () => {
    const user = userEvent.setup();
    abrir(id(), "/produccion/ejecucion");
    await user.click(await screen.findByRole("button", { name: /OT-00005.*Cliente Andino/ }));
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
        alternativas: [{ ...maquina(11, "EXT-01"), recomendada: true, ocupada_por: null }, { ...maquina(12, "EXT-02"), recomendada: false, ocupada_por: null }],
      })],
    }));
    expect(await screen.findByText(/En el Plan semanal está en EXT-02/)).toBeInTheDocument();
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
    expect(screen.getByRole("link", { name: "Ir a recibir la mezcla" })).toHaveAttribute("href", "/produccion/materiales?vista=distribucion");
    expect(screen.queryByRole("button", { name: /^Iniciar/ })).not.toBeInTheDocument();
  });

  it("ofrece otra máquina cuando la suya está ocupada", async () => {
    const user = userEvent.setup();
    abrir(id({
      paso: "iniciar", operacion_actual: 1,
      operaciones: [operacion({
        ocupada_por: "OT-00006",
        alternativas: [{ ...maquina(11, "EXT-01"), recomendada: true, ocupada_por: "OT-00006" }, { ...maquina(12, "EXT-02"), recomendada: false, ocupada_por: null }],
      })],
    }));
    expect(await screen.findByText(/EXT-01 está haciendo OT-00006/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /^Iniciar/ })).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Usar otra máquina" }));
    expect(screen.getByRole("option", { name: "EXT-01 (recomendada, ocupada con OT-00006)" })).toBeInTheDocument();
    await user.selectOptions(screen.getByRole("combobox"), "12");
    expect(api.cambiarMaquina).toHaveBeenCalledWith(1, 12);
  });

  it("explica que la máquina programada no es viable", async () => {
    abrir(id({
      paso: "aprobar", paso_label: "Aprobar ruta",
      operaciones: [operacion({ maquina_programada: maquina(13, "EXT-03"), alternativas: [{ ...maquina(11, "EXT-01"), recomendada: true, ocupada_por: null }] })],
    }));
    expect(await screen.findByText(/EXT-03 no figura como viable/)).toBeInTheDocument();
  });

  it("la producción se anota en su hoja, no aquí", async () => {
    abrir(enProceso({ id: 9, clave: "flexografia", etapa: "Flexografía", registros: 1 }, { operacion_actual: 9 }));
    expect(await screen.findByRole("link", { name: "Anotar producción" })).toHaveAttribute("href", "/produccion/registro?area=flexografia&etapa=9");
    expect(screen.getByRole("button", { name: "Terminar antes" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Anotar/ })).not.toBeInTheDocument();
  });

  it("con la máquina parada solo lleva a arrancarla", async () => {
    abrir(enProceso({ detenida: true, registros: 1 }));
    expect(await screen.findByRole("link", { name: "Ir a arrancarla" })).toHaveAttribute("href", "/produccion/registro?area=extrusion&etapa=1");
    expect(screen.queryByRole("link", { name: /Anotar/ })).not.toBeInTheDocument();
  });

  it("confirma antes de finalizar y avisa de lo que falta", async () => {
    const user = userEvent.setup();
    abrir(enProceso({ registros: 1 }));
    await user.click(await screen.findByRole("button", { name: "Terminar antes" }));
    expect(api.finalizar).not.toHaveBeenCalled();
    expect(screen.getByRole("heading", { name: /Faltan 150,00 kg.*¿Por qué terminas antes\?/ })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Terminar Extrusión" })).toBeDisabled();
    await user.click(screen.getByRole("button", { name: "Otro motivo" }));
    await user.type(screen.getByLabelText("Escribe el motivo"), "Se acabó la mezcla");
    await user.click(screen.getByRole("button", { name: "Terminar Extrusión" }));
    expect(api.finalizar).toHaveBeenCalledWith(1, "Se acabó la mezcla");
  });

  it("la calidad final exige motivo si no se aprueba", async () => {
    const user = userEvent.setup();
    abrir(id({ paso: "calidad", operacion_actual: 1, operaciones: [operacion({ estado: "completada", paso: "calidad", registros: 1 })] }));
    await user.click(await screen.findByRole("button", { name: "Rechazada" }));
    await user.click(screen.getByRole("button", { name: "Guardar revisión" }));
    expect(api.calidadFinal).not.toHaveBeenCalled();
    await user.type(screen.getByLabelText("¿Qué encontraste?"), "Micraje");
    await user.click(screen.getByRole("button", { name: "Guardar revisión" }));
    expect(api.calidadFinal).toHaveBeenCalledWith(1, { resultado: "rechazado", observaciones: "Micraje" });
  });

  it("el jefe reabre una etapa rechazada con motivo", async () => {
    const user = userEvent.setup();
    const calidad_final = { resultado: "rechazado", observaciones: "Micraje", usuario: "Jefe", fecha: "2026-12-22T15:00:00Z" } as const;
    const rechazada = { paso: "calidad", operacion_actual: 1, operaciones: [operacion({ estado: "completada", paso: "calidad", registros: 1, calidad_final })] } as const;
    const { unmount } = abrir(id({ ...rechazada, operaciones: [...rechazada.operaciones] }));
    await user.click(await screen.findByRole("button", { name: "Volver a producir Extrusión" }));
    expect(screen.getByRole("alert")).toHaveTextContent("qué se debe corregir");
    expect(api.reabrir).not.toHaveBeenCalled();
    await user.type(screen.getByLabelText("¿Qué se debe corregir?"), "Repetir con 40 micras");
    await user.click(screen.getByRole("button", { name: "Volver a producir Extrusión" }));
    expect(api.reabrir).toHaveBeenCalledWith(1, "Repetir con 40 micras");
    unmount();
    abrir(id({ ...rechazada, operaciones: [...rechazada.operaciones], puede_gestionar: false }));
    expect(await screen.findByText(/Pendiente de la calidad final/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Volver a producir Extrusión" })).not.toBeInTheDocument();
  });

  it("un rechazo de Almacenes se ve y el jefe puede volver a producir", async () => {
    const user = userEvent.setup();
    const base = operacion();
    const devuelta = operacion({
      estado: "completada", paso: null, registros: 1,
      wip: { ...base.wip, destino: "Almacenes", a_almacenes: true, por_entregar: "60.00", puede_entregar: true, falta_entregar: true },
      rechazo_almacenes: { numero: "NEPA-00010", kg: "60.00", motivo: "Mojado", usuario: "Luz", fecha: "2026-12-22T15:00:00Z" },
    });
    const { unmount } = abrir(id({ paso: "entregar", operacion_actual: 1, operaciones: [devuelta] }));
    expect(await screen.findByText(/Almacenes rechazó NEPA-00010, 60,00 kg/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Volver a producir Extrusión" }));
    await user.type(screen.getByLabelText("¿Qué se debe corregir?"), "Secar y empacar");
    await user.click(screen.getByRole("button", { name: "Volver a producir Extrusión" }));
    expect(api.reabrir).toHaveBeenCalledWith(1, "Secar y empacar");
    unmount();
    abrir(id({ paso: "entregar", operacion_actual: 1, operaciones: [devuelta], puede_gestionar: false }));
    expect(await screen.findByText(/Mojado/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Volver a producir Extrusión" })).not.toBeInTheDocument();
  });

  it("muestra al operador por qué se reabrió la etapa", async () => {
    abrir(enProceso({ reaperturas: [{ id: 1, motivo: "Repetir con 40 micras", rechazo: "Micraje", usuario: "Jefe", fecha: "2026-12-22T15:00:00Z" }] }));
    expect(await screen.findByText(/Repetir con 40 micras\. Motivo del rechazo: Micraje/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Volver a producir Extrusión" })).not.toBeInTheDocument();
  });

  it("el operador registra pero no crea rutas; la consulta no escribe", async () => {
    const operador = { puede_gestionar: false, puede_ejecutar: true };
    const { unmount } = abrir(id(operador));
    expect(await screen.findByText("La crea el Jefe de Producción.")).toBeInTheDocument();
    unmount();
    const segunda = abrir(enProceso({}, operador));
    expect(await screen.findByRole("link", { name: "Anotar producción" })).toBeInTheDocument();
    segunda.unmount();
    abrir(enProceso({}, { puede_gestionar: false, puede_ejecutar: false }));
    expect(await screen.findByText(/La registra un Operador/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Terminar|Entregar/ })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /Anotar/ })).not.toBeInTheDocument();
  });

  it("con el objetivo cumplido, el botón principal es terminar y no pide motivo", async () => {
    const user = userEvent.setup();
    abrir({ ...enProceso({ registros: 2 }), fases: [{ etapa: "Extrusión", objetivo_kg: "200", hecho_kg: "200", pendiente_kg: "0", avance: 100, estado: "en_proceso" }] });
    expect(await screen.findByRole("link", { name: "Anotar más" })).toHaveAttribute("href", "/produccion/registro?area=extrusion&etapa=1");
    await user.click(screen.getByRole("button", { name: "Terminar Extrusión" }));
    expect(api.finalizar).not.toHaveBeenCalled();
    await user.click(screen.getByRole("button", { name: "Terminar Extrusión" }));
    expect(api.finalizar).toHaveBeenCalledWith(1, "");
  });

  it("filtra por a quién le toca y dice qué falta en cada ID", async () => {
    const user = userEvent.setup();
    const revisar = id({ orden_produccion: { id: 6, numero: "OT-00006", estado: "en_proceso" }, paso: "calidad", operacion_actual: 1, operaciones: [operacion({ paso: "calidad", estado: "completada" })] });
    const terminado = id({ orden_produccion: { id: 7, numero: "OT-00007", estado: "completada" }, paso: "completada" });
    abrir(enProceso(), "/produccion/ejecucion", [revisar, terminado]);
    await user.click(await screen.findByRole("button", { name: "Jefe (1)" }));
    expect(screen.getByRole("button", { name: /OT-00006.*Falta revisar la calidad de Extrusión.*Jefe de Producción/ })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /OT-00005/ })).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Terminados (1)" }));
    expect(screen.getByRole("button", { name: /OT-00007.*Trabajo terminado/ })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Pendientes (2)" }));
    expect(screen.queryByRole("button", { name: /OT-00007/ })).not.toBeInTheDocument();
  });

  it("avisa a quién le toca después de la acción", async () => {
    const user = userEvent.setup();
    abrir(id({ paso: "aprobar", operaciones: [operacion()] }));
    const aprobar = await screen.findByRole("button", { name: "Aprobar ruta" });
    api.detalle.mockResolvedValue(id({ paso: "iniciar", operacion_actual: 1, operaciones: [operacion()] }));
    await user.click(aprobar);
    expect(await screen.findByText("Hecho. Ahora le toca al Operador de Extrusión.")).toBeInTheDocument();
  });

  const enCamino = (extra: Partial<Entrega>) => ({
    id: 30, numero: "WIP-30", orden_produccion: { id: 5, numero: "OT-00005" }, origen: "Extrusión", destino: "Confección",
    es_nepa: false, motivo_desvio: "", kg: "50.00", ...extra,
  });

  it("recibe aquí solo lo que viene para esa etapa", async () => {
    const user = userEvent.setup();
    http.get.mockResolvedValue({ en_transito: [
      enCamino({}), enCamino({ id: 31, numero: "WIP-31", motivo_desvio: "Refilar" }),
      enCamino({ id: 32, numero: "WIP-32", orden_produccion: { id: 9, numero: "OT-00009" } }),
    ] });
    const confeccion = operacion({ clave: "confeccion", etapa: "Confección", paso: "recibir", wip: { ...operacion().wip, por_recibir: "50.00" } });
    abrir(id({ paso: "recibir", operacion_actual: 1, operaciones: [confeccion] }));
    const entrega = await screen.findByRole("group", { name: "Recibir WIP-30" });
    expect(screen.queryByText(/WIP-31|WIP-32/)).not.toBeInTheDocument();
    const kg = within(entrega).getByLabelText("Kg recibidos");
    await user.clear(kg);
    await user.type(kg, "48");
    const confirmar = within(entrega).getByRole("button", { name: "Confirmar recepción" });
    expect(confirmar).toBeDisabled();
    await user.type(within(entrega).getByLabelText(/Motivo de la diferencia/), "Balanza");
    await user.click(confirmar);
    expect(http.post).toHaveBeenCalledWith("/produccion/wip/30/recibir/", { kg: "48.00", motivo: "Balanza" });
    expect(await screen.findByRole("status")).toHaveTextContent("Recibido.");
  });

  const enAlmacenes = { destino: "Almacenes", a_almacenes: true, falta_entregar: false, en_transito: "50.00" };

  it("el producto terminado se recibe en NEPA, no aquí", async () => {
    abrir(id({ paso: "entregar", operacion_actual: 1, operaciones: [operacion({ paso: null, estado: "completada", wip: { ...operacion().wip, ...enAlmacenes } })] }));
    expect(await screen.findByRole("heading", { name: "Falta que Almacenes reciba" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Ir a NEPA" })).toHaveAttribute("href", "/produccion/nepa");
    expect(screen.queryByRole("button", { name: /Confirmar recepción|Rechazar/ })).not.toBeInTheDocument();
  });

  it("lo que está listo para Almacenes se entrega en NEPA, y lo anotado se puede corregir", async () => {
    abrir(id({ paso: "entregar", operacion_actual: 1, operaciones: [operacion({ paso: null, estado: "completada", wip: { ...operacion().wip, ...enAlmacenes, en_transito: "0.00", falta_entregar: true, por_entregar: "60.00", puede_entregar: true, puede_corregir: true } })] }));
    expect(await screen.findByRole("link", { name: "Entregar en NEPA" })).toHaveAttribute("href", "/produccion/nepa?q=OT-00005");
    expect(screen.getByRole("button", { name: /Volver a producir/ })).toBeInTheDocument();
  });

  it("mientras produce, lo que ya va a Almacenes también lleva a NEPA", async () => {
    abrir(enProceso({ registros: 1, wip: { ...operacion().wip, ...enAlmacenes } }));
    expect(await screen.findByRole("link", { name: "Ir a NEPA: 50,00 kg por recibir" })).toHaveAttribute("href", "/produccion/nepa");
    expect(screen.queryByRole("button", { name: /Recibir/ })).not.toBeInTheDocument();
  });

  it("entrega una parte ya hecha mientras la etapa sigue produciendo", async () => {
    const user = userEvent.setup();
    abrir(enProceso({ registros: 1, wip: { ...operacion().wip, por_entregar: "50.00", puede_entregar: true, requiere_visto_bueno: false } }));
    await user.click(await screen.findByRole("button", { name: "Entregar 50,00 kg a Confección" }));
    await user.click(screen.getByRole("button", { name: "Confirmar entrega" }));
    expect(http.post).toHaveBeenCalledWith("/produccion/wip/entregar/", expect.objectContaining({ operacion: 1, kg: "50.00" }));
    await waitFor(() => expect(screen.getByRole("link", { name: "Anotar producción" })).toBeInTheDocument());
  });

  it("bloquea el inicio cuando falta la aceptación comercial", async () => {
    abrir(id({ paso: "iniciar", operacion_actual: 1, operaciones: [operacion()], bloqueo: "Orden de trabajo: pendiente de revisión comercial." }));
    expect(await screen.findByText(/pendiente de revisión comercial/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /^Iniciar/ })).not.toBeInTheDocument();
  });
});

describe("leerCantidad", () => {
  it.each([["25,5", 25.5], ["1.500", 1500], ["1.500,25", 1500.25], ["10.5", 10.5], ["1500", 1500], ["0", null], ["-3", null], ["abc", null], ["", null]])(
    "%s → %s", (texto, esperado) => expect(leerCantidad(texto)).toBe(esperado),
  );
});

describe("nombreProducto", () => {
  const producto = { detalle_id: 1, material: "pebd", unidad: "bolsa" };
  it.each([
    ["BLS. PEAD 25X35X35 - AMARILLO", "25.00×35.00×35.00", "BLS. PEAD 25X35X35 - AMARILLO"],
    ["Bolsa", "40.00×60.50", "Bolsa · 40×60.50"],
    ["Bolsa", "100×60", "Bolsa · 100×60"],
  ])("%s con medida %s", (nombre, medida, esperado) => expect(nombreProducto({ ...producto, nombre, medida })).toBe(esperado));
});
