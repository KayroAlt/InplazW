/** Dónde están los kg de un pedido: en Almacenes, en camino, por aclarar, listos, en proceso o sin producir. */
import { kilos } from "../materiales/materiales.model";
import { conKg } from "../wip/wip.model";
import type { AvanceNepa } from "../wip/wip.types";
import { partesDe } from "./nepa.model";

export function BarraNepa({ avance }: { avance: AvanceNepa }) {
  const partes = partesDe(avance);
  if (avance.kg_objetivo === null && !avance.completo) return <p className="reg-nota">{conKg(avance.kg_aceptados)} en Almacenes. Este producto no tiene peso por unidad: se pesa al entregar.</p>;
  return (
    <div className="nepa-avance">
      <div className="nepa-barra" role="img" aria-label={`${avance.orden_produccion.numero}: ${partes.map(p => `${p.nombre.toLowerCase()} ${kilos(p.kg)} kg`).join(", ")}`}>
        {partes.map(p => p.kg > 0 && <i key={p.clave} className={p.clave} style={{ flexGrow: p.kg }} />)}
      </div>
      <ul className="nepa-leyenda" aria-hidden="true">
        {partes.map(p => <li key={p.clave}><i className={p.clave} />{p.nombre} <b>{kilos(p.kg)}</b></li>)}
      </ul>
    </div>
  );
}
