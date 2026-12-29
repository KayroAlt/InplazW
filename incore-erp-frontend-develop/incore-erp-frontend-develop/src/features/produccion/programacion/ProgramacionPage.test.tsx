import type { ReactNode } from "react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Link, MemoryRouter, useLocation } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type { AreasResponse, ColaTrabajo, CronogramaListado, DocumentoCronograma, EvaluacionCronograma, IdPendiente, Tablero } from "./programacion.types";

const api = vi.hoisted(() => ({
  areas: vi.fn(), listar: vi.fn(), tablero: vi.fn(), integral: vi.fn(), pendientes: vi.fn(), historial: vi.fn(),
  crear: vi.fn(), actualizar: vi.fn(), eliminar: vi.fn(), publicar: vi.fn(), reprogramar: vi.fn(), cerrar: vi.fn(), siguienteCiclo: vi.fn(),
  documento: vi.fn(), evaluacion: vi.fn(), cola: vi.fn(), habilitar: vi.fn(), retirarHabilitacion: vi.fn(),
}));
vi.mock("./programacion.api", () => ({ programacionApi: api }));

import ProgramacionPage from "./ProgramacionPage";
import { addDays, fechaCorta, lunesDe, toIso } from "./programacion.model";

const HOY = toIso(new Date());
const LUNES = lunesDe(HOY);
const maquinas = [{ id: 11, codigo: "EXT-01", nombre: "EXT-01", estado: "operativo" }, { id: 12, codigo: "EXT-02", nombre: "EXT-02", estado: "operativo" }];
const areas = (puede = true): AreasResponse => ({
  areas: [
    { id: 3, nombre: "Confección", maquinas: [] },
    { id: 1, nombre: "Extrusión", maquinas },
    { id: 2, nombre: "Flexografía", maquinas: [] },
  ],
  jornada_operativa: HOY,
  puede_programar: puede,
});
const pendiente = (id: number, numero: string, libre: string): IdPendiente => ({
  orden_produccion: { id, numero, estado: "aprobada_jefe" },
  pedido: { id: 1, numero: "PED-1", cliente: "Cliente Andino", fecha_entrega: null },
  producto: { detalle_id: 1, nombre: `Producto ${numero}`, medida: "40×60", material: "BD", unidad: "kg" },
  avance_id: 0, importe_bs: "1000", kg_objetivo: libre, sin_kg_objetivo: false,
  kg_hechos_area: "0", kg_saldo_area: libre, kg_reservado_otros: "0", kg_libre: libre, en_cronograma: false, ruta: ["Extrusión"],
});
const cronograma = (estado: CronogramaListado["estado"], visual: CronogramaListado["estado_visual"]): CronogramaListado => ({
  id: 50, numero: 100, area: { id: 1, nombre: "Extrusión" }, fecha_inicio: LUNES, fecha_fin: "", semana_iso: 52,
  corte_inicio: null, corte_fin: null, version: 0, estado, estado_visual: visual, estado_visual_label: "", observaciones: "",
  motivo_ultimo_cambio: "", origen: null, creado_por: null, publicado_por: null, publicado_en: null, cerrado_por: null, cerrado_en: null,
  puede_cerrar: visual === "pendiente_cierre", puede_reprogramar: visual === "vigente", puede_editar: estado === "borrador", ids: 1, kg_plan: "100",
});
const tablero = (c: CronogramaListado): Tablero => ({
  cronograma: c,
  resumen: { ids: 1, kg_plan: "100", kg_procesados: "40", kg_conformes: "40", kg_saldo: "60", cumplimiento: 40, monto_bs: "1000", monto_parcial: false,
    ids_pendientes_area: 2, kg_objetivo_cartera: "300", kg_pendientes_area: "260", kg_libres: "160" },
  maquinas: [{
    equipo: maquinas[0],
    lineas: [{ ...pendiente(7, "OT-7", "100"), linea_id: 1, posicion: 1, fecha_programada: null, equipo: maquinas[0],
      kg_plan: "100", kg_procesados: "40", kg_conformes: "40", kg_saldo: "60", avance_plan: 40, observaciones: "", fuera_de_cartera: false, terminado: false }],
    totales: { ids: 1, kg_plan: "100", kg_procesados: "40", kg_conformes: "40", kg_saldo: "60", cumplimiento: 40, monto_bs: "1000", monto_parcial: false },
  }, { equipo: maquinas[1], lineas: [], totales: { ids: 0, kg_plan: "0", kg_procesados: "0", kg_conformes: "0", kg_saldo: "0", cumplimiento: null, monto_bs: "0", monto_parcial: false } }],
  totales: { ids: 1, kg_plan: "100", kg_procesados: "40", kg_conformes: "40", kg_saldo: "60", cumplimiento: 40, monto_bs: "1000", monto_parcial: false },
});

