import { describe, expect, it } from "vitest";

import type { ConsumoId, Distribucion, Entrega, MateriaPrima, Mezcla, Necesidades, NecesidadId, OrdenPreparada } from "./materiales.types";
import { avanceHoy, contarEspera, queSigueMezclas, recetasPorPreparar, trabajosMezcla } from "./mezclas-hoy.model";

const orden = (id: number) => ({ id, numero: `OT-0000${id}`, estado: "" });
const id = (n: number, por_suministrar: string, extra: Partial<NecesidadId> = {}): NecesidadId => ({
  orden_produccion: orden(n), pedido: null, producto: null, maquinas: ["EXT-01"], mezcla: 7,
  kg_por_procesar: por_suministrar, kg_entregados: "0", kg_por_suministrar: por_suministrar, ...extra,
});
const necesidades = (ids: NecesidadId[], disponibles = "0", por_preparar = "0"): Necesidades => ({
  fecha: "2026-12-22", hoy: "2026-12-22", ids,
  mezclas: [{ mezcla: 7, kg_por_suministrar: "0", kg_disponibles: disponibles, kg_pendientes: "0", kg_por_preparar: por_preparar }],
});
const mezcla = {
  id: 7, nombre: "BD NEGRO", nombre_completo: "BD NEGRO R0MB5", activo: true,
  componentes: [{ materia_prima: 1, codigo: "BD-C", nombre: "BD virgen", porcentaje: "95", costo_kg: null }, { materia_prima: 2, codigo: "MB", nombre: "Masterbatch", porcentaje: "5", costo_kg: null }],
} as Mezcla;
const datos = (extra: Partial<Distribucion> = {}): Distribucion => ({
  puede_gestionar: true, puede_ver_costos: true, puede_cambiar_costos: true, puede_recibir: true, puede_devolver: true, puede_recibir_devolucion: true,
  entregas: [], devoluciones: [], consumos: [], ...extra,
});
const entrega = (n: number, kg: string) => ({ id: 30 + n, orden_produccion: orden(n), mezcla: { id: 7, codigo: "MZ", nombre: "BD NEGRO" }, kg, recepcion: null }) as unknown as Entrega;
const consumo = (n: number, kg_en_area: string, terminado: boolean) =>
  ({ orden_produccion: orden(n), mezcla: { id: 7, codigo: "MZ", nombre: "BD NEGRO" }, kg_registrado: "10", kg_en_area, terminado }) as unknown as ConsumoId;
const deHoy = (n: Necesidades, d = datos()) => trabajosMezcla(n, n, d, [mezcla]);

describe("trabajos de Extrusión", () => {
  it("reparte lo listo en el orden de los trabajos", () => {
    const [a, b, c] = deHoy(necesidades([id(1, "100"), id(2, "100"), id(3, "50")], "130"));
    expect([a.estado, a.boton, a.kg]).toEqual(["Lista para llevar", "Entregar", 100]);
    expect([b.estado, b.boton, b.kg]).toEqual(["Falta preparar", "Entregar parte", 30]);
    expect([c.estado, c.boton]).toEqual(["Falta preparar", ""]);
  });

  it("pone primero lo que se puede hacer y al final lo completo", () => {
    const n = necesidades([id(1, "0"), id(2, "80"), id(3, "50", { mezcla: null })]);
    expect(deHoy(n).map(t => [t.orden.id, t.estado])).toEqual([[3, "Sin receta"], [2, "Falta preparar"], [1, "Ya puede empezar"]]);
    expect(contarEspera(deHoy(n))).toBe(2);
  });

  it("lo de mañana se prepara, pero no se entrega todavía", () => {
    const [hoy, manana] = trabajosMezcla(necesidades([id(2, "50")], "200"), necesidades([id(1, "100"), id(2, "50")], "200"), datos(), [mezcla]);
    expect([hoy.orden.id, hoy.accion]).toEqual([2, "entregar"]);
    expect([manana.orden.id, manana.accion, manana.espera, manana.linea]).toEqual([1, null, false, "Necesita 100 kg, no es para hoy"]);
  });

  it("una entrega en camino se recibe aunque el trabajo ya no esté puesto", () => {
    const [t] = deHoy(necesidades([]), datos({ entregas: [entrega(9, "40")] }));
    expect([t.orden.id, t.accion, t.receta]).toEqual([9, "recibir", "BD NEGRO R0MB5"]);
  });

  it("propone devolver solo lo que sobra de un trabajo terminado", () => {
    const d = datos({ consumos: [consumo(1, "20", true), consumo(2, "20", false), consumo(3, "0.4", true)] });
    expect(deHoy(necesidades([]), d).map(t => [t.orden.id, t.accion, t.kg])).toEqual([[1, "devolver", 20]]);
  });

  it("no ofrece lo que el usuario no puede hacer", () => {
    const d = datos({ puede_gestionar: false, puede_recibir: false, entregas: [entrega(2, "40")] });
    expect(deHoy(necesidades([id(1, "100"), id(2, "0")], "130"), d).map(t => t.boton)).toEqual(["", ""]);
  });
});

