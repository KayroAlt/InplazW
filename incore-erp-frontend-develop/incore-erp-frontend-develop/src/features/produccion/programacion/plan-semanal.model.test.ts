import { describe, expect, it } from "vitest";

import { cabenTexto, cargaDe, cargaTexto, excede, maquinaMasLibre, porProgramar, puntosPorRevisar } from "./plan-semanal.model";
import type { LineaBorrador } from "./programacion.model";
import type { IdPendiente, MaquinaArea } from "./programacion.types";

const LUNES = "2026-12-28";
const maquina = (id: number, kg_h: Record<string, string> = { PEAD: "50.00", PEBD: "40.00" }, estado = "operativo"): MaquinaArea => ({
  id, codigo: `EXT-0${id}`, nombre: `EXT-0${id}`, estado, kg_h,
});
const pendiente = (id: number, libre: string | null, entrega: string | null = null): IdPendiente => ({
  orden_produccion: { id, numero: `OT-${id}`, estado: "aprobada_jefe" },
  pedido: { id: 1, numero: "PED-1", cliente: "Cliente", fecha_entrega: entrega && `${entrega}T12:00:00+00:00` },
  producto: { detalle_id: 1, nombre: "Bolsa", medida: "40×60", material: "PEAD", unidad: "kg" },
  avance_id: 0, importe_bs: "100", kg_objetivo: "100", sin_kg_objetivo: false, kg_hechos_area: "0", kg_saldo_area: libre,
  kg_reservado_otros: "0", kg_libre: libre, en_cronograma: false, ruta: ["Extrusión"],
});
const linea = (id: number, equipo: number, cantidad: string, extra: Partial<LineaBorrador> = {}): LineaBorrador => {
  const { pedido, producto } = pendiente(id, "0", "2026-12-30");
  return {
    key: String(id), orden_produccion: id, numero: `OT-${id}`, equipo, cantidad, fecha: null,
    info: { pedido, producto, importe_bs: null, avance_id: 0, kg_objetivo: "100" }, procesado: 0, conforme: 0, terminado: false, ...extra,
  };
};
const revisar = (lineas: LineaBorrador[], pendientes: IdPendiente[], extra = {}) => puntosPorRevisar({
  lineas, pendientes, maquinas: [maquina(1), maquina(2), maquina(3, undefined, "mantenimiento")], lunes: LUNES, reprograma: false,
  sinProgramar: porProgramar(pendientes, lineas.map(l => ({ orden_produccion: l.orden_produccion, kg: Number(l.cantidad), conforme: l.conforme }))),
  ...extra,
});

describe("sin programar", () => {
  it("descuenta lo que toma el cronograma de la pantalla y quita lo que ya está entero", () => {
    const ids = [pendiente(1, "500"), pendiente(2, "300"), pendiente(3, "80"), pendiente(4, null), pendiente(5, null)];
    const quedan = porProgramar(ids, [
      { orden_produccion: 1, kg: 400, conforme: 150 }, { orden_produccion: 2, kg: 300, conforme: 0 }, { orden_produccion: 5, kg: 10, conforme: 0 },
    ]);
    // De los 400 kg del ID 1 ya se cumplieron 150, que la API descontó de su saldo.
    expect(quedan.map(p => [p.orden_produccion.id, p.kg])).toEqual([[1, 250], [3, 80], [4, null]]);
  });
});

describe("carga de máquina", () => {
  it("mide días de 24 horas según el material de cada ID", () => {
    const c = cargaDe(maquina(1), [{ kg: 2400, material: "PEAD" }, { kg: 960, material: "pebd" }]);
    expect(c.dias).toBeCloseTo(3);
    expect(cargaTexto(c)).toBe("3,0 de 7 días");
    // Lo que cabe se cuenta con el material más lento.
    expect(cabenTexto(c)).toBe("Caben 3.840 kg más");
  });

  it("sin velocidad registrada para el material usa la más lenta, y sin ninguna muestra solo kg", () => {
    expect(cargaDe(maquina(1), [{ kg: 960, material: "PP" }]).dias).toBeCloseTo(1);
    const sin = cargaDe(maquina(1, {}), [{ kg: 960, material: "PEAD" }]);
    expect([sin.kg, sin.dias, excede(sin), cargaTexto(sin), cabenTexto(sin)]).toEqual([960, null, false, "", ""]);
  });

  it("propone la máquina operativa con menos carga", () => {
    const maquinas = [maquina(1), maquina(2), maquina(3, undefined, "mantenimiento")];
    expect(maquinaMasLibre(maquinas, [linea(1, 1, "100")])?.id).toBe(2);
    expect(maquinaMasLibre([], [])).toBeNull();
  });
});

