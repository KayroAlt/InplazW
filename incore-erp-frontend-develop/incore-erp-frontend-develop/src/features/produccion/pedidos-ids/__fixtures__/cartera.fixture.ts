/**
 * Datos de ejemplo con la misma forma que devuelve
 * `/comercial/pedidos/seguimiento-produccion/`. Solo para pruebas y demos.
 */
import type { PedidoIdProduccion, PedidoIdsPedido, PedidoIdsProducto, PedidoIdsResponse } from "../../pedidos-ids.types";

const fases = (objetivo: number, hechos: number[]) =>
  ["Extrusión", "Flexografía", "Confección"].slice(0, hechos.length).map((nombre, i) => {
    const hecho = Math.min(hechos[i], objetivo);
    const avance = objetivo ? Math.round((hecho / objetivo) * 10000) / 100 : 0;
    return {
      clave: nombre.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, ""),
      nombre,
      objetivo: String(objetivo),
      producido: String(hecho),
      pendiente: String(objetivo - hecho),
      avance,
      estado: (avance >= 100 ? "completada" : hecho > 0 ? "en_proceso" : "pendiente") as "completada" | "en_proceso" | "pendiente",
    };
  });

function id(numero: string, objetivo: number, hechos: number[], extra: Partial<PedidoIdProduccion> = {}): PedidoIdProduccion {
  const f = fases(objetivo, hechos);
  const avance = f.length ? f.reduce((s, x) => s + x.avance, 0) / f.length : 0;
  const final = f.length ? Number(f[f.length - 1].producido) : 0;
  return {
    id: Number(numero.replace(/\D/g, "")),
    numero,
    lote_comercial: null,
    numero_registro_lote: null,
    estado: avance >= 100 ? "completada" : hechos.some(h => h > 0) ? "en_proceso" : "aprobada_jefe",
    objetivo: String(objetivo),
    producido: String(final),
    pendiente: String(objetivo - final),
    avance: Math.round(avance * 100) / 100,
    iniciada: hechos.some(h => h > 0),
    ruta: f.map(x => ({ clave: x.clave, nombre: x.nombre })),
    fases: f,
    operaciones: [],
    kg_objetivo: String(objetivo),
    kg_terminado: String(final),
    kg_pendiente: String(objetivo - final),
    unidades_objetivo: null,
    unidades_terminadas: null,
    unidades_pendientes: null,
    ...extra,
  };
}

function producto(detalleId: number, nombre: string, cantidad: number, ids: PedidoIdProduccion[], extra: Partial<PedidoIdsProducto> = {}): PedidoIdsProducto {
  const enIds = ids.reduce((s, x) => s + Number(x.objetivo), 0);
  const avance = ids.length ? ids.reduce((s, x) => s + x.avance, 0) / ids.length : 0;
  return {
    id: detalleId,
    nombre,
    especificaciones: { material: "BD negro c/rep", micraje: "35", ancho_desdoblado: "40", largo_desdoblado: "60" },
    cantidad_solicitada: String(cantidad),
    unidad: "kg",
    objetivo: String(cantidad),
    producido: "0",
    pendiente: String(cantidad),
    kg_objetivo: String(cantidad),
    kg_terminado: "0",
    kg_pendiente: String(cantidad),
    unidades_objetivo: null,
    unidades_terminadas: null,
    unidades_pendientes: null,
    importe_bs: String(cantidad * 36),
    ruta: [],
    avance,
    estado: avance >= 100 ? "finalizado" : ids.some(x => x.iniciada) ? "en_curso" : "pendiente",
    fases: [],
    ids,
    cantidad_ids: ids.length,
    cantidad_ids_pendientes: String(Math.max(cantidad - enIds, 0)),
    corte: null,
    ...extra,
  };
}

const indicadores = (o: Partial<PedidoIdsPedido["indicadores"]>): PedidoIdsPedido["indicadores"] => ({
  en_curso: false,
  atrasado: false,
  finalizado: false,
  en_plazo: false,
  riesgo_atraso: false,
  riesgo_critico: false,
  sin_fecha: false,
  preventivo: false,
  ...o,
});

