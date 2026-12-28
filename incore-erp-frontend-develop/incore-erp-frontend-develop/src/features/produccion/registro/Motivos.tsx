import { useState, type FormEvent } from "react";

import { Texto } from "./Formularios";
import { OTRO } from "./registro.model";

/**
 * Motivos para tocar en vez de escribir. Con `confirmar`, elegir uno no basta: hay que tocar además ese botón.
 * «Otro motivo» siempre deja escribirlo.
 */
export function Motivos({ opciones, confirmar, ocupado, onEnviar }: {
  opciones: string[];
  confirmar?: string;
  ocupado: boolean;
  onEnviar: (motivo: string) => void;
}) {
  const [elegido, setElegido] = useState("");
  const [texto, setTexto] = useState("");
  const otro = elegido === OTRO;
  const motivo = otro ? texto.trim() : elegido;

  const tocar = (opcion: string) => {
    if (confirmar || opcion === OTRO) setElegido(opcion);
    else onEnviar(opcion);
  };
  const enviar = (e: FormEvent) => { e.preventDefault(); if (motivo) onEnviar(motivo); };

  return (
    <form className="reg-motivos" onSubmit={enviar}>
      <div className="reg-chips">
        {[...opciones, OTRO].map(o => (
          <button key={o} type="button" className={`reg-chip${o === elegido ? " sel" : ""}`} aria-pressed={o === elegido} disabled={ocupado} onClick={() => tocar(o)}>{o}</button>
        ))}
      </div>
      {otro && <Texto label="Escribe el motivo" foco max={300} valor={texto} onChange={setTexto} />}
      {(confirmar || otro) && <button type="submit" className="reg-boton azul" disabled={ocupado || !motivo}>{confirmar ?? "Guardar motivo"}</button>}
    </form>
  );
}
