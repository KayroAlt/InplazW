/** Los ID de una nota con sus tres cantidades. */
import { kilos } from "../materiales/materiales.model";
import type { NotaNepa } from "../wip/wip.types";
import { clienteYPedido, nombreUnidades, totalUnidades } from "./nepa.model";

export function TablaNota({ nota: n }: { nota: NotaNepa }) {
  const unidades = totalUnidades(n);
  return (
    <table className="nepa-renglones">
      <thead><tr><th>ID y producto</th><th className="n">Unidades</th><th className="n">Kg</th><th className="n">UFE</th></tr></thead>
      <tbody>
        {n.lineas.map(l => (
          <tr key={l.id}>
            <td><b>{l.orden_produccion.numero}</b> {l.producto || "Producto"}<small className="mat-nota">{clienteYPedido(l)}</small></td>
            <td className="n">{l.unidades == null ? "Sin anotar" : <>{kilos(l.unidades)}<small className="mat-nota">{nombreUnidades(n.origen, l.unidades)}</small></>}</td>
            <td className="n">{kilos(l.kg)}</td>
            <td className="n">{l.bultos === null ? "Sin anotar" : kilos(l.bultos)}</td>
          </tr>
        ))}
      </tbody>
      {n.lineas.length > 1 && <tfoot><tr><th>Total</th><td className="n">{unidades === null ? "" : kilos(unidades)}</td><td className="n">{kilos(n.kg)}</td><td className="n">{n.bultos === null ? "" : kilos(n.bultos)}</td></tr></tfoot>}
    </table>
  );
}
