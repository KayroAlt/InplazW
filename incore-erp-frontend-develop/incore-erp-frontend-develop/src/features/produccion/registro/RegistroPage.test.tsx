import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen, waitFor, within } from "@testing-library/react";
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
vi.mock("../tintas/tintas.api", () => ({ useTintasEtapa: () => ({ data: { pedidos: [{ estado: "entregado" }] } }) }));

import RegistroPage from "./RegistroPage";
import { bolsasEsperadas, estadoDe, horaDeAyer, kilosDeMas, leerPeso, porMaquina, siguienteNumero, textoDesperdicio, trabajosDe } from "./registro.model";

const maquina = (id: number, codigo: string) => ({ id, codigo, nombre: codigo, estado: "operativo" });
const operacion = (extra: Partial<OperacionDetalle> = {}): OperacionDetalle => ({
  paso: "producir", motivo_cierre: "", detenida: false, mezcla: null,
  wip: { destino: "Confección", a_almacenes: false, aceptado: "0", por_aclarar: "0", falta_entregar: true, recibido: null, por_recibir: "0", por_procesar: null, entregado: "0", en_transito: "0", por_entregar: "0", puede_entregar: false, requiere_visto_bueno: true, de_paso: [] },
  id: 1, numero: 1, clave: "extrusion", etapa: "Extrusión", estado: "en_proceso", equipo: maquina(11, "EXT-01"), maquina_programada: null, ocupada_por: null,
  iniciada_en: "2026-01-05T12:00:00Z", finalizada_en: null, unidad_sugerida: "kg", requiere_peso: false, registros: 0, kg_producidos: "0.00",
  unidades_producidas: null, kg_merma: "0.00", calidad_final: null, reaperturas: [], resultados: [], mermas: [], alternativas: [], ...extra,
});
const id = (operaciones: OperacionDetalle[], extra: Partial<IdEjecucion> = {}): IdEjecucion => ({
  orden_produccion: { id: 5, numero: "OT-00005", estado: "en_proceso" }, pedido: { id: 2, numero: "PED-2", cliente: "Cliente", fecha_entrega: null },
  producto: { detalle_id: 3, nombre: "Bolsa", medida: "40×60", material: "pebd", unidad: "bolsa" }, avance_id: 0, importe_bs: null,
  kg_objetivo: "200.00", sin_kg_objetivo: false, fases: [], lote: null, revision_comercial: "aceptada", revision_comercial_label: "",
  paso: "producir", paso_label: "", bloqueo: null, operacion_actual: 1, operaciones, ...extra,
});
const pieza = (extra: Partial<Pieza> = {}): Pieza => ({
  id: 9, codigo: "OT-00005-1-001", numero: 1, turno: "Diurno", operadores: "Ana", hora_inicio: null, hora_fin: "2026-01-05T13:00:00Z",
  scrap_kg: null, scrap_tipo: null, scrap_motivo: "", observaciones: "", usuario: "ana", anulada: false, motivo_anulacion: "", peso_bruto: "51.700", peso_cono: "1.700",
  peso_forro: "0.000", peso_neto: "50.00", unidades: null, etiquetado: true, conforme: true, defecto: "", bobina_entrada: "", peso_entrada: null, metros: null, ...extra,
});
const hoja = (o: OperacionDetalle, extra: Partial<Hoja> = {}): Hoja => ({
  puede_gestionar: true, puede_ejecutar: true, bloqueo: null, ruta_aprobada: true, orden_produccion: { id: 5, numero: "OT-00005", estado: "en_proceso" },
  pedido: null, producto: null, kg_objetivo: "200", objetivo: "10000", fase: null, operacion: o, exige_unidades: o.clave === "confeccion",
  instrucciones: [], bobinas_disponibles: [], insumos: [],
  sugerido: { operadores: "Ana", hora_inicio: "2026-01-05T13:00:00Z", hora_inicio_bobina: null, peso_cono: "1.700", peso_forro: "", unidades: null },
  totales: { piezas: 0, kg_neto: "0", kg_no_conforme: "0", kg_scrap: "0", kg_entrada: null, kg_diferencia: null, metros: "0", unidades: 0, unidades_confeccionadas: 0 },
  piezas: [], bobinas: [], cortes: [], desperdicios: [], paradas: [], ...extra,
});

function abrir(h: Hoja) {
  eje.listar.mockResolvedValue({ puede_gestionar: true, puede_ejecutar: true, ids: [id([h.operacion])] });
  reg.hoja.mockResolvedValue(h);
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[`/produccion/registro?area=${h.operacion.clave}&etapa=${h.operacion.id}`]}><RegistroPage /></MemoryRouter>
    </QueryClientProvider>,
  );
}

describe("textoDesperdicio", () => {
  it("dice el tipo, salvo «otro»", () => {
    expect(textoDesperdicio(pieza({ scrap_kg: "2.50", scrap_tipo: "color_malo", scrap_motivo: "Arranque" }))).toBe("desperdicio 2,50 kg de color malo (Arranque)");
    expect(textoDesperdicio(pieza({ scrap_kg: "2.50", scrap_tipo: "merma_normal" }))).toBe("desperdicio 2,50 kg");
  });
});

