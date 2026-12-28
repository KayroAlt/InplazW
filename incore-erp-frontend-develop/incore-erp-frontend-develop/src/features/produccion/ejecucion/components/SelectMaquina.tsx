import { opcionMaquina } from "../ejecucion.model";
import type { OperacionDetalle } from "../ejecucion.types";

/** Máquina de una etapa que todavía no empezó, entre las viables para el producto. */
export function SelectMaquina({ operacion: o, label = `Máquina de ${o.etapa}`, ocupado, onCambiar }: {
  operacion: OperacionDetalle;
  label?: string;
  ocupado: boolean;
  onCambiar: (operacion: number, equipo: number) => void;
}) {
  const programada = o.maquina_programada;
  const viable = o.alternativas.some(a => a.id === programada?.id);
  return (
    <div className="eje-maquina">
      <label className="eje-campo">
        <span>{label}</span>
        {o.alternativas.length > 1 ? (
          <select className="pid-select" value={o.equipo.id} disabled={ocupado} onChange={e => onCambiar(o.id, Number(e.target.value))}>
            {o.alternativas.map(a => <option key={a.id} value={a.id}>{opcionMaquina(a)}</option>)}
          </select>
        ) : <b>{o.equipo.codigo}</b>}
      </label>
      {programada && (
        <p className="eje-atencion">
          En el Plan semanal está en {programada.codigo}.{!viable && ` ${programada.codigo} no figura como viable para este producto: reprograma el ID o revisa su viabilidad.`}
        </p>
      )}
    </div>
  );
}
