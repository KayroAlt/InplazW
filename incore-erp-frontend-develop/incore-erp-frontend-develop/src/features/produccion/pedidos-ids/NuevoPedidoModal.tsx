import { useNavigate } from "react-router-dom";

import { Modal } from "@/components/ui/Modal";

interface NuevoPedidoModalProps {
  open: boolean;
  onClose: () => void;
}

/**
 * En el prototipo «+ Nuevo pedido» abre un carrito local. En este proyecto el
 * backend crea los pedidos al aceptar una cotización (POST directo devuelve 405),
 * así que el botón guía al flujo comercial existente.
 */
export function NuevoPedidoModal({ open, onClose }: NuevoPedidoModalProps) {
  const navigate = useNavigate();
  const go = (path: string) => {
    onClose();
    navigate(path);
  };
  return (
    <Modal open={open} onClose={onClose} size="md">
      <div className="pid pid-modal">
        <div className="pid-modal-head">
          <div>
            <h2>Nuevo pedido</h2>
            <p>Los pedidos nacen en Comercial</p>
          </div>
        </div>
        <div className="pid-modal-body">
          <p className="pid-step">01 · Cotización aceptada</p>
          <p style={{ margin: "0 0 12px" }}>
            Un pedido se genera al aceptar una cotización en <b>Ofertas comerciales</b>. Después se confirma en
            <b> Pedidos comerciales</b> y aparece aquí, listo para asignarle IDs.
          </p>
          <p className="pid-step">02 · IDs de producción</p>
          <p style={{ margin: 0 }}>
            Cuando el pedido esté en la cartera, usa <b>+ ID</b> en su fila para generar los IDs de cada producto.
          </p>
        </div>
        <div className="pid-modal-foot">
          <button type="button" className="pid-btn" onClick={onClose}>Cancelar</button>
          <button type="button" className="pid-btn" onClick={() => go("/pedido")}>Pedidos comerciales</button>
          <button type="button" className="pid-btn blue" onClick={() => go("/requerimientoListPage")}>Ir a Ofertas comerciales</button>
        </div>
      </div>
    </Modal>
  );
}