/** Etapa que recibió 100 kg y a la que le quedan `por_procesar` por trabajar. */
const conMaterial = (clave: "flexografia" | "refilado" | "confeccion", etapa: string, por_procesar: string | null, extra: Partial<OperacionDetalle["wip"]> = {}) =>
  operacion({ clave, etapa, wip: { ...operacion().wip, recibido: "100.00", material: "100.00", por_procesar, ...extra } });

describe("kilosDeMas", () => {
  const de = (por_procesar: string | null, sumar?: number, extra = {}) => kilosDeMas({ operacion: conMaterial("flexografia", "Flexografía", por_procesar, extra) }, sumar);

  it("avisa solo al pasar de lo recibido, no al llegar justo", () => {
    expect(de("0.10", 0.1)).toBeNull();
    expect(de("0.00")).toBeNull();
    expect(de("30.00", 30.01)).toEqual({ material: 100, anotado: 100.01, demas: 0.01 });
    expect(de("-12.00")).toEqual({ material: 100, anotado: 112, demas: 12 });
  });

  it("no cuenta lo que salió sin trabajar ni opina si faltan pesos", () => {
    expect(de("-5.00", 0, { material: "60.00" })).toEqual({ material: 60, anotado: 65, demas: 5 });
    expect(de(null, 500)).toBeNull();
    expect(kilosDeMas({ operacion: operacion() }, 500)).toBeNull();
  });
});

describe("horaDeAyer", () => {
  it("avisa de una hora que todavía no llega", () => {
    expect(horaDeAyer("07:00", "", "10:00")).toBeNull();
    expect(horaDeAyer("", "10:04", "10:00")).toBeNull();
    expect(horaDeAyer("07:00", "15:00", "10:00")).toBe("Todavía no son las 15:00: se guardará como de ayer.");
    // Turno que cruza la medianoche: empezó anoche y terminó hace un rato.
    expect(horaDeAyer("22:00", "05:30", "06:00")).toBeNull();
  });
});

describe("bolsasEsperadas", () => {
  /** 100 kg son 3.774 bolsas. */
  const id = { exige_unidades: true, kg_objetivo: "100.00", objetivo: "3774.00" };

  it("avisa cuando las bolsas no van con el peso, de más o de menos", () => {
    expect(bolsasEsperadas(id, 10, 3774)).toBe(377);
    expect(bolsasEsperadas(id, 100, 377)).toBe(3774);
    expect(bolsasEsperadas(id, 10, 377)).toBeNull();
    expect(bolsasEsperadas(id, 10, 440)).toBeNull();
    expect(bolsasEsperadas(id, 10, 460)).toBe(377);
  });

  it("no opina si falta un dato o el ID se vende por kilo", () => {
    expect(bolsasEsperadas(id, 0, 3774)).toBeNull();
    expect(bolsasEsperadas({ ...id, kg_objetivo: null }, 10, 3774)).toBeNull();
    expect(bolsasEsperadas({ ...id, objetivo: "0" }, 10, 3774)).toBeNull();
    expect(bolsasEsperadas({ ...id, exige_unidades: false }, 10, 3774)).toBeNull();
    // Bolsas grandes: una más o una menos no es un error.
    expect(bolsasEsperadas({ ...id, objetivo: "100" }, 2, 3)).toBeNull();
  });
});

