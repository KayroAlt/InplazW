import { describe, expect, it } from "vitest";

import {
  addDays,
  asignar,
  consolidadoMateriales,
  cronogramaDeSemana,
  erroresBorrador,
  fmt,
  lineasParaGuardar,
  lunesDe,
  mensajeError,
  mover,
  semanaIso,
  semanasDelMes,
  tonoEstado,
  type IdPorProgramar,
  type LineaBorrador,
} from "./programacion.model";
import type { CronogramaListado, LineaTablero } from "./programacion.types";

const pendiente = (id: number, libre: string | null): IdPorProgramar => ({
  kg: libre === null ? null : Number(libre),
  orden_produccion: { id, numero: `OT-${id}`, estado: "aprobada_jefe" },
  pedido: { id: 1, numero: "PED-1", cliente: "Cliente", fecha_entrega: null },
  producto: { detalle_id: 1, nombre: "Bolsa", medida: "40×60", material: "BD", unidad: "kg" },
  avance_id: 0,
  importe_bs: "100",
  kg_objetivo: "100",
  sin_kg_objetivo: false,
  kg_hechos_area: "0",
  kg_saldo_area: libre,
  kg_reservado_otros: "0",
  kg_libre: libre,
  en_cronograma: false,
  ruta: ["Extrusión"],
});

describe("calendario", () => {
  it("calcula lunes y semana ISO", () => {
    expect(lunesDe("2026-12-24")).toBe("2026-12-21");
    expect(lunesDe("2026-12-21")).toBe("2026-12-21");
    expect(semanaIso("2026-12-21")).toEqual({ semana: 52, anio: 2026 });
    expect(semanaIso("2026-12-28")).toEqual({ semana: 53, anio: 2026 });
    expect(semanaIso("2027-01-04")).toEqual({ semana: 1, anio: 2027 });
    expect(addDays("2026-12-28", 7)).toBe("2027-01-04");
  });

  it("arma las semanas que tocan el mes, de lunes a domingo", () => {
    const dic = semanasDelMes(2026, 11);
    expect(dic.map(s => s.semana)).toEqual([49, 50, 51, 52, 53]);
    expect(dic[0].lunes).toBe("2026-11-30");
    expect(dic[0].dias[0]).toEqual({ iso: "2026-11-30", dia: 30, delMes: false });
    expect(dic[4].domingo).toBe("2027-01-03");
  });

  it("encuentra el cronograma activo de un área en una semana", () => {
    const base = { area: { id: 1, nombre: "Extrusión" }, fecha_inicio: "2026-12-21" } as CronogramaListado;
    const lista = [{ ...base, id: 1, estado: "cancelado" }, { ...base, id: 2, estado: "publicado" }] as CronogramaListado[];
    expect(cronogramaDeSemana(lista, 1, "2026-12-21")?.id).toBe(2);
    expect(cronogramaDeSemana(lista, 2, "2026-12-21")).toBeNull();
  });

  it("asigna el color de la leyenda según el estado", () => {
    expect(tonoEstado("vigente")).toBe("pub");
    expect(tonoEstado("borrador")).toBe("draft");
    expect(tonoEstado("pendiente_cierre")).toBe("close");
    expect(tonoEstado("cerrado")).toBe("closed");
  });
});

describe("borrador", () => {
  it("asigna los kg sin programar y los suma si el ID ya está en el plan", () => {
    let b: LineaBorrador[] = asignar([], [pendiente(1, "1200.5"), pendiente(2, null)], 9);
    expect(b.map(l => [l.orden_produccion, l.equipo, l.cantidad])).toEqual([[1, 9, "1.200,5"], [2, 9, ""]]);
    b = asignar(b, [pendiente(1, "40"), pendiente(3, "10")], 8);
    expect(b.map(l => [l.orden_produccion, l.equipo, l.cantidad])).toEqual([[1, 9, "1.240,5"], [2, 9, ""], [3, 8, "10"]]);
  });

  it("mueve dentro de la misma máquina y ordena posiciones por máquina al guardar", () => {
    const b = asignar([], [pendiente(1, "10"), pendiente(2, "20"), pendiente(3, "30")], 5);
    b[1] = { ...b[1], equipo: 4 };
    const movido = mover(b, "3", -1);
    expect(movido.map(l => l.orden_produccion)).toEqual([3, 2, 1]);
    const guardar = lineasParaGuardar(movido, [{ id: 4, codigo: "EXT-01", nombre: "", estado: "" }, { id: 5, codigo: "EXT-02", nombre: "", estado: "" }]);
    expect(guardar.map(l => [l.orden_produccion, l.equipo, l.posicion])).toEqual([[2, 4, 1], [3, 5, 2], [1, 5, 3]]);
    expect(lineasParaGuardar([{ ...b[0], cantidad: "1.200,5" }], [])[0].cantidad_programada).toBe("1200.50");
  });

  it("valida kg mayores que cero", () => {
    const b = asignar([], [pendiente(1, "0")], 1);
    expect(erroresBorrador(b)).toContain("OT-1");
    expect(erroresBorrador([{ ...b[0], cantidad: "12,5" }])).toBeNull();
  });
});

describe("consolidado y formato", () => {
  it("agrupa por material", () => {
    const linea = (id: number, material: string, plan: string): LineaTablero => ({
      ...pendiente(id, "0"),
      producto: { detalle_id: 1, nombre: "Bolsa", medida: "", material, unidad: "kg" },
      linea_id: id, posicion: id, fecha_programada: null, equipo: null, kg_plan: plan, kg_procesados: "10", kg_conformes: "10",
      kg_saldo: "0", avance_plan: null, observaciones: "", fuera_de_cartera: false, terminado: false, avance_id: 50,
    });
    const filas = consolidadoMateriales([linea(1, "bd negro", "100"), linea(2, "BD NEGRO", "50"), linea(3, "AD", "300")]);
    expect(filas.map(f => [f.material, f.ids, f.kgPlan])).toEqual([["AD", 1, 300], ["BD NEGRO", 2, 150]]);
  });

  it("formatea en es-BO con un decimal", () => {
    expect(fmt("16900")).toBe("16.900,0");
    expect(fmt(null)).toBe("—");
  });

  it("toma el mensaje del backend", () => {
    expect(mensajeError({ details: { detail: "Línea 1: excede" } })).toBe("Línea 1: excede");
    expect(mensajeError({ details: { lineas: [{ cantidad_programada: ["Asegúrese de que este valor sea mayor"] }] } })).toContain("mayor");
    expect(mensajeError({ message: "Elige un área." })).toBe("Elige un área.");
  });
});
