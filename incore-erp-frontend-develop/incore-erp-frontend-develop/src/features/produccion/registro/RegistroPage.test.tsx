import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type { IdEjecucion, OperacionDetalle } from "../ejecucion/ejecucion.types";
import type { Hoja, Pieza } from "./registro.types";

const eje = vi.hoisted(() => ({ listar: vi.fn(), iniciar: vi.fn(), finalizar: vi.fn(), registrarMerma: vi.fn(), cambiarMaquina: vi.fn() }));
const reg = vi.hoisted(() => ({
  hoja: vi.fn(), pieza: vi.fn(), bobina: vi.fn(), corte: vi.fn(), anular: vi.fn(), insumo: vi.fn(), detener: vi.fn(), reanudar: vi.fn(),
}));
vi.mock("../ejecucion/ejecucion.api", () => ({ ejecucionApi: eje }));
vi.mock("./registro.api", async () => {
  const { useQuery } = await import("@tanstack/react-query");
  return { registroApi: reg, useHoja: (id: number) => useQuery({ queryKey: ["produccion", "registro", id], queryFn: () => reg.hoja(id) }) };
});

vi.mock("../tintas/TintasEtapa", () => ({ TintasEtapa: () => null }));

import RegistroPage from "./RegistroPage";
import { leerPeso, trabajosDe } from "./registro.model";

const maquina = (id: number, codigo: string) => ({ id, codigo, nombre: codigo, estado: "operativo" });
const operacion = (extra: Partial<OperacionDetalle> = {}): OperacionDetalle => ({
  paso: "producir", motivo_cierre: "", detenida: false, mezcla: null,
  wip: { destino: "Confección", a_almacenes: false, aceptado: "0", por_aclarar: "0", falta_entregar: true, recibido: null, por_recibir: "0", por_procesar: null, entregado: "0", en_transito: "0", por_entregar: "0", puede_entregar: false, requiere_visto_bueno: true, de_paso: [] },
  id: 1, numero: 1, clave: "extrusion", etapa: "Extrusión", estado: "en_proceso", equipo: maquina(11, "EXT-01"), maquina_programada: null,
  iniciada_en: "2026-01-05T12:00:00Z", finalizada_en: null, unidad_sugerida: "kg", requiere_peso: false, registros: 0, kg_producidos: "0.00",
  unidades_producidas: null, kg_merma: "0.00", calidad_final: null, reaperturas: [], resultados: [], mermas: [], alternativas: [], ...extra,
});
const id = (operaciones: OperacionDetalle[], extra: Partial<IdEjecucion> = {}): IdEjecucion => ({
  orden_produccion: { id: 5, numero: "OT-00005", estado: "en_proceso" }, pedido: { id: 2, numero: "PED-2", cliente: "Cliente", fecha_entrega: null },
  producto: { detalle_id: 3, nombre: "Bolsa", medida: "40×60", material: "pebd", unidad: "bolsa" }, avance_id: 0, importe_bs: null,
  kg_objetivo: "200.00", sin_kg_objetivo: false, fases: [], lote: null, revision_comercial: "aceptada", revision_comercial_label: "",
  paso: "producir", paso_label: "", operacion_actual: 1, operaciones, ...extra,
});
const pieza = (extra: Partial<Pieza> = {}): Pieza => ({
  id: 9, codigo: "OT-00005-1-001", numero: 1, turno: "Diurno", operadores: "Ana", hora_inicio: null, hora_fin: "2026-01-05T13:00:00Z",
  scrap_kg: null, scrap_motivo: "", observaciones: "", usuario: "ana", anulada: false, motivo_anulacion: "", peso_bruto: "51.700", peso_cono: "1.700",
  peso_forro: "0.000", peso_neto: "50.00", unidades: null, etiquetado: true, conforme: true, defecto: "", bobina_entrada: "", peso_entrada: null, metros: null, ...extra,
});
const hoja = (o: OperacionDetalle, extra: Partial<Hoja> = {}): Hoja => ({
  puede_gestionar: true, puede_ejecutar: true, bloqueo: null, ruta_aprobada: true, orden_produccion: { id: 5, numero: "OT-00005", estado: "en_proceso" },
  pedido: null, producto: null, kg_objetivo: "200", objetivo: "10000", fase: null, operacion: o, exige_unidades: o.clave === "confeccion",
  instrucciones: [], bobinas_disponibles: [], insumos: [],
  sugerido: { operadores: "Ana", hora_inicio: "2026-01-05T13:00:00Z", hora_inicio_bobina: null, peso_cono: "1.700", peso_forro: "", unidades: null },
  totales: { piezas: 0, kg_neto: "0", kg_no_conforme: "0", kg_scrap: "0", kg_entrada: null, kg_diferencia: null, metros: "0", unidades: 0, unidades_confeccionadas: 0 },
  piezas: [], bobinas: [], cortes: [], paradas: [], ...extra,
});

