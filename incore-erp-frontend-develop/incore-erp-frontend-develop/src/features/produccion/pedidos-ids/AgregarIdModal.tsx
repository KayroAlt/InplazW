import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";

import { Modal } from "@/components/ui/Modal";
import { ordenesTrabajoApi } from "../ordenes-trabajo-api";
import type { PedidoIdsPedido, PedidoIdsProducto } from "../pedidos-ids.types";

/** Mensaje del backend: {mensaje} o {detail}; si no, el del error. */
function mensajeError(cause: unknown): string {
  const e = cause as { details?: { mensaje?: unknown; detail?: unknown }; message?: string } | null;
  const m = e?.details?.mensaje ?? e?.details?.detail;
  if (typeof m === "string" && m.trim()) return m;
  return e?.message || "No se pudo generar el ID.";
}
import {
  fmt,
  medidaProducto,
  pedidoAdmiteIds,
  toNumber,
} from "./pedidos-ids.model";

interface AgregarIdModalProps {
  pedido: PedidoIdsPedido | null;
  canCreate: boolean;
  onClose: () => void;
  onCreated: (mensaje: string) => void;
}

/**
 * «+ ID» del prototipo: genera un ID de producción para un producto del pedido
 * usando el endpoint existente `/produccion/ordenes-produccion/crear-desde-pedido/`.
 */
export function AgregarIdModal({ pedido, canCreate, onClose, onCreated }: AgregarIdModalProps) {
  const queryClient = useQueryClient();
  const [cantidades, setCantidades] = useState<Record<number, string>>({});
  const [error, setError] = useState("");
  const [exito, setExito] = useState("");
  const [pendienteDe, setPendienteDe] = useState<number | null>(null);

  const crear = useMutation({
    mutationFn: ({ producto, cantidad }: { producto: PedidoIdsProducto; cantidad: number }) =>
      ordenesTrabajoApi.crearDesdePedido(producto.id, "ID creado desde Pedidos e IDs", cantidad),
    onMutate: ({ producto }) => {
      setError("");
      setExito("");
      setPendienteDe(producto.id);
    },
    onSuccess: async response => {
      if (response && response.exito === false) {
        setError(response.mensaje || "No se pudo generar el ID.");
        return;
      }
      const mensaje = response?.numero_orden
        ? `Se generó el ID ${response.numero_orden}. ${response.mensaje ?? ""}`.trim()
        : response?.mensaje || "Se generó el ID.";
      setExito(mensaje);
      setCantidades({});
      onCreated(mensaje);
      await queryClient.invalidateQueries({ queryKey: ["produccion", "pedidos-ids"] });
      await queryClient.invalidateQueries({ queryKey: ["produccion", "programacion"] });
      await queryClient.invalidateQueries({ queryKey: ["ordenes-trabajo"] });
    },
    onError: (cause: unknown) => setError(mensajeError(cause)),
    onSettled: () => setPendienteDe(null),
  });

  const close = () => {
    if (crear.isPending) return;
    setCantidades({});
    setError("");
    setExito("");
    onClose();
  };

  const admite = pedido ? pedidoAdmiteIds(pedido) : false;
  const bloqueo = !canCreate
    ? "Tu usuario no tiene permiso para generar IDs. Se requiere el rol Jefe de Producción o el permiso de crear órdenes de producción."
    : !admite
      ? "El pedido debe estar confirmado, habilitado o en producción para generar IDs."
      : "";

  return (
    <Modal open={pedido !== null} onClose={close} size="xl" closeOnBackdrop={!crear.isPending}>
      {pedido && (
        <div className="pid pid-modal">
          <div className="pid-modal-head">
            <div>
              <h2>Agregar ID · {pedido.numero}</h2>
              <p>{pedido.cliente || "Sin cliente"} · un ID por producto y cantidad planificada</p>
            </div>
          </div>
          <div className="pid-modal-body">
            {bloqueo && <div className="pid-banner">{bloqueo}</div>}
            {error && <div className="pid-banner error" role="alert">{error}</div>}
            {exito && <div className="pid-banner ok" role="status">✓ {exito} Ya está disponible en Programación.</div>}
            <p className="pid-step">Productos del pedido</p>
            <div className="pid-scroll">
              <table className="pid-table">
                <thead>
                  <tr>
                    <th className="left">Producto / medida</th>
                    <th className="num">Solicitado</th>
                    <th className="num">En IDs</th>
                    <th className="num">Por asignar</th>
                    <th className="num">Cantidad nuevo ID</th>
                    <th>Acción</th>
                  </tr>
                </thead>
                <tbody>
                  {pedido.productos.length === 0 && (
                    <tr><td colSpan={6} className="pid-empty">Este pedido no tiene productos.</td></tr>
                  )}
                  {pedido.productos.map(producto => {
                    const pendiente = toNumber(producto.cantidad_ids_pendientes) ?? 0;
                    const solicitado = toNumber(producto.cantidad_solicitada) ?? 0;
                    const valor = cantidades[producto.id] ?? (pendiente > 0 ? String(pendiente) : "");
                    const cantidad = Number(valor);
                    const valida = Number.isFinite(cantidad) && cantidad > 0 && cantidad <= pendiente;
                    const ocupado = crear.isPending && pendienteDe === producto.id;
                    return (
                      <tr key={producto.id} className="pid-row">
                        <td className="pid-product">
                          <b>{producto.nombre}</b>
                          <small>{medidaProducto(producto)}</small>
                        </td>
                        <td className="num">{fmt(solicitado)} {producto.unidad}</td>
                        <td className="num">{producto.cantidad_ids}</td>
                        <td className="num">{fmt(pendiente)}</td>
                        <td className="num">
                          {pendiente > 0 ? (
                            <input
                              className="pid-input"
                              type="number"
                              min="0.01"
                              step="0.01"
                              max={pendiente}
                              value={valor}
                              disabled={Boolean(bloqueo) || crear.isPending}
                              aria-label={`Cantidad para el nuevo ID de ${producto.nombre}`}
                              onChange={event => setCantidades(current => ({ ...current, [producto.id]: event.target.value }))}
                            />
                          ) : (
                            <span className="pid-sin-id">Completo</span>
                          )}
                        </td>
                        <td>
                          {pendiente > 0 && (
                            <button
                              type="button"
                              className="pid-btn mini blue"
                              disabled={Boolean(bloqueo) || !valida || crear.isPending}
                              title={!valida ? `Ingresa una cantidad entre 0,01 y ${fmt(pendiente)}` : undefined}
                              onClick={() => crear.mutate({ producto, cantidad })}
                            >
                              {ocupado ? "Generando…" : "Generar ID"}
                            </button>
                          )}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
            <p className="pid-filter-note">
              El ID hereda la ruta y la especificación técnica del producto. La cantidad no puede superar lo que falta asignar.
            </p>
          </div>
          <div className="pid-modal-foot">
            <button type="button" className="pid-btn" onClick={close} disabled={crear.isPending}>Cerrar</button>
          </div>
        </div>
      )}
    </Modal>
  );
}
