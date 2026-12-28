/** Confirma aquí mismo el material que viene de otra área, con el formulario de WIP. Lo que va a Almacenes se recibe en NEPA. */
import { useState } from "react";
import { Link } from "react-router-dom";

import { Aviso } from "../../materiales/partes";
import { fmt } from "../../programacion/programacion.model";
import { FormRecibir, VentanaDevolver } from "../../wip/Ventanas";
import { useEntregas } from "../../wip/wip.api";
import type { Entrega } from "../../wip/wip.types";

interface Props {
  orden: number;
  destino: string;
  onHecho: (mensaje: string) => void;
}

export function RecibirEnEtapa({ orden, destino, onHecho }: Props) {
  const q = useEntregas();
  const [devolver, setDevolver] = useState<Entrega | null>(null);
  // Lo que se movió fuera de la ruta se recibe en WIP: no es para esta etapa.
  const entregas = (q.data?.en_transito ?? []).filter(e => e.orden_produccion.id === orden && e.destino === destino && !e.motivo_desvio);
  if (q.isLoading) return <p className="reg-nota">Buscando la entrega…</p>;
  return (
    <>
      <Aviso error={q.error} />
      {!q.error && entregas.length === 0 && <p>No hay entregas en camino. <Link className="pid-link" to="/produccion/wip">Ver en WIP</Link></p>}
      {entregas.map(e => (
        <div key={e.id} className="eje-entrega" role="group" aria-label={`Recibir ${e.numero}`}>
          <p>{e.origen} envió <b>{fmt(e.kg, 2)} kg</b> · {e.numero}</p>
          <FormRecibir entrega={e} onCerrar={() => undefined} onHecho={onHecho} />
          <button type="button" className="reg-enlace" onClick={() => setDevolver(e)}>Devolver la entrega</button>
        </div>
      ))}
      {devolver && <VentanaDevolver entrega={devolver} onCerrar={() => setDevolver(null)} onHecho={onHecho} />}
    </>
  );
}