describe("RegistroPage", () => {
  beforeEach(() => {
    sessionStorage.clear();
    [...Object.values(eje), ...Object.values(reg)].forEach(fn => fn.mockReset().mockResolvedValue({ exito: true, mensaje: "Hecho." }));
  });

  it("pide solo el peso, propone lo demás y queda listo para la siguiente bobina", async () => {
    const user = userEvent.setup();
    reg.pieza.mockResolvedValue({ exito: true, mensaje: "Hecho.", id: 9 });
    abrir(hoja(operacion(), { piezas: [pieza()] }));
    const form = await screen.findByRole("form", { name: "Registrar bobina" });
    expect(within(form).getByRole("heading", { name: "Pesa la bobina 2" })).toBeInTheDocument();
    expect(within(form).getByText("Ana · desde las 09:00 hasta ahora")).toBeInTheDocument();
    await user.type(within(form).getByLabelText("Peso que marca la balanza"), "51,7");
    expect(within(form).getByLabelText("Peso neto")).toHaveTextContent("50,00 kg");
    await user.click(within(form).getByRole("button", { name: "+ Hubo desperdicio" }));
    // En Extrusión viene marcado el color malo; se cambia con un toque.
    expect(within(form).getByRole("button", { name: "Color malo" })).toHaveAttribute("aria-pressed", "true");
    expect(within(form).getByText(/Va a reciclaje/)).toBeInTheDocument();
    await user.click(within(form).getByRole("button", { name: "Otro" }));
    expect(within(form).queryByText(/Va a reciclaje/)).not.toBeInTheDocument();
    await user.type(within(form).getByLabelText("Desperdicio (kg)"), "2.5");
    await user.type(within(form).getByLabelText("¿Por qué?"), "Arranque");
    await user.click(within(form).getByRole("button", { name: "Guardar bobina 2" }));
    expect(reg.pieza).toHaveBeenCalledWith(1, expect.objectContaining({
      peso_bruto: "51.700", peso_cono: "1.700", peso_forro: "0.000", scrap_kg: "2.50", scrap_tipo: "merma_normal", scrap_motivo: "Arranque", operadores: "Ana",
      hora_inicio: "09:00", hora_fin: null, conforme: true,
    }));
    await waitFor(() => expect(screen.getByLabelText("Peso que marca la balanza")).toHaveValue(""));
    expect(screen.getByText("Bobina 1: 50,00 kg guardados.")).toBeInTheDocument();
  });

  it("conserva lo escrito al pasar a otro formulario o salir de la hoja, y lo borra al guardar", async () => {
    const user = userEvent.setup();
    const h = hoja(conMaterial("confeccion", "Confección", "100.00"), { exige_unidades: false });
    abrir(h);
    await user.type(await screen.findByLabelText("Peso del paquete"), "12,5");
    await user.click(screen.getByRole("button", { name: "Una bobina usada" }));
    await user.click(screen.getByRole("button", { name: "Un paquete listo" }));
    expect(screen.getByLabelText("Peso del paquete")).toHaveValue("12,5");
    cleanup();
    abrir(h);
    expect(await screen.findByLabelText("Peso del paquete")).toHaveValue("12,5");
    await user.click(screen.getByRole("button", { name: /^Guardar paquete/ }));
    await waitFor(() => expect(screen.getByLabelText("Peso del paquete")).toHaveValue(""));
    cleanup();
    abrir(h);
    expect(await screen.findByLabelText("Peso del paquete")).toHaveValue("");
  });

  it("avisa antes de guardar si se pasa de lo recibido, contando el desperdicio, y deja guardar", async () => {
    const user = userEvent.setup();
    abrir(hoja(conMaterial("flexografia", "Flexografía", "30.00"), { bobinas_disponibles: [{ bobina: "4", peso: "30.00", usada: false }] }));
    await user.click(await screen.findByRole("button", { name: /N\.º 4/ }));
    await user.type(screen.getByLabelText("Peso al salir"), "31,7");
    expect(screen.queryByText(/de más/)).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "+ Hubo desperdicio" }));
    await user.type(screen.getByLabelText("Desperdicio (kg)"), "2");
    expect(screen.getByRole("status", { name: "Se pasa de lo recibido" })).toHaveTextContent(
      "Con esto quedan 2,00 kg de más" + "Flexografía recibió 100,00 kg y quedarían anotados 102,00 kg, contando el desperdicio.");
    await user.click(screen.getByRole("button", { name: "Guardar bobina 4" }));
    expect(reg.pieza).toHaveBeenCalledTimes(1);
  });

  it("en Refilado compara la bobina que entra y en Confección el desperdicio de la bobina usada", async () => {
    const user = userEvent.setup();
    abrir(hoja(conMaterial("refilado", "Refilado", "10.00"), { bobinas_disponibles: [{ bobina: "4", peso: "20.00", usada: false }] }));
    await user.click(await screen.findByRole("button", { name: /N\.º 4/ }));
    await user.type(screen.getByLabelText("Peso que marca la balanza"), "19");
    expect(screen.getByText("Con esto quedan 10,00 kg de más")).toBeInTheDocument();
    cleanup();
    abrir(hoja(conMaterial("confeccion", "Confección", "1.00")));
    await user.click(await screen.findByRole("button", { name: "Una bobina usada" }));
    await user.click(screen.getByRole("button", { name: "+ Hubo desperdicio" }));
    await user.type(screen.getByLabelText("Desperdicio (kg)"), "3");
    expect(screen.getByText("Con esto quedan 2,00 kg de más")).toBeInTheDocument();
  });

  it("deja a la vista los kilos de más ya guardados y lo que falta recibir", async () => {
    abrir(hoja(conMaterial("confeccion", "Confección", "-12.00")));
    expect(await screen.findByRole("status", { name: "Kilos de más" })).toHaveTextContent("Confección recibió 100,00 kg y lleva anotados 112,00 kg, contando el desperdicio. Revisa si algún peso");
    cleanup();
    abrir(hoja(conMaterial("confeccion", "Confección", "-12.00", { por_recibir: "30.00", material: "60.00" })));
    expect(await screen.findByRole("status", { name: "Kilos de más" })).toHaveTextContent("se quedó con 60,00 kg y lleva anotados 72,00 kg, contando el desperdicio. Hay 30,00 kg en camino");
    expect(screen.getByRole("link", { name: "confirma si ya llegaron" })).toHaveAttribute("href", "/produccion/wip");
  });

  it("en la primera bobina pide operador, cono y forro, y «Cambiar» los vuelve a abrir", async () => {
    const user = userEvent.setup();
    const h = hoja(operacion());
    abrir({ ...h, sugerido: { ...h.sugerido, operadores: "", peso_cono: "" } });
    await user.type(await screen.findByLabelText("Peso que marca la balanza"), "20");
    await user.type(screen.getByLabelText("Peso del cono (kg)"), "1,5");
    await user.type(screen.getByLabelText("Peso del forro (kg)"), "0,5");
    expect(screen.getByLabelText("Peso neto")).toHaveTextContent("18,00 kg");
    await user.click(screen.getByRole("button", { name: "Guardar bobina 1" }));
    expect(screen.getByRole("alert")).toHaveTextContent("quién opera");
    await user.type(screen.getByLabelText("Operador(es)"), "Luis");
    await user.click(screen.getByRole("button", { name: "Cambiar horas o nota" }));
    await user.type(screen.getByLabelText("Nota"), "Tensión alta");
    await user.click(screen.getByRole("button", { name: "Guardar bobina 1" }));
    expect(reg.pieza).toHaveBeenCalledWith(1, expect.objectContaining({ operadores: "Luis", peso_forro: "0.500", observaciones: "Tensión alta" }));
  });

  it("no envía un neto negativo ni un defecto sin describir", async () => {
    const user = userEvent.setup();
    abrir(hoja(operacion()));
    const bruto = await screen.findByLabelText("Peso que marca la balanza");
    await user.type(bruto, "1");
    await user.click(screen.getByRole("button", { name: "Guardar bobina 1" }));
    expect(screen.getByRole("alert")).toHaveTextContent("mayor que el cono y el forro");
    await user.type(bruto, "0");
    await user.click(screen.getByRole("button", { name: "Con defecto" }));
    await user.click(screen.getByRole("button", { name: "Guardar bobina 1" }));
    expect(screen.getByRole("alert")).toHaveTextContent("qué defecto tiene");
    expect(reg.pieza).not.toHaveBeenCalled();
    await user.type(screen.getByLabelText("¿Qué defecto tiene?"), "Líneas negras");
    await user.click(screen.getByRole("button", { name: "Guardar bobina 1" }));
    expect(reg.pieza).toHaveBeenCalledWith(1, expect.objectContaining({ conforme: false, defecto: "Líneas negras" }));
  });

  it("en Flexografía se toca la bobina pesada en Extrusión y se guardan las cámaras", async () => {
    const user = userEvent.setup();
    const camara = { camara: 1, color: "Azul", lpi_bcm: "", viscosidad: "", tinta_tipo: "", tinta_estado: "", tinta_inicial: null, tinta_final: null, solvente_tipo: "", solvente_inicial: null, solvente_final: null, tesa_metros: null, raclas_metros: null, obturadores: null, otros: "", guardada: false };
    abrir(hoja(operacion({ clave: "flexografia", etapa: "Flexografía" }), { bobinas_disponibles: [{ bobina: "3", peso: "20.00", usada: true }, { bobina: "4", peso: "31.80", usada: false }], insumos: [camara] }));
    await user.type(await screen.findByLabelText("Peso al salir"), "30");
    await user.click(screen.getByRole("button", { name: "Guardar bobina" }));
    expect(screen.getByRole("alert")).toHaveTextContent("Elige la bobina");
    expect(screen.queryByRole("button", { name: /N.º 3/ })).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "N.º 4 · 31,80 kg" }));
    expect(screen.getByText("Entra con 31,8 kg")).toBeInTheDocument();
    await user.type(screen.getByLabelText("Metros impresos"), "1.700");
    await user.click(screen.getByRole("button", { name: "Guardar bobina 4" }));
    expect(reg.pieza).toHaveBeenCalledWith(1, expect.objectContaining({ bobina_entrada: "4", peso_entrada: "31.800", metros: "1700.00" }));
    await user.click(screen.getByText("1 pedido por recibir"));
    await user.click(screen.getByRole("button", { name: "Completar" }));
    await user.type(screen.getByLabelText("Tinta inicial (kg)"), "7");
    await user.type(screen.getByLabelText("Tinta final (kg)"), "0");
    await user.click(screen.getByRole("button", { name: "Guardar cámara" }));
    expect(reg.insumo).toHaveBeenCalledWith(1, expect.objectContaining({ camara: 1, color: "Azul", tinta_inicial: "7.000", tinta_final: "0.000", obturadores: null }));
  });

  it("deja escribir una bobina que no está en la lista", async () => {
    const user = userEvent.setup();
    abrir(hoja(operacion({ clave: "flexografia", etapa: "Flexografía" }), { bobinas_disponibles: [{ bobina: "4", peso: "31.80", usada: false }] }));
    await user.click(await screen.findByRole("button", { name: "Otra" }));
    await user.type(screen.getByLabelText("N.º de bobina"), "12");
    await user.type(screen.getByLabelText("Peso de bobina (kg)"), "25");
    await user.type(screen.getByLabelText("Peso al salir"), "24");
    await user.click(screen.getByRole("button", { name: "Guardar bobina 12" }));
    expect(reg.pieza).toHaveBeenCalledWith(1, expect.objectContaining({ bobina_entrada: "12", peso_entrada: "25.000" }));
  });

  it("en Confección anota un paquete listo o una bobina usada, de a uno", async () => {
    const user = userEvent.setup();
    abrir(hoja(operacion({ clave: "confeccion", etapa: "Confección" })));
    const paquete = await screen.findByRole("form", { name: "Registrar paquete" });
    expect(screen.queryByRole("form", { name: "Registrar bobina usada" })).not.toBeInTheDocument();
    await user.type(within(paquete).getByLabelText("Peso del paquete"), "20,8");
    await user.click(within(paquete).getByRole("button", { name: "Guardar paquete 1" }));
    expect(within(paquete).getByRole("alert")).toHaveTextContent("cuántas bolsas");
    await user.type(within(paquete).getByLabelText("Bolsas en el paquete"), "500");
    await user.click(within(paquete).getByRole("button", { name: "Guardar paquete 1" }));
    expect(reg.pieza).toHaveBeenCalledWith(1, expect.objectContaining({ unidades: 500, peso_bruto: "20.800", peso_cono: "0.000" }));
    await user.click(screen.getByRole("button", { name: "Una bobina usada" }));
    const bobina = screen.getByRole("form", { name: "Registrar bobina usada" });
    await user.type(within(bobina).getByLabelText("N.º de bobina"), "14");
    await user.type(within(bobina).getByLabelText("Bolsas que salieron"), "1.100");
    await user.click(within(bobina).getByRole("button", { name: "+ Hubo desperdicio" }));
    expect(within(bobina).getByRole("button", { name: "Recorte" })).toHaveAttribute("aria-pressed", "true");
    await user.type(within(bobina).getByLabelText("Desperdicio (kg)"), "1");
    await user.click(within(bobina).getByRole("button", { name: "Guardar bobina 14" }));
    expect(reg.bobina).toHaveBeenCalledWith(1, expect.objectContaining({ bobina: "14", peso: null, unidades: 1100, scrap_kg: "1.00", scrap_tipo: "recorte" }));
  });

  it("avisa si las bolsas no van con el peso, antes y después de guardar, sin bloquear", async () => {
    const user = userEvent.setup();
    abrir(hoja(operacion({ clave: "confeccion", etapa: "Confección" }), {
      kg_objetivo: "100.00", objetivo: "3774.00", piezas: [pieza({ peso_neto: "10.00", unidades: 3774 }), pieza({ id: 8, numero: 2, peso_neto: "10.00", unidades: 377 })],
    }));
    const paquete = await screen.findByRole("form", { name: "Registrar paquete" });
    expect(screen.getAllByText(/Revisa las bolsas: en 10,00 kg entran unas 377/)).toHaveLength(1);
    await user.type(within(paquete).getByLabelText("Peso del paquete"), "10");
    await user.type(within(paquete).getByLabelText("Bolsas en el paquete"), "377");
    expect(within(paquete).queryByRole("status")).not.toBeInTheDocument();
    await user.type(within(paquete).getByLabelText("Bolsas en el paquete"), "4");
    expect(within(paquete).getByRole("status")).toHaveTextContent("¿Son 3.774 bolsas?En 10,00 kg entran unas 377.");
    await user.click(within(paquete).getByRole("button", { name: "Guardar paquete 3" }));
    expect(reg.pieza).toHaveBeenCalledWith(1, expect.objectContaining({ unidades: 3774 }));
  });

  it("en Refilado corta una bobina en varias y calcula el desperdicio", async () => {
    const user = userEvent.setup();
    abrir(hoja(operacion({ clave: "refilado", etapa: "Refilado" }), { bobinas_disponibles: [{ bobina: "4", peso: "50.00", usada: false }] }));
    const form = await screen.findByRole("form", { name: "Registrar corte" });
    await user.click(within(form).getByRole("button", { name: "N.º 4 · 50,00 kg" }));
    await user.type(within(form).getByLabelText("Peso que marca la balanza"), "26,7");
    expect(within(form).getByLabelText("Desperdicio calculado")).toHaveTextContent("25,00 kg");
    await user.click(within(form).getByRole("button", { name: "+ Salió otra bobina" }));
    const segunda = within(form).getByRole("group", { name: "Bobina 2 que salió" });
    expect(within(segunda).getByText(/cono \(1,7 kg\)/)).toBeInTheDocument();
    const peso = within(segunda).getByLabelText("Peso que marca la balanza");
    await user.type(peso, "36");
    await user.click(within(form).getByRole("button", { name: "Guardar corte" }));
    expect(within(form).getByRole("alert")).toHaveTextContent("9,30 kg más que la que entró");
    expect(reg.corte).not.toHaveBeenCalled();
    await user.clear(peso);
    await user.type(peso, "25,2");
    expect(within(form).getByLabelText("Desperdicio calculado")).toHaveTextContent("1,50 kg");
    await user.type(within(form).getByLabelText("¿Por qué?"), "Orillas");
    await user.click(within(form).getByRole("button", { name: "Guardar corte" }));
    const enviado = reg.corte.mock.calls[0][1];
    expect(enviado).toMatchObject({ bobina: "4", peso: "50.000", scrap_tipo: "recorte", scrap_motivo: "Orillas", salidas: [{ peso_bruto: "26.700", conforme: true }, { peso_bruto: "25.200" }] });
    expect(enviado).not.toHaveProperty("scrap_kg");
    expect(enviado.salidas[0]).not.toHaveProperty("abierta");
  });

  it("anula un corte completo", async () => {
    const user = userEvent.setup();
    abrir(hoja(operacion({ clave: "refilado", etapa: "Refilado" }), {
      cortes: [{ ...pieza(), id: 7, bobina: "4", peso: "50.000", scrap_kg: "1.50", piezas: [pieza({ id: 1, peso_neto: "25.00" }), pieza({ id: 2, numero: 2, peso_neto: "23.50" })] }],
    }));
    expect(await screen.findByText(/sale N.º 2: 23,50 kg/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Anular Bobina 4" }));
    expect(screen.getByRole("button", { name: "Confirmar anulación" })).toBeDisabled();
    await user.click(screen.getByRole("button", { name: "Peso mal anotado" }));
    expect(reg.anular).not.toHaveBeenCalled();
    await user.click(screen.getByRole("button", { name: "Confirmar anulación" }));
    expect(reg.anular).toHaveBeenCalledWith(1, "cortes", 7, "Peso mal anotado");
  });

  it("con la máquina parada solo deja anular y volver a arrancar", async () => {
    const user = userEvent.setup();
    abrir(hoja(operacion({ detenida: true, registros: 1 }), {
      piezas: [pieza()], paradas: [{ id: 1, motivo: "Cambio de malla", inicio: "2026-01-05T14:00:00Z", fin: null, minutos: null, usuario: "ana" }],
    }));
    expect(await screen.findByText(/Cambio de malla, desde las 10:00/)).toBeInTheDocument();
    expect(screen.queryByRole("form", { name: "Registrar bobina" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Terminar trabajo" })).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Anular Bobina 1" }));
    await user.click(screen.getByRole("button", { name: "Otro motivo" }));
    await user.type(screen.getByLabelText("Escribe el motivo"), "Mal pesada");
    await user.click(screen.getByRole("button", { name: "Confirmar anulación" }));
    expect(reg.anular).toHaveBeenCalledWith(1, "piezas", 9, "Mal pesada");
    // Dos botones: el de la tarjeta de la lista y el de la hoja.
    await user.click(within(screen.getByRole("region", { name: "Máquina parada" })).getByRole("button", { name: "Volver a arrancar" }));
    expect(reg.reanudar).toHaveBeenCalledWith(1);
  });

  it("para la máquina con un toque y pide confirmar antes de terminar", async () => {
    const user = userEvent.setup();
    abrir(hoja(operacion({ registros: 1 }), { fase: { etapa: "Extrusión", objetivo_kg: "200", hecho_kg: "50", pendiente_kg: "150", avance: 25, estado: "" } }));
    await user.click(await screen.findByRole("button", { name: "Parar la máquina" }));
    await user.click(screen.getByRole("button", { name: "Corte de luz" }));
    expect(reg.detener).toHaveBeenCalledWith(1, "Corte de luz");
    await user.click(await screen.findByRole("button", { name: "Terminar trabajo" }));
    expect(screen.getByRole("heading", { name: "Faltan 150,00 kg. ¿Por qué terminas antes?" })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Se acabó el material" }));
    expect(eje.finalizar).not.toHaveBeenCalled();
    await user.click(screen.getByRole("button", { name: "Terminar trabajo" }));
    expect(eje.finalizar).toHaveBeenCalledWith(1, "Se acabó el material");
  });

  it("anota desperdicio que no es de una bobina", async () => {
    const user = userEvent.setup();
    abrir(hoja(operacion()));
    expect(await screen.findByRole("button", { name: "Terminar trabajo" })).toBeDisabled();
    await user.click(screen.getByRole("button", { name: "Anotar desperdicio aparte" }));
    const form = screen.getByRole("form", { name: "Registrar desperdicio" });
    await user.type(within(form).getByLabelText("Cantidad (kg)"), "3");
    await user.click(within(form).getByRole("button"));
    expect(eje.registrarMerma).toHaveBeenCalledWith(1, expect.objectContaining({ cantidad: "3.00", clasificacion: "color_malo" }));
  });

  it("avisa si el desperdicio aparte se pasa y no deja repetir lo que ya tiene defecto", async () => {
    const user = userEvent.setup();
    const h = hoja(conMaterial("confeccion", "Confección", "10.00"));
    abrir({ ...h, totales: { ...h.totales, kg_no_conforme: "20.00" } });
    await user.click(await screen.findByRole("button", { name: "Anotar desperdicio aparte" }));
    const form = screen.getByRole("form", { name: "Registrar desperdicio" });
    await user.type(within(form).getByLabelText("Cantidad (kg)"), "15");
    expect(within(form).getByRole("status")).toHaveTextContent("Con esto quedan 5,00 kg de más");
    await user.selectOptions(within(form).getByLabelText("Clasificación"), "producto_no_conforme");
    expect(within(form).queryByRole("status")).not.toBeInTheDocument();
    expect(within(form).getByText(/Ya hay 20,00 kg marcados «Con defecto»/)).toBeInTheDocument();
  });

  it("al terminar deja anotar lo que sobró, sin pasarse", async () => {
    const user = userEvent.setup();
    abrir(hoja({ ...conMaterial("confeccion", "Confección", "9.00"), estado: "completada", paso: "calidad" }));
    await user.click(await screen.findByRole("button", { name: "Anotar lo que sobró como desperdicio" }));
    const cantidad = screen.getByLabelText("Cantidad (kg)");
    expect(cantidad).toHaveValue("9");
    await user.clear(cantidad);
    await user.type(cantidad, "10");
    await user.click(screen.getByRole("button", { name: "Guardar desperdicio" }));
    expect(screen.getByRole("alert")).toHaveTextContent("Solo sobran 9,00 kg.");
    await user.clear(cantidad);
    await user.type(cantidad, "9");
    await user.click(screen.getByRole("button", { name: "Guardar desperdicio" }));
    expect(eje.registrarMerma).toHaveBeenCalledWith(1, expect.objectContaining({ cantidad: "9.00", unidad_medida: "kg", clasificacion: "recorte" }));
  });

  it("dice cómo se guarda un peso con punto de miles y qué renglón fue el último que vio", async () => {
    const user = userEvent.setup();
    abrir(hoja(operacion(), { piezas: [pieza()] }));
    await user.type(await screen.findByLabelText("Peso que marca la balanza"), "1.850");
    expect(screen.getByText("Se guarda como 1,85 kg. Si son 1.850, escríbelo sin punto.")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Guardar bobina 2" }));
    expect(reg.pieza).toHaveBeenCalledWith(1, expect.objectContaining({ peso_bruto: "1.850", visto: 9 }));
  });

  it("lista el desperdicio aparte y lo anula con un motivo", async () => {
    const user = userEvent.setup();
    const fila = { clasificacion: "Color malo", unidad: "kg", fecha: "2026-01-05T14:00:00Z", usuario: "Ana" };
    abrir(hoja(operacion(), { desperdicios: [
      { ...fila, id: 4, cantidad: "140.00", observaciones: "Arranque", anulado: false, se_anula: true },
      { ...fila, id: 3, cantidad: "0.00", observaciones: "Eran 9,00 kg. Lo anuló Ana: Se anotó dos veces", anulado: true, se_anula: false },
    ] }));
    const lista = await screen.findByRole("list", { name: "Desperdicio anotado aparte" });
    expect(within(lista).getByText(/Anulado. Eran 9,00 kg/)).toBeInTheDocument();
    expect(within(lista).getAllByRole("button")).toHaveLength(1);
    await user.click(within(lista).getByRole("button", { name: "Anular Color malo de 140,00 kg" }));
    await user.click(screen.getByRole("button", { name: "Peso mal anotado" }));
    await user.click(screen.getByRole("button", { name: "Confirmar anulación" }));
    expect(reg.anular).toHaveBeenCalledWith(1, "desperdicios", 4, "Peso mal anotado");
  });

  it("dice qué falta para iniciar y lleva a resolverlo", async () => {
    abrir(hoja(operacion({ estado: "pendiente", paso: "iniciar", mezcla: { disponible: "0.00", en_transito: "0.00", impide_iniciar: "El ID no tiene mezcla recibida." } })));
    expect(await screen.findByRole("heading", { name: "Falta una cosa para iniciar" })).toBeInTheDocument();
    expect(screen.getByText("El ID no tiene mezcla recibida.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Ir a recibir la mezcla" })).toHaveAttribute("href", "/produccion/materiales?vista=distribucion");
    expect(screen.getByRole("button", { name: "Iniciar en EXT-01" })).toBeDisabled();
  });

  it("no deja iniciar mientras el material viene en camino", async () => {
    const o = operacion({ clave: "confeccion", etapa: "Confección", estado: "pendiente", paso: "recibir" });
    abrir(hoja({ ...o, wip: { ...o.wip, por_recibir: "40" } }));
    expect(await screen.findByText(/Vienen 40,00 kg en camino/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Ir a recibir el material" })).toHaveAttribute("href", "/produccion/wip");
    expect(screen.getByRole("button", { name: "Iniciar en EXT-01" })).toBeDisabled();
  });

  it("no deja iniciar mientras la máquina hace otro trabajo", async () => {
    abrir(hoja(operacion({ estado: "pendiente", paso: "iniciar", ocupada_por: "OT-00006" })));
    expect(await screen.findByText(/EXT-01 está haciendo OT-00006/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Iniciar en EXT-01" })).toBeDisabled();
  });

  it("permite trabajar en otra máquina antes de iniciar", async () => {
    const user = userEvent.setup();
    abrir(hoja(operacion({
      estado: "pendiente", paso: "iniciar", maquina_programada: maquina(12, "EXT-02"),
      alternativas: [{ ...maquina(11, "EXT-01"), recomendada: true, ocupada_por: null }, { ...maquina(12, "EXT-02"), recomendada: false, ocupada_por: null }],
    })));
    expect(await screen.findByText(/En el Plan semanal está en EXT-02/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Cambiar máquina" }));
    await user.selectOptions(screen.getByLabelText("Máquina en la que se trabajará"), "12");
    expect(eje.cambiarMaquina).toHaveBeenCalledWith(1, 12);
    await waitFor(() => expect(screen.getByRole("button", { name: "Iniciar en EXT-01" })).toBeEnabled());
    await user.click(screen.getByRole("button", { name: "Iniciar en EXT-01" }));
    expect(eje.iniciar).toHaveBeenCalledWith(1);
  });
});

describe("lista de máquinas", () => {
  const trabajo = (n: number, extra: Partial<OperacionDetalle> = {}) => id(
    [operacion({ id: n, equipo: maquina(n, `EXT-${String(n).padStart(2, "0")}`), ...extra })],
    { orden_produccion: { id: n, numero: `OT-${n}`, estado: "en_proceso" } },
  );
  const muchas = [
    ...Array.from({ length: 22 }, (_, i) => trabajo(i + 1)),
    trabajo(30, { equipo: maquina(5, "EXT-05"), paso: "iniciar" }),
    trabajo(31, { paso: "esperar" }),
  ];
  const lista = () => screen.findByRole("group", { name: "Máquinas de Extrusión" });

  function abrirMuchas(ruta = "/produccion/registro") {
    eje.listar.mockResolvedValue({ puede_gestionar: true, puede_ejecutar: true, ids: muchas });
    reg.hoja.mockImplementation((etapa: number) => {
      const suyo = muchas.find(x => x.operaciones[0].id === etapa)!;
      return Promise.resolve({ ...hoja(suyo.operaciones[0] as OperacionDetalle), orden_produccion: suyo.orden_produccion });
    });
    render(
      <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
        <MemoryRouter initialEntries={[ruta]}><RegistroPage /></MemoryRouter>
      </QueryClientProvider>,
    );
  }

  beforeEach(() => {
    localStorage.clear();
    sessionStorage.clear();
    [...Object.values(eje), ...Object.values(reg)].forEach(fn => fn.mockReset());
  });

  it("muestra un renglón por máquina, despliega la que tiene varios trabajos y pliega las que esperan", async () => {
    const user = userEvent.setup();
    abrirMuchas();
    const grupo = within(await lista());
    expect(grupo.getAllByRole("button", { name: /^EXT-/ })).toHaveLength(22);
    expect(grupo.queryByRole("button", { name: /EXT-31/ })).not.toBeInTheDocument();
    await user.click(grupo.getByRole("button", { name: /^EXT-05/ }));
    await user.click(grupo.getByRole("button", { name: /^OT-30/ }));
    expect(await screen.findByRole("heading", { name: /OT-30/ })).toBeInTheDocument();
    await user.click(grupo.getByRole("button", { name: /Todavía no pueden trabajar \(1\)/ }));
    expect(grupo.getByRole("button", { name: /^EXT-31/ })).toBeInTheDocument();
  });

  it("busca por máquina o por ID, también entre las que esperan", async () => {
    const user = userEvent.setup();
    abrirMuchas();
    const grupo = within(await lista());
    const buscar = grupo.getByRole("searchbox");
    await user.type(buscar, "ext-31");
    expect(grupo.getAllByRole("button")).toHaveLength(1);
    await user.clear(buscar);
    await user.type(buscar, "OT-30");
    await user.click(grupo.getByRole("button", { name: /^EXT-05/ }));
    expect(await screen.findByRole("heading", { name: /OT-30/ })).toBeInTheDocument();
    await user.type(buscar, "zzz");
    expect(grupo.getByText(/Ninguna máquina ni ID coincide/)).toBeInTheDocument();
  });

  it("recuerda la última máquina: la próxima vez sale primera y con su hoja", async () => {
    const user = userEvent.setup();
    abrirMuchas();
    await user.click(within(await lista()).getByRole("button", { name: /^EXT-17/ }));
    expect(within(await lista()).queryByText("Mi máquina")).not.toBeInTheDocument();
    cleanup();
    abrirMuchas();
    const grupo = within(await lista());
    expect(grupo.getByText("Mi máquina")).toBeInTheDocument();
    expect(grupo.getAllByRole("button")[0]).toHaveTextContent("EXT-17");
    expect(await screen.findByRole("heading", { name: /OT-17/ })).toBeInTheDocument();
  });

  it("abre aunque lo guardado en el equipo esté dañado", async () => {
    localStorage.setItem("inplaz-anotar-produccion", "{mal");
    abrirMuchas();
    expect(await lista()).toBeInTheDocument();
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

  it("dice si ya se puede trabajar y no reutiliza números", () => {
    const de = (o: Partial<OperacionDetalle>) => estadoDe({ id: id([]), etapa: operacion(o), fase: undefined }).toca;
    expect([de({}), de({ detenida: true }), de({ paso: "iniciar" }), de({ paso: "esperar" })]).toEqual([true, true, true, false]);
    expect([siguienteNumero([]), siguienteNumero([pieza({ numero: 3, anulada: true }), pieza()])]).toEqual([1, 4]);
  });

  it("junta los trabajos por máquina, en orden, y aparta las que esperan", () => {
    const de = (etapa: number, codigo: string, paso: OperacionDetalle["paso"]) => id([operacion({ id: etapa, paso, equipo: maquina(etapa, codigo) })]);
    const trabajos = trabajosDe([de(1, "EXT-10", "producir"), de(2, "EXT-2", "esperar"), de(3, "EXT-2", "iniciar"), de(4, "EXT-7", "recibir")], "extrusion");
    const { listas, esperan } = porMaquina(trabajos);
    expect(listas.map(m => [m.codigo, m.trabajos.map(t => t.etapa.id)])).toEqual([["EXT-2", [3, 2]], ["EXT-10", [1]]]);
    expect(esperan.map(m => m.codigo)).toEqual(["EXT-7"]);
    expect(porMaquina(trabajos, "ext-7").esperan).toHaveLength(1);
    expect(porMaquina(trabajos, "ext-7").listas).toHaveLength(0);
  });
});
