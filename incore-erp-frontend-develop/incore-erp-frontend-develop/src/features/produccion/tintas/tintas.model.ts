import { fmt, num } from "../programacion/programacion.model";
import type { ArticuloRef, CamaraAnotada, LineaPedido, PedidoTintas } from "./tintas.types";

/** «7,00 kg» */
export const cantidad = (valor: string | number, articulo: ArticuloRef) => `${fmt(valor, 2)} ${articulo.unidad}`;

/**
 * Kg que el operador ya había escrito a mano en el inicial de esa cámara, sin contar lo recibido con otros pedidos.
 * Si es más de 0, puede ser lo mismo que está por recibir.
 */
export function escritoAMano(linea: LineaPedido, pedidos: PedidoTintas[], camaras: CamaraAnotada[]): number {
  const { tipo } = linea.articulo;
  const inicial = num(camaras.find(c => c.camara === linea.camara)?.[`${tipo}_inicial`]);
  const recibido = pedidos.flatMap(p => p.lineas).filter(l => l.camara === linea.camara && l.articulo.tipo === tipo).reduce((s, l) => s + num(l.recibida), 0);
  return Math.max(0, Math.round((inicial - recibido) * 100) / 100);
}
