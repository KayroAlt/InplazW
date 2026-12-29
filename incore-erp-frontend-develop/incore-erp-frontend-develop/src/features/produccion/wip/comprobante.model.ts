/** Lo que dice un comprobante, igual en pantalla y en papel. */
import { kilos } from "../materiales/materiales.model";
import { conKg, detalleBobinas, estadoTraspaso, fechaCompleta, textoBultos, unidadBultos } from "./wip.model";
import { estadoNota } from "../nepa/nepa.model";
import type { Comprobante } from "./wip.types";

const minuscula = (t: string) => t.charAt(0).toLowerCase() + t.slice(1);

export interface Persona {
  papel: string;
  nombre: string;
  fecha: string;
}

export function datosComprobante(e: Comprobante) {
  const merma = e.estado === "baja";
  const cerrada = e.cerrada_en ? fechaCompleta(e.cerrada_en) : "";
  const recibe = { en_transito: "Recibe", recibida: "Recibió", devuelta: e.es_nepa ? "Rechazó" : "Devolvió", baja: "" }[e.estado];
  const personas: Persona[] = [
    { papel: `${merma ? "Anotó" : "Entregó"}, ${e.origen}`, nombre: e.es_apertura ? "Saldo de apertura" : e.entregada_por, fecha: fechaCompleta(e.entregada_en) },
  ];
  if (!merma) personas.push({ papel: `${recibe}, ${e.destino}`, nombre: e.cerrada_por || (e.es_apertura ? "Saldo de apertura" : "Falta que lo reciban"), fecha: cerrada });

  const sigue = e.motivo_desvio ? `${merma ? "Motivo" : "Fuera de la ruta"}: ${minuscula(e.motivo_desvio)}`
    : e.sigue === "Almacenes" ? "Es la última área, después sale por NEPA"
      : e.sigue && `Después va a ${e.sigue}`;
  const id: [string, string] = ["ID", e.orden_produccion.numero];
  const producto: [string, string] = ["Producto", e.producto || "Sin nombre"];
  const bultos: [string, string] = [unidadBultos(e.origen) === "rollos" ? "Rollos" : "Paquetes", textoBultos(e) || "Sin anotar"];
  const calidad: [string, string] = ["Visto bueno de Calidad", e.calidad_por || (e.motivo_desvio ? "No hace falta, va fuera de la ruta" : "Sin anotar")];
  return {
    titulo: e.es_nepa ? "Nota de entrega de producto terminado" : merma ? "Comprobante de desperdicio" : "Comprobante de traspaso entre áreas",
    numero: e.numero,
    estado: e.es_nepa ? estadoNota(e) : estadoTraspaso(e),
    origen: e.origen,
    destino: e.destino,
    sigue,
    /** Cambia con cada entrega: se ve en pantalla y no va en el papel. */
    aceptado: e.almacenes ? `Almacenes ya aceptó ${e.almacenes.objetivo ? `${kilos(e.almacenes.aceptado)} de los ${conKg(e.almacenes.objetivo)}` : conKg(e.almacenes.aceptado)} de este ID` : "",
    datos: e.es_nepa ? [["Pedido", e.pedido || "Sin pedido"], ["Cliente", e.cliente || "Sin nombre"], id, bultos, producto, calidad] : [id, producto, bultos, calidad],
    pesos: (merma ? [["Desperdicio", conKg(e.kg)]] : [
      ["Entregado", conKg(e.kg)],
      ["Recibido", e.estado === "en_transito" ? "Falta" : e.estado === "devuelta" ? "0 kg" : conKg(e.kg_recibidos)],
      ["Diferencia", e.estado !== "recibida" ? "—" : e.kg_diferencia ? `${conKg(e.kg_diferencia)} menos` : "Ninguna"],
    ]) as Array<[string, string]>,
    falta: Boolean(e.kg_diferencia),
    motivo: e.motivo && `${e.estado === "devuelta" ? (e.es_nepa ? "Motivo del rechazo" : "Motivo de la devolución") : "Motivo de la diferencia"}: ${minuscula(e.motivo)}`,
    aclaracion: e.diferencia_estado === "pendiente" ? "Por aclarar"
      : e.diferencia_estado && `${e.diferencia_estado === "retornada" ? `Aclarado, volvieron a ${e.origen}` : "Aclarado, se dieron de baja"}: ${minuscula(e.diferencia_nota)} (${e.diferencia_por})`,
    bobinas: detalleBobinas(e.bobinas, e.origen),
    faltanBobinas: Boolean(e.bobinas?.some(b => !b.llego)),
    observaciones: e.observaciones,
    personas,
  };
}