function abrir(h: Hoja) {
  eje.listar.mockResolvedValue({ puede_gestionar: true, puede_ejecutar: true, ids: [id([h.operacion])] });
  reg.hoja.mockResolvedValue(h);
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[`/produccion/registro?area=${h.operacion.clave}`]}><RegistroPage /></MemoryRouter>
    </QueryClientProvider>,
  );
}

describe("RegistroPage", () => {
  beforeEach(() => {
    [...Object.values(eje), ...Object.values(reg)].forEach(fn => fn.mockReset().mockResolvedValue({ exito: true, mensaje: "Hecho." }));
  });

  it("calcula el neto, guarda la bobina y deja el formulario listo para la siguiente", async () => {
    const user = userEvent.setup();
    abrir(hoja(operacion()));
    const form = await screen.findByRole("form", { name: "Registrar bobina" });
    await user.type(within(form).getByLabelText("Peso bruto (kg)"), "51,7");
    expect(within(form).getByRole("status")).toHaveTextContent("50,00 kg");
    expect(within(form).getByLabelText("Hora inicio")).toHaveValue("09:00");
    await user.type(within(form).getByLabelText("Scrap (kg)"), "2.5");
    await user.type(within(form).getByLabelText("Motivo del scrap"), "Arranque");
    await user.click(within(form).getByRole("button", { name: "Guardar bobina" }));
    expect(reg.pieza).toHaveBeenCalledWith(1, expect.objectContaining({
      peso_bruto: "51.700", peso_cono: "1.700", peso_forro: "0.000", scrap_kg: "2.50", scrap_motivo: "Arranque", operadores: "Ana",
      hora_inicio: "09:00", hora_fin: null, conforme: true,
    }));
    await waitFor(() => expect(screen.getByLabelText("Peso bruto (kg)")).toHaveValue(""));
  });

  it("no envía un neto negativo ni un no conforme sin defecto", async () => {
    const user = userEvent.setup();
    abrir(hoja(operacion()));
    const bruto = await screen.findByLabelText("Peso bruto (kg)");
    await user.type(bruto, "1");
    await user.click(screen.getByRole("button", { name: "Guardar bobina" }));
    expect(screen.getByRole("alert")).toHaveTextContent("mayor que conos y forros");
    await user.type(bruto, "0");
    await user.click(screen.getByLabelText("No conforme"));
    await user.click(screen.getByRole("button", { name: "Guardar bobina" }));
    expect(screen.getByRole("alert")).toHaveTextContent("Indica el defecto");
    expect(reg.pieza).not.toHaveBeenCalled();
  });

  it("en Flexografía propone el peso de la bobina y guarda las cámaras", async () => {
    const user = userEvent.setup();
    const camara = { camara: 1, color: "Azul", lpi_bcm: "", viscosidad: "", tinta_tipo: "", tinta_estado: "", tinta_inicial: null, tinta_final: null, solvente_tipo: "", solvente_inicial: null, solvente_final: null, tesa_metros: null, raclas_metros: null, obturadores: null, otros: "", guardada: false };
    abrir(hoja(operacion({ clave: "flexografia", etapa: "Flexografía" }), { bobinas_disponibles: [{ bobina: "4", peso: "31.80", usada: false }], insumos: [camara] }));
    await user.type(await screen.findByLabelText("N.º de bobina"), "4");
    expect(screen.getByLabelText("Peso de bobina (kg)")).toHaveValue("31,8");
    await user.type(screen.getByLabelText("Metros"), "1.700");
    await user.type(screen.getByLabelText("Peso bruto (kg)"), "30");
    await user.click(screen.getByRole("button", { name: "Guardar bobina" }));
    expect(reg.pieza).toHaveBeenCalledWith(1, expect.objectContaining({ bobina_entrada: "4", peso_entrada: "31.800", metros: "1700.00" }));
    await user.click(screen.getByRole("button", { name: "Completar" }));
    await user.type(screen.getByLabelText("Tinta inicial (kg)"), "7");
    await user.type(screen.getByLabelText("Tinta final (kg)"), "0");
    await user.click(screen.getByRole("button", { name: "Guardar cámara" }));
    expect(reg.insumo).toHaveBeenCalledWith(1, expect.objectContaining({ camara: 1, color: "Azul", tinta_inicial: "7.000", tinta_final: "0.000", obturadores: null }));
    expect(screen.queryByText(/velocidad/i)).not.toBeInTheDocument();
  });

  it("en Confección registra bobinas y paquetes por separado", async () => {
    const user = userEvent.setup();
    abrir(hoja(operacion({ clave: "confeccion", etapa: "Confección" })));
    const bobina = await screen.findByRole("form", { name: "Registrar bobina confeccionada" });
    await user.type(within(bobina).getByLabelText("N.º de bobina"), "14");
    await user.type(within(bobina).getByLabelText("Bolsas confeccionadas"), "1.100");
    await user.click(within(bobina).getByRole("button", { name: "Guardar bobina" }));
    expect(reg.bobina).toHaveBeenCalledWith(1, expect.objectContaining({ bobina: "14", peso: null, unidades: 1100 }));
    const paquete = screen.getByRole("form", { name: "Registrar paquete" });
    await user.type(within(paquete).getByLabelText("Peso neto (kg)"), "20,8");
    await user.click(within(paquete).getByRole("button", { name: "Guardar paquete" }));
    expect(within(paquete).getByRole("alert")).toHaveTextContent("cuántas bolsas");
    await user.type(within(paquete).getByLabelText("Bolsas por paquete"), "500");
    await user.click(within(paquete).getByRole("button", { name: "Guardar paquete" }));
    expect(reg.pieza).toHaveBeenCalledWith(1, expect.objectContaining({ unidades: 500, peso_bruto: "20.800" }));
  });

  it("en Refilado corta una bobina en varias y calcula el scrap", async () => {
    const user = userEvent.setup();
    abrir(hoja(operacion({ clave: "refilado", etapa: "Refilado" }), { bobinas_disponibles: [{ bobina: "4", peso: "50.00", usada: false }] }));
    const form = await screen.findByRole("form", { name: "Registrar corte" });
    await user.type(within(form).getByLabelText("N.º de bobina"), "4");
    await user.type(within(form).getByLabelText("Peso bruto (kg)"), "26,7");
    expect(within(form).getByLabelText("Scrap calculado")).toHaveTextContent("25,00 kg");
    await user.click(within(form).getByRole("button", { name: "+ Otra bobina que sale" }));
    const segunda = within(form).getByRole("group", { name: "Bobina 2 que sale" });
    expect(within(segunda).getByLabelText("Conos (kg)")).toHaveValue("1,7");
    await user.type(within(segunda).getByLabelText("Peso bruto (kg)"), "36");
    await user.click(within(form).getByRole("button", { name: "Guardar corte" }));
    expect(within(form).getByRole("alert")).toHaveTextContent("9,30 kg más que la que entró");
    expect(reg.corte).not.toHaveBeenCalled();
    await user.clear(within(segunda).getByLabelText("Peso bruto (kg)"));
    await user.type(within(segunda).getByLabelText("Peso bruto (kg)"), "25,2");
    expect(within(form).getByLabelText("Scrap calculado")).toHaveTextContent("1,50 kg");
    await user.type(within(form).getByLabelText("Motivo del scrap"), "Orillas");
    await user.click(within(form).getByRole("button", { name: "Guardar corte" }));
    const enviado = reg.corte.mock.calls[0][1];
    expect(enviado).toMatchObject({ bobina: "4", peso: "50.000", scrap_motivo: "Orillas", salidas: [{ peso_bruto: "26.700", conforme: true }, { peso_bruto: "25.200" }] });
    expect(enviado).not.toHaveProperty("scrap_kg");
  });

  it("anula un corte completo", async () => {
    const user = userEvent.setup();
    abrir(hoja(operacion({ clave: "refilado", etapa: "Refilado" }), {
      cortes: [{ ...pieza(), id: 7, bobina: "4", peso: "50.000", scrap_kg: "1.50", piezas: [pieza({ id: 1, peso_neto: "25.00" }), pieza({ id: 2, numero: 2, peso_neto: "23.50" })] }],
    }));
    expect(await screen.findByText("23,50 kg")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Anular" }));
    await user.type(screen.getByLabelText("Motivo"), "Mal pesada");
    await user.click(screen.getByRole("button", { name: "Confirmar anulación" }));
    expect(reg.anular).toHaveBeenCalledWith(1, "cortes", 7, "Mal pesada");
  });

  it("anula con motivo y, detenida, solo deja reanudar", async () => {
    const user = userEvent.setup();
    abrir(hoja(operacion({ detenida: true, registros: 1 }), {
      piezas: [pieza()], paradas: [{ id: 1, motivo: "Cambio de malla", inicio: "2026-01-05T14:00:00Z", fin: null, minutos: null, usuario: "ana" }],
    }));
    expect(await screen.findByText(/Máquina detenida desde las 10:00: Cambio de malla/)).toBeInTheDocument();
    expect(screen.queryByRole("form", { name: "Registrar bobina" })).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Anular" }));
    await user.type(screen.getByLabelText("Motivo"), "Mal pesada");
    await user.click(screen.getByRole("button", { name: "Confirmar anulación" }));
    expect(reg.anular).toHaveBeenCalledWith(1, "piezas", 9, "Mal pesada");
    await user.click(screen.getByRole("button", { name: "Reanudar máquina" }));
    expect(reg.reanudar).toHaveBeenCalledWith(1);
  });

  it("muestra la mezcla que queda y bloquea el inicio si falta", async () => {
    abrir(hoja(operacion({ estado: "pendiente", paso: "iniciar", mezcla: { disponible: "0.00", en_transito: "0.00", impide_iniciar: "El ID no tiene mezcla recibida." } })));
    expect(await screen.findByText(/El ID no tiene mezcla recibida/)).toBeInTheDocument();
    expect(screen.getByText("Mezcla sin usar")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Iniciar Extrusión" })).toBeDisabled();
  });

  it("permite trabajar en otra máquina antes de iniciar", async () => {
    const user = userEvent.setup();
    abrir(hoja(operacion({
      estado: "pendiente", paso: "iniciar", maquina_programada: maquina(12, "EXT-02"),
      alternativas: [{ ...maquina(11, "EXT-01"), recomendada: true }, { ...maquina(12, "EXT-02"), recomendada: false }],
    })));
    expect(await screen.findByText(/El cronograma lo tiene en EXT-02/)).toBeInTheDocument();
    await user.selectOptions(screen.getByLabelText("Máquina en la que se trabajará"), "12");
    expect(eje.cambiarMaquina).toHaveBeenCalledWith(1, 12);
    await waitFor(() => expect(screen.getByRole("button", { name: "Iniciar Extrusión" })).toBeEnabled());
    await user.click(screen.getByRole("button", { name: "Iniciar Extrusión" }));
    expect(eje.iniciar).toHaveBeenCalledWith(1);
  });
});

describe("registro.model", () => {
  it("lee pesos con el punto como decimal", () => {
    expect([leerPeso("1.700"), leerPeso("1,7"), leerPeso(""), leerPeso("x")]).toEqual([1.7, 1.7, 0, null]);
  });

  it("lista solo etapas del área por hacer, con las que están en marcha primero", () => {
    const ids = [
      id([operacion({ id: 1, paso: "iniciar" }), operacion({ id: 2, clave: "confeccion", paso: "esperar" })]),
      id([operacion({ id: 3 })]), id([operacion({ id: 4, paso: "calidad" })]), id([operacion({ id: 5, paso: "iniciar" })], { paso: "aprobar" }),
    ];
    expect(trabajosDe(ids, "extrusion").map(t => t.etapa.id)).toEqual([3, 1]);
    expect(trabajosDe(ids, "flexografia")).toEqual([]);
  });
});