describe("mezclas por preparar", () => {
  const carga = (n: number, estado: string) => ({ id: n, numero: n, estado, kg_previstos: "250", kg_reales: null, kg_materiales: [], alistados: [] });
  const abierta = { id: 3, estado: "parcial", fecha_programada: "2026-12-22", mezcla: { id: 7, codigo: "MZ", nombre_completo: "BD NEGRO R0MB5" }, materiales: [], preparadas: [carga(1, "finalizada"), carga(2, "pendiente"), carga(3, "anulada")] } as unknown as OrdenPreparada;
  const materias = [
    { id: 1, nombre: "BD virgen", saldo_kg: "100", comprometido_kg: "50" }, { id: 2, nombre: "Masterbatch", saldo_kg: null, comprometido_kg: "0" }, { id: 3, nombre: "Otra", saldo_kg: "0", comprometido_kg: "9" },
  ] as MateriaPrima[];

  it("sigue con la primera carga sin terminar y suma lo que aún no tiene carga", () => {
    const [r] = recetasPorPreparar(necesidades([id(1, "350")], "0", "100"), [abierta], [mezcla], materias);
    expect([r.siguiente?.posicion, r.cargas.length, r.sinCargas, r.queda]).toEqual([2, 2, 100, 350]);
    // 50 comprometidos + 95 de los 100 kg sin carga, y hay 100. Lo nunca contado y lo de otras recetas no avisan.
    expect(r.cortos).toEqual([{ nombre: "BD virgen", hay: 100, falta: 45 }]);
  });

  it("no muestra una receta sin nada pendiente", () => {
    expect(recetasPorPreparar(necesidades([id(1, "0")]), [], [mezcla], materias)).toEqual([]);
  });

  it("dice qué hacer primero: recibir, entregar, y después preparar", () => {
    const n = necesidades([id(1, "100"), id(2, "50")], "100", "50");
    const recetas = recetasPorPreparar(n, [], [mezcla], []);
    expect(queSigueMezclas(deHoy(n, datos({ entregas: [entrega(2, "40")] })), recetas, true).boton).toBe("Confirmar que llegó");
    expect(queSigueMezclas(deHoy(n), recetas, true).titulo).toBe("La mezcla de OT-00001 está lista");
    const sinListo = necesidades([id(1, "100")], "0", "100");
    expect(queSigueMezclas(deHoy(sinListo), recetasPorPreparar(sinListo, [], [mezcla], []), true).boton).toBe("Preparar 100 kg");
    expect(queSigueMezclas([], [], true).titulo).toBe("Extrusión ya tiene toda su mezcla");
  });
});

it("lo que va en camino todavía no cuenta como avance", () => {
  const n = necesidades([id(1, "0", { kg_por_procesar: "300", kg_entregados: "300" })]);
  expect(avanceHoy(n, [entrega(1, "200")])).toEqual({ tiene: 100, necesita: 300 });
});