function pedido(id: number, numero: string, cliente: string, fecha: string | null, dias: number | null, ind: Partial<PedidoIdsPedido["indicadores"]>, productos: PedidoIdsProducto[], extra: Partial<PedidoIdsPedido> = {}): PedidoIdsPedido {
  const kg = productos.reduce((s, p) => s + Number(p.kg_objetivo ?? 0), 0);
  const kgDone = productos.reduce((s, p) => s + p.ids.reduce((a, x) => a + Number(x.kg_terminado ?? 0), 0), 0);
  const importe = productos.reduce((s, p) => s + Number(p.importe_bs ?? 0), 0);
  const ids = productos.reduce((s, p) => s + p.cantidad_ids, 0);
  const avance = productos.length ? productos.reduce((s, p) => s + p.avance, 0) / productos.length : 0;
  return {
    id,
    numero,
    cliente,
    cliente_alias: "",
    fecha_entrega: fecha ? `${fecha}T12:00:00-04:00` : null,
    estado_pedido: "en_produccion",
    estado_seguimiento: "en_plazo",
    indicadores: indicadores(ind),
    dias_para_entrega: dias,
    avance: Math.round(avance * 100) / 100,
    objetivo: String(kg),
    producido: String(kgDone),
    pendiente: String(kg - kgDone),
    kg_objetivo: String(kg),
    kg_objetivo_completo: true,
    kg_objetivo_parcial: String(kg),
    detalles_sin_kg: 0,
    kg_terminado: String(kgDone),
    kg_pendiente: String(kg - kgDone),
    unidades_objetivo: null,
    unidades_terminadas: null,
    unidades_pendientes: null,
    importe_bs: String(importe),
    cantidad_productos: productos.length,
    cantidad_ids: ids,
    cantidad_ids_pendientes: productos.reduce((s, p) => s + Number(p.cantidad_ids_pendientes), 0).toString(),
    productos,
    ...extra,
  };
}

export const carteraFixture: PedidoIdsPedido[] = [
  pedido(1, "PED-2026-0001", "Distribuidora Altiplano", "2026-12-21", 0, { en_curso: true, riesgo_atraso: true }, [
    producto(11, "Bolsa negra impresa", 200, [id("ID-100", 200, [200, 0, 0])]),
    producto(12, "Bolsa negra genérica", 100, [id("ID-101", 100, [100, 25, 0])]),
    producto(13, "Rollo tubular negro", 100, [id("ID-102", 100, [100, 0])]),
  ]),
  pedido(2, "PED-2026-0002", "Comercial Andina", "2026-12-22", 1, { riesgo_critico: true }, [
    producto(21, "Bolsa camiseta blanca", 1200, [id("ID-103", 1200, [0, 0, 0])]),
  ]),
  pedido(3, "PED-2026-0003", "Mayorista Central", "2026-12-18", -3, { atrasado: true, en_curso: true }, [
    producto(31, "Bobina cristal 30 µ", 900, [id("ID-104", 600, [600, 300])]),
  ]),
  pedido(4, "PED-2026-0004", "Empaques del Sur", "2027-01-10", 20, { en_plazo: true }, [
    producto(41, "Bolsa natural con fuelle", 2250, []),
  ], { estado_pedido: "confirmado", cantidad_ids: 0 }),
  pedido(5, "PED-2026-0005", "Mercado Industrial", "2026-12-15", -6, { finalizado: true }, [
    producto(51, "Bolsa negra industrial", 240, [id("ID-099", 240, [240, 240, 240])]),
  ], { estado_pedido: "finalizado", kg_terminado: "240", kg_pendiente: "0" }),
  pedido(6, "PED-2026-0006", "Cliente sin fecha", null, null, { sin_fecha: true }, [
    producto(61, "Bolsa roja", 300, [], { importe_bs: null }),
  ], { importe_bs: null, kg_objetivo: null, kg_objetivo_completo: false, detalles_sin_kg: 1 }),
];

export function respuestaFixture(results: PedidoIdsPedido[] = carteraFixture): PedidoIdsResponse {
  return { resumen: {}, count: results.length, next: null, previous: null, results };
}
