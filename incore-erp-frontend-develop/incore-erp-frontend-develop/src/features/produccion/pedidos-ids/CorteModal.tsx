/** «Cortar a medida»: el ancho final de una bobina. Es lo que agrega Refilado a la ruta de sus ID. */
import { useState, type FormEvent } from "react";

import { Modal } from "@/components/ui/Modal";
import { useAccionEjecucion } from "../ejecucion/ejecucion.hooks";
import { pedidosIdsApi } from "../pedidos-ids.api";
import type { CorteAMedida, PedidoIdsProducto } from "../pedidos-ids.types";
import { mensajeError } from "../programacion/programacion.model";
import { editable, leerPeso } from "../registro/registro.model";
import { medidaProducto } from "./pedidos-ids.model";

export function CorteModal({ producto, corte, onClose, onGuardado }: {
  producto: PedidoIdsProducto;
  corte: CorteAMedida;
  onClose: () => void;
  onGuardado: (mensaje: string) => void;
}) {
  const accion = useAccionEjecucion();
  const [cortar, setCortar] = useState(corte.ancho !== null);
  const [ancho, setAncho] = useState(editable(corte.ancho));
  const [error, setError] = useState("");
  const bobina = editable(corte.ancho_bobina);

  const enviar = (e: FormEvent) => {
    e.preventDefault();
    const cm = leerPeso(ancho);
    if (cortar && !cm) return setError("Escribe el ancho final en centímetros.");
    if (cortar && cm! >= Number(corte.ancho_bobina)) return setError(`El ancho final debe ser menor que el de la bobina (${bobina} cm).`);
    setError("");
    accion.mutate(() => pedidosIdsApi.definirCorte(producto.id, cortar ? cm!.toFixed(2) : null), {
      onSuccess: r => { onGuardado(r.mensaje); onClose(); },
      onError: causa => setError(mensajeError(causa)),
    });
  };

  return (
    <Modal open onClose={onClose} size="md" closeOnBackdrop={!accion.isPending}>
      <form className="pid pid-modal" onSubmit={enviar}>
        <div className="pid-modal-head">
          <div>
            <h2>Corte a medida</h2>
            <p>{producto.nombre} · {medidaProducto(producto)}</p>
          </div>
        </div>
        <div className="pid-modal-body">
          <label className="pid-corte-campo">
            <input type="checkbox" checked={cortar} onChange={e => setCortar(e.target.checked)} /> Cortar a medida
          </label>
          {cortar && (
            <label className="pid-corte-campo">
              Ancho final (cm)
              <input className="pid-input" inputMode="decimal" autoFocus autoComplete="off" value={ancho} onChange={e => setAncho(e.target.value)} />
            </label>
          )}
          {error && <div className="pid-banner error" role="alert">{error}</div>}
          <p className="pid-filter-note">
            La bobina sale de {bobina} cm. Con el corte, todos los ID de este producto pasan por Refilado. Se puede cambiar hasta crear la ruta.
          </p>
        </div>
        <div className="pid-modal-foot">
          <button type="button" className="pid-btn" onClick={onClose} disabled={accion.isPending}>Cancelar</button>
          <button type="submit" className="pid-btn blue" disabled={accion.isPending}>Guardar</button>
        </div>
      </form>
    </Modal>
  );
}
