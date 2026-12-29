/** Elegir qué bobinas pasan o cuáles llegaron: se marcan y los kg se suman solos. */
import { kilos } from "../materiales/materiales.model";
import type { Eleccion } from "./eleccion";
import { unaBobina } from "./wip.model";
import type { Bobina } from "./wip.types";

export function ElegirBobinas({ eleccion: { bobinas, elegidas, kg, setIds }, pregunta, origen, onCambio }: {
  eleccion: Eleccion;
  pregunta: string;
  origen: string;
  onCambio?: (elegidas: Bobina[]) => void;
}) {
  const cambiar = (nuevas: Bobina[]) => { setIds(nuevas.map(b => b.id)); onCambio?.(nuevas); };
  const marcadas = new Set(elegidas.map(b => b.id));
  const todas = elegidas.length === bobinas.length;
  return (
    <div className="wip-bobinas" role="group" aria-label={pregunta}>
      <div className="reg-linea">
        <h3>{pregunta}</h3>
        {bobinas.length > 1 && <button type="button" className="reg-enlace" onClick={() => cambiar(todas ? [] : bobinas)}>{todas ? "Quitar todas" : "Marcar todas"}</button>}
      </div>
      <div className="wip-bobinas-lista">
        {bobinas.map(b => (
          <label key={b.id} className={`reg-check${marcadas.has(b.id) ? " sel" : ""}`}>
            <input type="checkbox" checked={marcadas.has(b.id)} onChange={() => cambiar(bobinas.filter(x => (x.id === b.id) !== marcadas.has(x.id)))} />
            <span>{unaBobina(origen)} {b.numero} · {kilos(b.kg)} kg</span>
          </label>
        ))}
      </div>
      <p className="wip-bobinas-total" aria-live="polite"><b>{elegidas.length} de {bobinas.length} · {kilos(kg)} kg</b></p>
    </div>
  );
}