const fases = [
  { etapa: "Extrusión", objetivo_kg: "100", hecho_kg: "40", pendiente_kg: "60", avance: 40, estado: "en_curso" },
  { etapa: "Confección", objetivo_kg: "100", hecho_kg: "0", pendiente_kg: "100", avance: 0, estado: "pendiente" },
];
const conAvance = (t: Tablero): Tablero => ({
  ...t,
  maquinas: t.maquinas.map(m => ({ ...m, lineas: m.lineas.map(l => ({ ...l, fases, ruta: ["Extrusión", "Confección"], kg_pt: "10", objetivo: "100" })) })),
});
const documentoDe = (c: CronogramaListado): DocumentoCronograma => ({
  cronograma: c, version: 0, historico: false, estado_label: "Vigente", motivo: "",
  maquinas: [{
    equipo: maquinas[0],
    lineas: [{ posicion: 1, fecha_programada: null, orden_produccion: { id: 7, numero: "OT-7", estado: "aprobada_jefe" },
      pedido: { id: 1, numero: "PED-1", cliente: "Cliente Andino", fecha_entrega: null },
      producto: { detalle_id: 1, nombre: "Producto OT-7", medida: "40×60", material: "BD", unidad: "kg" },
      kg_plan: "100.00", kg_procesados: "40.00", kg_no_conformes: "0.00", kg_saldo: "60.00" }],
    totales: { kg_plan: "100.00", kg_procesados: "40.00", kg_saldo: "60.00" },
  }],
  totales: { kg_plan: "100.00", kg_procesados: "40.00", kg_saldo: "60.00" },
});
const colaDe = (c: CronogramaListado, extra: Partial<ColaTrabajo> = {}): ColaTrabajo => ({
  cronograma: c, version_consultada: 0, historico: false, jornada: HOY, jornada_etiqueta: `${HOY} 07:00 → mañana 07:00`,
  jornadas: [{ fecha: HOY, etiqueta: `${HOY} 07:00 → mañana`, hoy: true, pasada: false }],
  maquinas: [{ equipo: maquinas[0], dias: { [HOY]: "0" }, total: "0" }],
  equipo_filtrado: null, puede_habilitar: true, motivo_bloqueo: null,
  candidatos: [{ linea_id: 1, equipo: maquinas[0], orden_produccion: { id: 7, numero: "OT-7", estado: "aprobada_jefe" }, pedido: null,
    producto: { detalle_id: 1, nombre: "Producto OT-7", medida: "", material: "", unidad: "kg" },
    kg_plan: "100.00", kg_procesados: "40.00", kg_no_conformes: "0.00", kg_en_cola: "0.00", kg_habilitable: "60.00" }],
  trabajos: [],
  resumen: { kg_habilitados: "0", kg_hechos: "0", kg_saldo: "0", kg_arrastre: "0", kg_habilitable: "60", kg_cola_dia: "100", kg_hechos_dia: "68", cumplimiento_dia: 68 },
  ...extra,
});
const trabajo = {
  id: 5, referencia: "COLA-00001", jornada: HOY, version: 0, equipo: maquinas[0], equipo_real: null,
  orden_produccion: { id: 7, numero: "OT-7", estado: "aprobada_jefe" }, pedido: null, producto: null,
  kg_habilitados: "30.00", kg_hechos: "10.00", kg_saldo: "20.00", estado: "parcial" as const, estado_label: "Parcial",
  arrastre: false, posicion: 1, puede_retirar: true, creado_por: "jefe", creado_en: HOY, liberado_en: null, motivo_liberacion: "",
};

const Ruta = () => { const l = useLocation(); return <i data-testid="ruta">{l.pathname + l.search}</i>; };
function renderPage(extra?: ReactNode) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={client}><MemoryRouter><ProgramacionPage /><Ruta />{extra}</MemoryRouter></QueryClientProvider>);
}