describe("puntos por revisar", () => {
  it("bloquea kg vacíos o sobre el saldo y ofrece corregirlos", () => {
    const [falta, sobra] = revisar([linea(1, 1, ""), linea(2, 1, "120")], [pendiente(1, "90"), pendiente(2, "100")]);
    expect([falta.bloquea, falta.texto, falta.arreglo?.texto]).toEqual([true, "faltan los kg", "Usar 90 kg"]);
    expect([sobra.bloquea, sobra.texto]).toEqual([true, "120 kg supera su saldo de 100 kg"]);
    expect(sobra.arreglo && "lineas" in sobra.arreglo && sobra.arreglo.lineas[1].cantidad).toBe("100");
  });

  it("al reprogramar, lo ya cumplido en la semana cuenta dentro de los kg de la línea", () => {
    const lineas = [linea(1, 1, "100", { conforme: 40 })];
    expect(revisar(lineas, [pendiente(1, "60")])[0].bloquea).toBe(true);
    expect(revisar(lineas, [pendiente(1, "60")], { reprograma: true })).toEqual([]);
  });

  it("un ID sin saldo solo se puede quitar, uno terminado se conserva", () => {
    expect(revisar([linea(1, 1, "50")], [])[0].arreglo).toEqual({ texto: "Quitar del plan", lineas: [] });
    expect(revisar([linea(1, 1, "50", { terminado: true })], [])).toEqual([]);
  });

  it("mientras no llegan los saldos no afirma que sobran kg", () => {
    expect(revisar([linea(1, 1, "50")], [], { pendientes: undefined })).toEqual([]);
  });

  it("avisa la máquina con más de 7 días y propone pasar su último ID a otra operativa donde quepa", () => {
    const [p] = revisar([linea(1, 1, "6000"), linea(2, 1, "3600")], [pendiente(1, "6000"), pendiente(2, "3600")]);
    expect([p.titulo, p.texto, p.bloquea]).toEqual(["EXT-01", "8,0 días de carga en una semana de 7", undefined]);
    expect(p.arreglo?.texto).toBe("Pasar OT-2 a EXT-02");
  });

  it("si no cabe en ninguna máquina, avisa sin proponer", () => {
    const [p] = revisar([linea(1, 1, "9600")], [pendiente(1, "9600")]);
    expect(p.titulo).toBe("EXT-01");
    expect(p.arreglo).toBeUndefined();
  });

  it("avisa un día posterior a la entrega y las entregas de la semana sin programar", () => {
    const puntos = revisar(
      [linea(1, 1, "50", { fecha: "2026-12-31" })],
      [pendiente(1, "50", "2026-12-30"), pendiente(2, "10", "2026-12-20"), pendiente(3, "10", "2027-01-03"), pendiente(4, "10", "2027-01-04"), pendiente(5, "10")],
    );
    expect(puntos.map(p => `${p.titulo} · ${p.texto}`)).toEqual([
      "OT-1 · puesto el jue 31 dic, se entrega el mié 30 dic", "2 ID · con entrega hasta el dom 3 ene sin programar",
    ]);
    expect(puntos[1].arreglo).toEqual({ texto: "Marcar", marcar: [2, 3] });
  });

  it("avisa si se quita del plan un ID que ya se está trabajando", () => {
    const antes = [linea(1, 1, "100", { procesado: 40 }), linea(2, 1, "50"), linea(3, 1, "80", { procesado: 80, terminado: true })];
    const quedan = [linea(4, 2, "10")];
    const puntos = revisar(quedan, [pendiente(4, "10")], { reprograma: true, antes }).filter(p => p.key.startsWith("quitado"));
    expect(puntos.map(p => [p.titulo, p.bloquea])).toEqual([["OT-1", undefined]]);
    expect(puntos[0].texto).toContain("en EXT-01: van 40 de 100 kg");
    expect(puntos[0].arreglo).toMatchObject({ lineas: [quedan[0], antes[0]] });
  });
});
