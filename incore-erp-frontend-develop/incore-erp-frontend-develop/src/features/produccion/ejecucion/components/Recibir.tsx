/** Confirma aquí mismo el material en camino, con el mismo formulario de WIP y NEPA. */
import { useState } from "react";
import { Link } from "react-router-dom";

import { Aviso } from "../../materiales/partes";
import { fmt } from "../../programacion/programacion.model";
import { FormRecibir, VentanaDevolver } from "../../wip/Ventanas";
import { useEntregas, useNepa } from "../../wip/wip.api";
import type { Entrega } from "../../wip/wip.types";

interface Props {
  orden: number;
  /** Etapa o «Almacenes». */
  destino: string;
  onHecho: (mensaje: string) => void;
}

function EnCamino({ entregas, error, cargando, nepa, onHecho }: { entregas: Entrega[]; error: unknown; cargando: boolean; nepa?: boolean; onHecho: Props["onHecho"] }) {
  const [devolver, setDevolver] = useState<Entrega | null>(null);
  if (cargando) return <p className="reg-nota">Buscando la entrega…</p>;
  return (
    <>
      <Aviso error={error} />
      {!error && entregas.length === 0 && <p>No hay entregas en camino. <Link className="pid-link" to={nepa ? "/produccion/nepa" : "/produccion/wip"}>Ver en {nepa ? "NEPA" : "WIP"}</Link></p>}
      {entregas.map(e => (
        <div key={e.id} className="eje-entrega" role="group" aria-label={`Recibir ${e.numero}`}>
          <p>{e.origen} envió <b>{fmt(e.kg, 2)} kg</b> · {e.numero}</p>
          <FormRecibir entrega={e} onCerrar={() => undefined} onHecho={onHecho} />
          <button type="button" className="reg-enlace" onClick={() => setDevolver(e)}>{nepa ? "Rechazar la entrega" : "Devolver la entrega"}</button>
        </div>
      ))}
      {devolver && <VentanaDevolver entrega={devolver} onCerrar={() => setDevolver(null)} onHecho={onHecho} />}
    </>
  );
}

export function RecibirEnEtapa({ orden, destino, onHecho }: Props) {
  const q = useEntregas();
  // Lo que se movió fuera de la ruta se recibe en WIP: no es para esta etapa.
  const entregas = (q.data?.en_transito ?? []).filter(e => e.orden_produccion.id === orden && e.destino === destino && !e.motivo_desvio);
  return <EnCamino entregas={entregas} error={q.error} cargando={q.isLoading} onHecho={onHecho} />;
}

export function RecibirEnAlmacenes({ orden, onHecho }: Omit<Props, "destino">) {
  const q = useNepa();
  return <EnCamino nepa entregas={(q.data?.en_transito ?? []).filter(e => e.orden_produccion.id === orden)} error={q.error} cargando={q.isLoading} onHecho={onHecho} />;
}