const plan = () => screen.findByRole("region", { name: "Plan elegido" });
/** La cola de cada cronograma se abre desde el archivo. */
async function abrirCola(user: ReturnType<typeof userEvent.setup>) {
  await user.click(await screen.findByRole("button", { name: "Archivo de cronogramas" }));
  await user.click(await screen.findByRole("button", { name: "Ver cola N° 100" }));
  return screen.findByRole("document", { name: "Cola de trabajo" });
}

describe("ProgramacionPage", () => {
  beforeEach(() => {
    Object.values(api).forEach(fn => fn.mockReset());
    api.areas.mockResolvedValue(areas());
    api.listar.mockResolvedValue([]);
    api.pendientes.mockResolvedValue([pendiente(1, "OT-1", "120"), pendiente(2, "OT-2", "80")]);
    api.historial.mockResolvedValue([]);
    api.integral.mockResolvedValue({ semana: { fecha_inicio: LUNES, fecha_fin: LUNES, semana_iso: 52 }, resumen: tablero(cronograma("publicado", "vigente")).totales, areas: [], cartera: [] });
    vi.spyOn(window, "confirm").mockReturnValue(true);
  });

  it("ordena las áreas según el proceso y abre Extrusión en la semana actual", async () => {
    renderPage();
    const areas = await screen.findByRole("navigation", { name: "Área" });
    expect(within(areas).getAllByRole("button").map(t => t.textContent)).toEqual(["Extrusión", "Flexografía", "Confección", "Todas"]);
    expect(within(areas).getByRole("button", { name: "Extrusión" })).toHaveAttribute("aria-pressed", "true");
    expect(await plan()).toHaveTextContent("Sin plan");
    expect(await plan()).toHaveTextContent(`${fechaCorta(LUNES)} al ${fechaCorta(addDays(LUNES, 6))} · corte ${fechaCorta(addDays(LUNES, 7))}, 07:00`);
    expect(screen.getByRole("button", { name: "Publicar" })).toBeDisabled();
  });

  it("el calendario muestra el estado de cada semana y las entregas sin programar", async () => {
    const user = userEvent.setup();
    api.listar.mockResolvedValue([cronograma("borrador", "borrador")]);
    api.tablero.mockResolvedValue(tablero(cronograma("borrador", "borrador")));
    api.pendientes.mockResolvedValue([
      { ...pendiente(1, "OT-1", "120"), pedido: { id: 1, numero: "PED-1", cliente: "C", fecha_entrega: `${HOY}T12:00:00+00:00` } }, pendiente(7, "OT-7", "60"),
    ]);
    renderPage();
    const calendario = await screen.findByRole("region", { name: "Calendario" });
    expect(await within(calendario).findByText("N° 100 · Borrador")).toBeInTheDocument();
    expect(await within(calendario).findByRole("img", { name: "Entrega sin programar" })).toBeInTheDocument();
    // Los 60 kg que le faltan a OT-7 ya están en el borrador: no es pendiente.
    expect(await screen.findByRole("heading", { name: "ID pendientes (1)" })).toBeInTheDocument();
    // Mirar otro mes no cambia la semana elegida ni su cronograma.
    await user.click(within(calendario).getByRole("button", { name: "Mes siguiente" }));
    await user.click(within(calendario).getByRole("button", { name: "Mes siguiente" }));
    expect(await plan()).toHaveTextContent("Cronograma N° 100 · V0");
  });

  it("calcula la carga de la extrusora y resuelve el aviso con un clic", async () => {
    const user = userEvent.setup();
    const datos = areas();
    datos.areas[1].maquinas = maquinas.map(m => ({ ...m, kg_h: { PEBD: "10.00" } }));
    api.areas.mockResolvedValue(datos);
    api.pendientes.mockResolvedValue([pendiente(1, "OT-1", "1440"), pendiente(2, "OT-2", "480")]);
    renderPage();
    await user.click(await screen.findByLabelText("Marcar OT-1"));
    await user.click(screen.getByLabelText("Marcar OT-2"));
    await user.click(screen.getByRole("button", { name: "Asignar" }));
    const ext1 = screen.getByRole("rowgroup", { name: "EXT-01" });
    expect(ext1).toHaveTextContent("8,0 de 7 días");
    expect(ext1).toHaveTextContent("Excede 240 kg");
    expect(await plan()).toHaveTextContent("1 punto por revisar");
    // Solo avisa: se puede publicar igual.
    expect(screen.getByRole("button", { name: "Publicar" })).toBeEnabled();
    await user.click(screen.getByRole("button", { name: "Pasar OT-2 a EXT-02" }));
    expect(ext1).toHaveTextContent("6,0 de 7 días");
    expect(screen.getByLabelText("Máquina de OT-2")).toHaveValue("12");
    expect(await plan()).toHaveTextContent("Nada por revisar.");
  });

  it("no deja publicar más kg que el saldo y ofrece corregirlo", async () => {
    const user = userEvent.setup();
    renderPage();
    await user.click(await screen.findByLabelText("Marcar OT-1"));
    await user.click(screen.getByRole("button", { name: "Asignar" }));
    await user.clear(screen.getByLabelText("Kg de OT-1"));
    await user.type(screen.getByLabelText("Kg de OT-1"), "1.200");
    expect(await plan()).toHaveTextContent("OT-1 · 1.200 kg supera su saldo de 120 kg");
    expect(screen.getByRole("button", { name: "Publicar" })).toBeDisabled();
    await user.click(screen.getByRole("button", { name: "Usar 120 kg" }));
    expect(screen.getByLabelText("Kg de OT-1")).toHaveValue("120");
    expect(screen.getByRole("button", { name: "Publicar" })).toBeEnabled();
  });

  it("«Todas» resume cada área y abre la que se elija", async () => {
    const user = userEvent.setup();
    const c = cronograma("publicado", "vigente");
    api.listar.mockResolvedValue([c]);
    api.tablero.mockResolvedValue(tablero(c));
    api.integral.mockResolvedValue({
      semana: { fecha_inicio: LUNES, fecha_fin: LUNES, semana_iso: 52 }, resumen: tablero(c).totales, areas: [tablero(c)],
      cartera: [{ area: 1, kg_libres: "160.00", entregas_sin_programar: [HOY] }, { area: 2, kg_libres: "50.00", entregas_sin_programar: [] }],
    });
    renderPage();
    await user.click(await screen.findByRole("button", { name: "Todas" }));
    const tabla = await screen.findByRole("region", { name: "Todas las áreas" });
    const fila = (area: string) => within(tabla).getByText(area).closest("tr")!;
    await waitFor(() => expect(fila("Extrusión")).toHaveTextContent("N° 100 · V0Publicado1100406040,0%160"));
    expect(fila("Flexografía")).toHaveTextContent("—Sin plan0000—50");
    expect(await plan()).toHaveTextContent("1 de 3 áreas publicadas");
    expect(await plan()).toHaveTextContent("Sin programar kg210");
    expect(screen.getByRole("img", { name: "Entrega sin programar" })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Abrir Extrusión" }));
    expect(await screen.findByRole("region", { name: "Programa por máquina" })).toBeInTheDocument();
  });

  it("con el plan publicado lleva a Trabajos del día de su área", async () => {
    const user = userEvent.setup();
    const c = cronograma("publicado", "vigente");
    api.listar.mockResolvedValue([c]);
    api.tablero.mockResolvedValue(tablero(c));
    renderPage();
    await user.click(await screen.findByRole("button", { name: "Trabajos del día" }));
    expect(screen.getByTestId("ruta")).toHaveTextContent("/produccion/cola?area=1");
  });

  it("muestra las versiones y abre la que se elija", async () => {
    const user = userEvent.setup();
    const c = { ...cronograma("publicado", "vigente"), version: 1, motivo_ultimo_cambio: "Falla en EXT-01" };
    api.listar.mockResolvedValue([c]);
    api.tablero.mockResolvedValue(tablero(c));
    api.historial.mockResolvedValue([{
      version: 0, motivo: "Falla en EXT-01", usuario: "Jefe", fecha: `${HOY}T15:00:00+00:00`, fecha_inicio: LUNES, fecha_fin: null,
      lineas: [{ orden_produccion: 7, numero: "OT-7", equipo: 11, equipo_codigo: "EXT-01", cantidad_programada: "90.00", fecha_programada: null, posicion: 1 }],
    }]);
    api.documento.mockResolvedValue(documentoDe(c));
    renderPage();
    await user.click(await screen.findByRole("button", { name: "Versiones" }));
    const versiones = await screen.findByRole("document", { name: "Versiones del cronograma N° 100" });
    expect((await within(versiones).findByText("V0")).closest("tr")).toHaveTextContent("JefeFalla en EXT-01190");
    await user.click(within(versiones).getByRole("button", { name: "Ver V0" }));
    await waitFor(() => expect(api.documento).toHaveBeenCalledWith(50, 0));
  });

  it("al reprogramar, un ID terminado se conserva sin poder cambiarlo", async () => {
    const user = userEvent.setup();
    const c = cronograma("publicado", "vigente");
    const t = tablero(c);
    t.maquinas[0].lineas[0].terminado = true;
    api.listar.mockResolvedValue([c]);
    api.tablero.mockResolvedValue(t);
    renderPage();
    const boton = await screen.findByRole("button", { name: "Reprogramar" });
    await waitFor(() => expect(boton).toBeEnabled());
    await user.click(boton);
    expect(screen.getByLabelText("Kg de OT-7")).toBeDisabled();
    expect(screen.getByLabelText("Máquina de OT-7")).toBeDisabled();
    expect(screen.getByLabelText("Quitar OT-7")).toBeEnabled();
    expect(screen.getByText(/Área terminada/)).toBeInTheDocument();
  });

  it("asigna IDs pendientes a una máquina y publica (crear + publicar)", async () => {
    const user = userEvent.setup();
    api.crear.mockResolvedValue(tablero({ ...cronograma("borrador", "borrador"), id: 77 }));
    api.publicar.mockResolvedValue(tablero({ ...cronograma("publicado", "vigente"), id: 77 }));
    renderPage();
    await user.click(await screen.findByLabelText("Marcar OT-1"));
    await user.click(screen.getByLabelText("Marcar OT-2"));
    await user.selectOptions(screen.getByLabelText("Máquina para los ID marcados"), "12");
    await user.click(screen.getByRole("button", { name: "Asignar" }));
    await user.clear(screen.getByLabelText("Kg de OT-1"));
    await user.type(screen.getByLabelText("Kg de OT-1"), "100");
    await user.click(screen.getByRole("button", { name: /^Publicar$/ }));
    await waitFor(() => expect(api.publicar).toHaveBeenCalledWith(77));
    expect(api.crear).toHaveBeenCalledWith({
      area_produccion: 1, fecha_inicio: LUNES,
      lineas: [
        { orden_produccion: 1, equipo: 12, cantidad_programada: "100.00", fecha_programada: null, posicion: 1 },
        { orden_produccion: 2, equipo: 12, cantidad_programada: "80.00", fecha_programada: null, posicion: 2 },
      ],
    });
    expect(await screen.findByText(/publicado\./)).toBeInTheDocument();
  });

  it("sugiere los saldos del cronograma anterior y los añade a la máquina que tenían", async () => {
    const user = userEvent.setup();
    const saldo = (equipo: number, hecho: string, kg: string) => ({
      cronograma: { id: 49, numero: 99 }, semana_iso: 51, equipo, kg_plan: "100", kg_procesados: hecho, kg_no_conformes: "0", kg_saldo: kg,
    });
    api.pendientes.mockResolvedValue([
      { ...pendiente(1, "OT-1", "120"), arrastre: saldo(12, "60", "40") },
      { ...pendiente(2, "OT-2", "80"), arrastre: saldo(999, "0", "50") },
      { ...pendiente(3, "OT-3", "70"), arrastre: null },
    ]);
    renderPage();
    const aviso = await screen.findByRole("note");
    expect(aviso).toHaveTextContent("2 saldos de la semana 51 · 90 kg");
    expect(screen.getByText(/Saldo sem\. 51 · EXT-02 · 40 kg/)).toBeInTheDocument();
    expect(screen.getByText(/Saldo sem\. 51 · sin máquina · 50 kg/)).toBeInTheDocument();
    await user.click(within(aviso).getByRole("button", { name: "Añadir a su máquina" }));
    expect(screen.getByLabelText("Kg de OT-1")).toHaveValue("40");
    expect(screen.getByLabelText("Máquina de OT-1")).toHaveValue("12");
    // Su máquina ya no está en el área: va a la que tiene menos carga.
    expect(screen.getByLabelText("Máquina de OT-2")).toHaveValue("11");
    expect(screen.queryByLabelText("Kg de OT-3")).not.toBeInTheDocument();
    expect(screen.queryByRole("note")).not.toBeInTheDocument();
  });

  it("muestra el error del backend al guardar", async () => {
    const user = userEvent.setup();
    api.crear.mockRejectedValue({ details: { detail: "Línea 1: excede el saldo libre del ID OT-1." } });
    renderPage();
    await user.click(await screen.findByLabelText("Marcar OT-1"));
    await user.click(screen.getByRole("button", { name: "Asignar" }));
    await user.click(screen.getByRole("button", { name: "Guardar borrador" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("excede el saldo libre");
  });

  it("guarda el borrador diciendo cuál tenía en pantalla", async () => {
    const user = userEvent.setup();
    const c = { ...cronograma("borrador", "borrador"), actualizado_en: "2026-12-29T12:00:00+00:00" };
    api.listar.mockResolvedValue([c]);
    api.tablero.mockResolvedValue(tablero(c));
    api.actualizar.mockRejectedValue(new Error("Otra persona cambió este borrador"));
    renderPage();
    await user.click(await screen.findByRole("button", { name: "Guardar borrador" }));
    expect(api.actualizar).toHaveBeenCalledWith(50, expect.objectContaining({ visto: c.actualizado_en }));
    expect(await screen.findByText("Otra persona cambió este borrador")).toBeInTheDocument();
    // Se vuelve a pedir: al descartar se ve lo de la otra persona.
    await waitFor(() => expect(api.tablero.mock.calls.length).toBeGreaterThan(1));
  });

  it("reprogramar exige motivo y envía la nueva versión", async () => {
    const user = userEvent.setup();
    const vigente = cronograma("publicado", "vigente");
    api.listar.mockResolvedValue([vigente]);
    api.tablero.mockResolvedValue(tablero(vigente));
    api.pendientes.mockResolvedValue([pendiente(7, "OT-7", "60")]);
    api.reprogramar.mockResolvedValue(tablero({ ...vigente, version: 1 }));
    renderPage();
    await user.click(await screen.findByRole("button", { name: /^Reprogramar$/ }));
    const guardar = screen.getByRole("button", { name: "Guardar V1" });
    expect(guardar).toBeDisabled();
    await user.type(screen.getByLabelText("Motivo del cambio"), "Falla en EXT-01");
    await user.click(guardar);
    await waitFor(() => expect(api.reprogramar).toHaveBeenCalledWith(50, expect.objectContaining({ motivo: "Falla en EXT-01", version: 0 })));
  });

  it("salir con cambios sin guardar pregunta; sin cambios, no", async () => {
    const user = userEvent.setup();
    const vigente = cronograma("publicado", "vigente");
    api.listar.mockResolvedValue([vigente]);
    api.tablero.mockResolvedValue(tablero(vigente));
    const confirmar = vi.spyOn(window, "confirm").mockReturnValue(false);
    confirmar.mockClear();
    renderPage(<Link to="/produccion/cola">Menú</Link>);
    await user.click(await screen.findByRole("button", { name: /^Reprogramar$/ }));
    await user.type(screen.getByLabelText("Kg de OT-7"), "5");
    await user.click(screen.getByText("Menú"));
    expect(confirmar).toHaveBeenCalledTimes(1);
    expect(screen.getByTestId("ruta")).toHaveTextContent(/^\/$/);
    await user.click(screen.getByRole("button", { name: "Cancelar" }));
    await user.click(screen.getByText("Menú"));
    expect(confirmar).toHaveBeenCalledTimes(1);
    expect(screen.getByTestId("ruta")).toHaveTextContent("/produccion/cola");
  });

  it("en modo consulta no muestra acciones de edición", async () => {
    api.areas.mockResolvedValue(areas(false));
    const vigente = cronograma("publicado", "vigente");
    api.listar.mockResolvedValue([vigente]);
    api.tablero.mockResolvedValue(tablero(vigente));
    renderPage();
    expect(await screen.findByText(/Modo consulta/)).toBeInTheDocument();
    await screen.findByRole("button", { name: "Avance productivo de OT-7" });
    expect(screen.queryByRole("button", { name: /^Reprogramar$/ })).not.toBeInTheDocument();
    const pendientes = screen.getByRole("region", { name: "ID pendientes" });
    expect(within(pendientes).queryAllByRole("checkbox")).toHaveLength(0);
  });
  it("Ver cronograma muestra el documento por máquina", async () => {
    const user = userEvent.setup();
    const vigente = cronograma("publicado", "vigente");
    api.listar.mockResolvedValue([vigente]);
    api.tablero.mockResolvedValue(tablero(vigente));
    api.documento.mockResolvedValue(documentoDe(vigente));
    renderPage();
    await user.click(await screen.findByRole("button", { name: "Ver cronograma" }));
    const doc = await screen.findByRole("document", { name: /Cronograma N° 100/ });
    expect(api.documento).toHaveBeenCalledWith(50, null);
    expect(within(doc).getByText("Cronograma semanal · Extrusión")).toBeInTheDocument();
    expect(within(doc).getByRole("region", { name: "Máquina EXT-01" })).toHaveTextContent("OT-7 · PED-1");
    expect(within(doc).getByText("Subtotal EXT-01")).toBeInTheDocument();
    expect(within(doc).getByRole("button", { name: /Imprimir \/ PDF/ })).toBeInTheDocument();
  });

  it("Avance productivo abre el reporte integral del ID", async () => {
    const user = userEvent.setup();
    const vigente = cronograma("publicado", "vigente");
    api.listar.mockResolvedValue([vigente]);
    api.tablero.mockResolvedValue(conAvance(tablero(vigente)));
    renderPage();
    const botones = await screen.findAllByRole("button", { name: "Avance productivo de OT-7" });
    await user.click(botones[0]);
    const doc = await screen.findByRole("document", { name: "Reporte integral · OT-7" });
    expect(within(doc).getByText("Reporte integral de avance")).toBeInTheDocument();
    expect(within(doc).getByText("Extrusión")).toBeInTheDocument();
    expect(within(doc).getByText("Confección")).toBeInTheDocument();
    expect(within(doc).getByText("10,000 kg")).toBeInTheDocument();
    expect(within(doc).getByText("90,000 kg")).toBeInTheDocument();
    expect(within(doc).getByRole("link", { name: "Ver en Pedidos e IDs" })).toHaveAttribute("href", "/produccion/pedidos-ids/1");
  });

  it("la cola de trabajo valida y habilita kg de la jornada", async () => {
    const user = userEvent.setup();
    const vigente = cronograma("publicado", "vigente");
    api.listar.mockResolvedValue([vigente]);
    api.tablero.mockResolvedValue(tablero(vigente));
    api.cola.mockResolvedValue(colaDe(vigente));
    api.habilitar.mockResolvedValue({ ...colaDe(vigente, { trabajos: [trabajo] }), mensaje: "Jornada habilitada: 1 trabajo(s) en COLA-00001." });
    renderPage();
    const cola = await abrirCola(user);
    const kg = await within(cola).findByLabelText("Kg a habilitar de OT-7");
    await user.type(kg, "70");
    await user.click(within(cola).getByRole("button", { name: "Habilitar jornada" }));
    expect(await within(cola).findByRole("alert")).toHaveTextContent("máximo habilitable 60.00 kg");
    expect(api.habilitar).not.toHaveBeenCalled();
    await user.clear(kg);
    await user.type(kg, "30");
    await user.click(within(cola).getByRole("button", { name: "Habilitar jornada" }));
    await waitFor(() => expect(api.habilitar).toHaveBeenCalledWith(50, { jornada: HOY, lineas: [{ orden_produccion: 7, kg: "30.00" }] }));
    expect(await within(cola).findByRole("status")).toHaveTextContent("COLA-00001");
  });

  it("retirar saldo de la cola pide motivo", async () => {
    const user = userEvent.setup();
    const vigente = cronograma("publicado", "vigente");
    api.listar.mockResolvedValue([vigente]);
    api.tablero.mockResolvedValue(tablero(vigente));
    api.cola.mockResolvedValue(colaDe(vigente, { trabajos: [trabajo] }));
    api.retirarHabilitacion.mockResolvedValue({ ...colaDe(vigente), mensaje: "Saldo de COLA-00001 retirado. Lo hecho se conserva." });
    renderPage();
    const cola = await abrirCola(user);
    await user.click(await within(cola).findByRole("button", { name: "Retirar saldo" }));
    await user.click(within(cola).getByRole("button", { name: "Confirmar" }));
    expect(await within(cola).findByRole("alert")).toHaveTextContent("motivo");
    await user.type(within(cola).getByLabelText("Motivo para retirar COLA-00001"), "Falta material");
    await user.click(within(cola).getByRole("button", { name: "Confirmar" }));
    await waitFor(() => expect(api.retirarHabilitacion).toHaveBeenCalledWith(50, { habilitaciones: [5], motivo: "Falta material" }, HOY));
  });

  it("en modo consulta la cola no permite habilitar", async () => {
    const user = userEvent.setup();
    api.areas.mockResolvedValue(areas(false));
    const vigente = cronograma("publicado", "vigente");
    api.listar.mockResolvedValue([vigente]);
    api.tablero.mockResolvedValue(tablero(vigente));
    api.cola.mockResolvedValue(colaDe(vigente, { trabajos: [trabajo] }));
    renderPage();
    const cola = await abrirCola(user);
    expect(await within(cola).findByText(/solo el Jefe de Producción habilita/)).toBeInTheDocument();
    expect(within(cola).queryByLabelText("Kg a habilitar de OT-7")).not.toBeInTheDocument();
    expect(within(cola).queryByRole("button", { name: "Retirar saldo" })).not.toBeInTheDocument();
  });

  it("Evaluar muestra plan inicial, final y cumplimiento", async () => {
    const user = userEvent.setup();
    const vigente = cronograma("publicado", "vigente");
    api.listar.mockResolvedValue([vigente]);
    api.tablero.mockResolvedValue(tablero(vigente));
    const evaluacion: EvaluacionCronograma = {
      cronograma: vigente, versiones: 2,
      resumen: { kg_plan_inicial: "160.00", kg_plan_final: "120.00", kg_procesados: "100", kg_conformes: "90", kg_no_conformes: "10", area_kg_inicial: "500",
        area_kg_ingresos: "680", area_kg_hechos: "300", avance_area: 25.42, kg_falta_material: "40", kg_saldo: "30", kg_habilitados: "30.00", cumplimiento: 75 },
      filas: [{ equipo: maquinas[0], orden_produccion: { id: 7, numero: "OT-7", estado: "aprobada_jefe" }, pedido: null, producto: null,
        kg_inicial: "100.00", kg_final: "120.00", kg_procesados: "90", kg_conformes: "80", kg_no_conformes: "10",
        cumplimiento: 66.67, kg_entrado: "600", kg_salido: "580", avance_id_area: 96.67, kg_falta_material: "40", origen_material: "Extrusión", kg_pendiente: "30.00", kg_habilitados: "30.00", kg_saldo_area: "150.00", retirado_del_plan: false }],
      cierre: { cerrado_en: null, cerrado_por: null, siguiente: null },
    };
    api.evaluacion.mockResolvedValue(evaluacion);
    renderPage();
    await user.click(await screen.findByRole("button", { name: "Evaluar" }));
    const doc = await screen.findByRole("document", { name: /Evaluación · Cronograma N° 100/ });
    expect(within(doc).getByText("160,0 kg")).toBeInTheDocument();
    expect(within(doc).getByText("75,0%")).toBeInTheDocument();
    expect(within(doc).getByText("10,0 rechazado")).toBeInTheDocument();
    expect(within(doc).getByText("Falta recibir 40,0 kg de Extrusión")).toBeInTheDocument();
    expect(within(doc).getByText(/2 versiones/)).toBeInTheDocument();
  });

  it("arrastrar un ID pendiente a una máquina lo añade al programa", async () => {
    renderPage();
    const fila = (await screen.findByLabelText("Marcar OT-2")).closest("tr")!;
    const datos: Record<string, string> = {};
    const dataTransfer = {
      setData: (k: string, v: string) => { datos[k] = v; },
      getData: (k: string) => datos[k] ?? "",
      dropEffect: "none", effectAllowed: "all",
    };
    fireEvent.dragStart(fila, { dataTransfer });
    expect(datos["text/plain"]).toBe("ids:2");
    const destino = screen.getByRole("rowgroup", { name: "EXT-02" });
    fireEvent.dragOver(destino, { dataTransfer });
    fireEvent.drop(destino, { dataTransfer });
    expect(await screen.findByLabelText("Kg de OT-2")).toHaveValue("80");
    expect(screen.getByLabelText("Máquina de OT-2")).toHaveValue("12");
  });
});
