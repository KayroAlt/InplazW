/** Formas de dar trabajo del plan a las máquinas: a todas las libres a la vez o uno por uno desde la lista. */
import { useState, type FormEvent } from "react";

import { num } from "../programacion.model";
import type { FaltaPoner } from "../programacion.types";
import { describir, enDia, kgTexto, lineasPoner } from "../trabajos-dia.model";

export type Lineas = Array<{ orden_produccion: number; kg: string }>;

interface Poner {
  jornada: string;
  hoy: string;
  ocupado: boolean;
  /** Error del servidor. */
  error: string;
  onPoner: (lineas: Lineas) => void;
}

function CampoKg({ label, valor, onChange, foco }: { label: string; valor: string; onChange: (kg: string) => void; foco?: boolean }) {
  return (
    <span className="dia-kg">
      <input className="pid-input" inputMode="decimal" autoComplete="off" autoFocus={foco} aria-label={label} value={valor} onChange={e => onChange(e.target.value)} />
      kg
    </span>
  );
}

/** Propone todos los kg que quedan del plan y deja corregirlos. */
function useKg(trabajos: FaltaPoner[], onPoner: (lineas: Lineas) => void) {
  const [kg, setKg] = useState(() => Object.fromEntries(trabajos.map(t => [t.orden_produccion.id, kgTexto(t.kg_quedan)])) as Record<number, string>);
  const [error, setError] = useState("");
  const enviar = (e: FormEvent) => {
    e.preventDefault();
    const r = lineasPoner(trabajos, kg);
    setError(r.error ?? "");
    if (!r.error) onPoner(r.lineas);
  };
  const cambiar = (id: number, valor: string) => { setKg(k => ({ ...k, [id]: valor })); setError(""); };
  return { kg, cambiar, error, enviar };
}

/** Un trabajo para cada máquina libre. */
export function Repartir({ trabajos, jornada, hoy, ocupado, error: errorServidor, onPoner, onVolver }: Poner & { trabajos: FaltaPoner[]; onVolver: () => void }) {
  const f = useKg(trabajos, onPoner);
  const error = f.error || errorServidor;
  return (
    <form className="dia-repartir" onSubmit={f.enviar}>
      <h2>¿Cuántos kg {trabajos.length > 1 ? "les" : "le"} das?</h2>
      {trabajos.map(t => {
        const { producto, cliente } = describir(t);
        const { id, numero } = t.orden_produccion;
        return (
          <div key={id} className="dia-fila dia-reparto">
            <div>
              <b>{t.equipo.codigo} · {numero}</b> {producto}
              <small>{cliente && `${cliente} · `}quedan {kgTexto(t.kg_quedan)} kg del plan</small>
            </div>
            <CampoKg label={`Kg de ${numero}`} valor={f.kg[id] ?? ""} onChange={kg => f.cambiar(id, kg)} />
          </div>
        );
      })}
      <p className="reg-nota">{trabajos.length > 1 && "Deja vacío el que no quieras poner. "}Lo que no se termine en el día pasa solo al siguiente.</p>
      {error && <p className="reg-error" role="alert">{error}</p>}
      <div className="dia-botones">
        <button type="submit" className="reg-boton verde" disabled={ocupado}>{ocupado ? "Poniendo…" : `Poner para ${enDia(jornada, hoy)}`}</button>
        <button type="button" className="reg-boton" disabled={ocupado} onClick={onVolver}>Volver</button>
      </div>
    </form>
  );
}

/** «Del plan, falta poner». `puede` false: solo se consulta. */
export function FaltaPonerLista({ trabajos, abierto, onAbrir, puede, ...poner }: Poner & {
  trabajos: FaltaPoner[];
  abierto: number | null;
  onAbrir: (id: number | null) => void;
  puede: boolean;
}) {
  if (!trabajos.length) return <p className="pid-empty">Todo lo del plan ya está puesto.</p>;
  return (
    <>
      {trabajos.map(t => {
        const { producto, cliente } = describir(t);
        const { id, numero } = t.orden_produccion;
        const elegido = puede && abierto === id;
        return (
          <article key={id} className={`pid-card dia-falta${elegido ? " sel" : ""}`} aria-label={numero}>
            <div className="dia-fila">
              <div>
                <b>{numero}</b> · {producto}
                {cliente && <small>{cliente}</small>}
                <span className="dia-avance"><b>{t.equipo.codigo}</b> · quedan {kgTexto(t.kg_quedan)} kg</span>
              </div>
              {puede && !elegido && <button type="button" className="reg-chip" aria-label={`Poner ${numero}`} onClick={() => onAbrir(id)}>Poner</button>}
            </div>
            {num(t.kg_rechazados) > 0.005 && <span className="dia-aviso mal">Calidad rechazó {kgTexto(t.kg_rechazados)} kg: hay que volver a hacerlos.</span>}
            {elegido && <PonerUno trabajo={t} {...poner} onVolver={() => onAbrir(null)} />}
          </article>
        );
      })}
    </>
  );
}

function PonerUno({ trabajo: t, jornada, hoy, ocupado, error: errorServidor, onPoner, onVolver }: Poner & { trabajo: FaltaPoner; onVolver: () => void }) {
  const f = useKg([t], onPoner);
  const error = f.error || errorServidor;
  const { id, numero } = t.orden_produccion;
  return (
    <form className="dia-cambiar" onSubmit={f.enviar}>
      <div className="dia-fila"><b>¿Cuántos kg?</b><CampoKg label={`Kg de ${numero}`} foco valor={f.kg[id] ?? ""} onChange={kg => f.cambiar(id, kg)} /></div>
      {error && <p className="reg-error" role="alert">{error}</p>}
      <button type="submit" className="reg-boton verde" disabled={ocupado}>{ocupado ? "Poniendo…" : `Poner en ${t.equipo.codigo} ${enDia(jornada, hoy)}`}</button>
      <button type="button" className="reg-enlace" onClick={onVolver}>Volver</button>
    </form>
  );
}
