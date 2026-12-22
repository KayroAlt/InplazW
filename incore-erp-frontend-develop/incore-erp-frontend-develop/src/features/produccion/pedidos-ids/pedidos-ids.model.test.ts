import { describe, expect, it } from "vitest";

import { carteraFixture } from "./__fixtures__/cartera.fixture";
import {
  coincideBusqueda,
  estadoPedido,
  filasIds,
  filtrarCartera,
  fmt,
  estadoId,
  importeId,
  medidaProducto,
  rangoEntrega,
  resumenPorEstado,
  resumenPorRiesgo,
  riesgoPedido,
  textoDias,
} from "./pedidos-ids.model";

const [p1, p2, p3, p4, p5, p6] = carteraFixture;

describe("formato boliviano", () => {
  it("agrupa miles con punto y usa coma decimal", () => {
    expect(fmt(1200)).toBe("1.200,00");
    expect(fmt("17320", 3)).toBe("17.320,000");
    expect(fmt(48000, 0)).toBe("48.000");
    expect(fmt(-1234.5)).toBe("-1.234,50");
  });

  it("muestra guion cuando no hay dato", () => {
    expect(fmt(null)).toBe("—");
    expect(fmt("")).toBe("—");
  });
});

describe("estado y riesgo", () => {
  it("deriva el estado de los indicadores del backend", () => {
    expect(estadoPedido(p1)).toBe("en_curso");
    expect(estadoPedido(p2)).toBe("pendiente");
    expect(estadoPedido(p5)).toBe("finalizado");
  });

  it("prioriza atraso > crítico > riesgo > sin fecha > en plazo", () => {
    expect(riesgoPedido(p3)).toBe("late");
    expect(riesgoPedido(p2)).toBe("red");
    expect(riesgoPedido(p1)).toBe("yellow");
    expect(riesgoPedido(p4)).toBe("green");
    expect(riesgoPedido(p6)).toBe("none");
    expect(riesgoPedido(p5)).toBe("closed");
  });

  it("describe los días como en el prototipo", () => {
    expect(textoDias(p1)).toBe("0 d · vence hoy");
    expect(textoDias(p2)).toBe("1 d restantes");
    expect(textoDias(p3)).toBe("3 d de atraso");
    expect(textoDias(p6)).toBe("Sin fecha");
    expect(textoDias(p5)).toBe("");
  });
});

describe("rango de entrega", () => {
  const lunes21 = new Date(2026, 11, 21);
  it("calcula hoy, semana (lunes a domingo), mes y próximos 7 días", () => {
    expect(rangoEntrega("hoy", lunes21)).toEqual({ desde: "2026-12-21", hasta: "2026-12-21" });
    expect(rangoEntrega("semana", new Date(2026, 11, 24))).toEqual({ desde: "2026-12-21", hasta: "2026-12-27" });
    expect(rangoEntrega("mes", lunes21)).toEqual({ desde: "2026-12-01", hasta: "2026-12-31" });
    expect(rangoEntrega("proximos7", lunes21)).toEqual({ desde: "2026-12-21", hasta: "2026-12-28" });
    expect(rangoEntrega("todos", lunes21)).toEqual({});
  });

  it("respeta el rango manual", () => {
    expect(rangoEntrega("rango", lunes21, { desde: "2026-12-01", hasta: "" })).toEqual({ desde: "2026-12-01", hasta: undefined });
  });
});

describe("filtros", () => {
  const base = { estado: "todos" as const, riesgo: "" as const, busqueda: "", mostrarFinalizados: true };

  it("oculta finalizados salvo que se pidan explícitamente", () => {
    expect(filtrarCartera(carteraFixture, { ...base, mostrarFinalizados: false }).map(p => p.id)).not.toContain(5);
    expect(filtrarCartera(carteraFixture, { ...base, estado: "finalizado", mostrarFinalizados: false }).map(p => p.id)).toEqual([5]);
  });

  it("filtra por estado y por riesgo", () => {
    expect(filtrarCartera(carteraFixture, { ...base, estado: "atrasado" }).map(p => p.id)).toEqual([3]);
    expect(filtrarCartera(carteraFixture, { ...base, estado: "pendiente" }).map(p => p.id)).toEqual([2, 4, 6]);
    expect(filtrarCartera(carteraFixture, { ...base, riesgo: "red" }).map(p => p.id)).toEqual([2]);
  });

  it("busca por pedido, cliente, producto o ID sin importar tildes", () => {
    expect(coincideBusqueda(p1, "id-101")).toBe(true);
    expect(coincideBusqueda(p2, "andina")).toBe(true);
    expect(coincideBusqueda(p1, "generica")).toBe(true);
    expect(coincideBusqueda(p1, "andina")).toBe(false);
  });
});

describe("indicadores", () => {
  it("resume pedidos, IDs, kg e importe por estado", () => {
    const r = resumenPorEstado(carteraFixture);
    expect(r.todos.pedidos).toBe(6);
    expect(r.en_curso.pedidos).toBe(2);
    expect(r.finalizado.ids).toBe(1);
    expect(r.atrasado.kg).toBe(900);
    expect(r.todos.importeParcial).toBe(true);
    expect(r.todos.kgParcial).toBe(true);
    expect(r.en_curso.importe).toBe(400 * 36 + 900 * 36);
  });

  it("resume por riesgo", () => {
    const r = resumenPorRiesgo(carteraFixture);
    expect(r.late.pedidos).toBe(1);
    expect(r.red.pedidos).toBe(1);
    expect(r.yellow.pedidos).toBe(1);
    expect(r.green.pedidos).toBe(1);
  });
});

describe("productos e IDs", () => {
  it("genera una fila por ID y una fila «Sin ID» para productos sin IDs", () => {
    expect(filasIds(p1).map(f => f.id?.numero)).toEqual(["ID-100", "ID-101", "ID-102"]);
    expect(filasIds(p4)).toHaveLength(1);
    expect(filasIds(p4)[0].id).toBeNull();
  });

  it("prorratea el importe del producto según la cantidad del ID", () => {
    const prod = p3.productos[0];
    expect(importeId(prod, prod.ids[0])).toBeCloseTo((900 * 36 * 600) / 900);
  });

  it("arma la medida como ancho × largo × micras · MATERIAL", () => {
    expect(medidaProducto(p1.productos[0])).toBe("40 × 60 × 35 µ · BD NEGRO C/REP");
  });

  it("no da por finalizado un ID que Almacenes no terminó de aceptar", () => {
    const base = p1.productos[0].ids[0];
    const almacenes = { ...base.fases[0], clave: "almacenes", nombre: "Almacenes" };
    const con = (estado: "en_proceso" | "completada") => estadoId({ ...base, estado: "completada", avance: 90, fases: [...base.fases, { ...almacenes, estado }] }).label;
    expect([con("en_proceso"), con("completada")]).toEqual(["Por entregar", "Finalizado"]);
  });
});
