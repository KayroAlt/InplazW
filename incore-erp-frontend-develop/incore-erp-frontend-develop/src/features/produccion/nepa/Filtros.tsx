/** Buscador y filtro para tocar, iguales en las tres pestañas de NEPA. */
import type { ReactNode } from "react";

import type { Busqueda } from "./nepa.model";

export function Filtros({ busqueda, onBuscar, opciones, placeholder = "Buscar ID, pedido, cliente o nota", children }: {
  busqueda: Busqueda;
  onBuscar: (busqueda: Busqueda) => void;
  /** La primera es la que se ve al entrar y no lleva `id`. */
  opciones: Array<{ id: string; label: string }>;
  placeholder?: string;
  children?: ReactNode;
}) {
  const elegida = opciones.find(o => o.id === busqueda.ver) ?? opciones[0];
  const cambiar = (cambio: Busqueda) => onBuscar({ ...busqueda, pagina: undefined, ...cambio });
  return (
    <div className="nepa-filtros">
      <input className="pid-input" type="search" aria-label={placeholder} placeholder={placeholder} value={busqueda.q ?? ""} onChange={e => cambiar({ q: e.target.value })} />
      {children}
      <div className="reg-chips" role="group" aria-label="Mostrar">
        {opciones.map(o => <button key={o.id} type="button" className={`reg-chip${o === elegida ? " sel" : ""}`} aria-pressed={o === elegida} onClick={() => cambiar({ ver: o.id })}>{o.label}</button>)}
      </div>
    </div>
  );
}
