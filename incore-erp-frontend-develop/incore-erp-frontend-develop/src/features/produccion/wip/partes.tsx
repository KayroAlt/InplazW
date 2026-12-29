/** Piezas de WIP: el aviso con su comprobante y los motivos dentro de un formulario. */
import { useState } from "react";

import { OTRO } from "../registro/registro.model";
import type { Hecho } from "./traspaso";

export function AvisoHecho({ hecho, onVer, texto = "Ver comprobante" }: { hecho: Hecho | null; onVer: (entrega: number) => void; texto?: string }) {
  if (!hecho) return null;
  return (
    <div className="pid-banner ok reg-aviso aviso-fijo wip-aviso" role="status">
      <span>{hecho.texto}</span>
      {hecho.entrega && <button type="button" className="reg-enlace" onClick={() => onVer(hecho.entrega!)}>{texto} {hecho.numero}</button>}
    </div>
  );
}

/** Motivos para tocar. «Otro motivo» deja escribirlo. Avisa el texto elegido, vacío si falta. */
export function ElegirMotivo({ pregunta, opciones, onElegir }: { pregunta: string; opciones: string[]; onElegir: (motivo: string) => void }) {
  const [elegido, setElegido] = useState("");
  return (
    <div className="reg-pregunta" role="group" aria-label={pregunta}>
      <span>{pregunta}</span>
      <div className="reg-chips">
        {[...opciones, OTRO].map(o => (
          <button key={o} type="button" className={`reg-chip${o === elegido ? " sel" : ""}`} aria-pressed={o === elegido} onClick={() => { setElegido(o); onElegir(o === OTRO ? "" : o); }}>{o}</button>
        ))}
      </div>
      {elegido === OTRO && <label className="eje-campo"><span>Escribe el motivo</span><input className="pid-input" maxLength={255} autoFocus onChange={e => onElegir(e.target.value.trim())} /></label>}
    </div>
  );
}
