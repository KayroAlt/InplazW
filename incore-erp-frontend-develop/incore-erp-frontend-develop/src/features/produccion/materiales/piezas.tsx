/** Piezas de las cuatro pestañas: formularios dentro de la tarjeta, avisos, buscador y «Más opciones». */
import { useEffect, useRef, useState, type ReactNode } from "react";

import { Motivos } from "../registro/Motivos";
import type { Envio } from "./envio";
import { coincide, kilos, leerKilos } from "./materiales.model";

export function Falla({ texto }: { texto: string }) {
  return texto ? <p className="reg-error" role="alert">{texto}</p> : null;
}

/** La confirmación sale arriba, aunque el botón esté más abajo. */
export function Hecho({ mensaje }: { mensaje: string }) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => { if (mensaje) ref.current?.scrollIntoView?.({ block: "nearest" }); }, [mensaje]);
  return mensaje ? <div ref={ref} className="pid-banner ok reg-aviso" role="status">{mensaje}</div> : null;
}

export function CampoKg({ label, valor, onChange, unidad = "kg", foco }: {
  label: string;
  valor: string;
  onChange: (valor: string) => void;
  unidad?: string;
  foco?: boolean;
}) {
  return (
    <label className="mat-kg">
      <span>{label}</span>
      <span className="dia-kg"><input className="pid-input" inputMode="decimal" autoComplete="off" autoFocus={foco} value={valor} onChange={e => onChange(e.target.value)} />{unidad}</span>
    </label>
  );
}

/** Texto opcional: no ocupa lugar hasta que se pide. */
export function Nota({ valor, onChange, label = "Añadir una nota" }: { valor: string; onChange: (valor: string) => void; label?: string }) {
  const [abierta, setAbierta] = useState(false);
  return abierta
    ? <label className="eje-campo"><span>Nota</span><input className="pid-input" maxLength={255} autoFocus value={valor} onChange={e => onChange(e.target.value)} /></label>
    : <button type="button" className="reg-enlace mat-izq" onClick={() => setAbierta(true)}>{label}</button>;
}

export function Botones({ texto, ocupado, onCerrar, cerrar = "Cerrar", children }: { texto: string; ocupado: boolean; onCerrar: () => void; cerrar?: string; children?: ReactNode }) {
  return (
    <div className="dia-botones">
      <button type="submit" className="reg-boton verde" disabled={ocupado}>{ocupado ? "Guardando…" : texto}</button>
      {children}
      <button type="button" className="reg-boton" disabled={ocupado} onClick={onCerrar}>{cerrar}</button>
    </div>
  );
}

/** «¿Llegaron los 600 kg?»: todo con un toque; si llegó menos, cuánto y por qué. */
export function Llegada({ pregunta, todo, menos, cuanto, enviado, envio, onRecibir, onCerrar }: {
  pregunta: string;
  todo: string;
  menos: string;
  cuanto: string;
  enviado: number;
  envio: Envio;
  onRecibir: (kg: number, motivo: string) => void;
  onCerrar: () => void;
}) {
  const [llegoMenos, setLlegoMenos] = useState(false);
  const [texto, setTexto] = useState("");
  const kg = leerKilos(texto);
  const recibir = (motivo: string) => {
    if (kg === null) return envio.setError("Escribe cuántos kg llegaron.");
    if (kg >= enviado) return envio.setError(`Debe ser menos de ${kilos(enviado)} kg.`);
    onRecibir(kg, motivo);
  };
  if (!llegoMenos) {
    return (
      <div className="mat-formulario">
        <h3>{pregunta}</h3>
        <Falla texto={envio.error} />
        <div className="dia-botones">
          <button type="button" className="reg-boton verde" disabled={envio.ocupado} onClick={() => onRecibir(enviado, "")}>{envio.ocupado ? "Guardando…" : todo}</button>
          <button type="button" className="reg-boton" disabled={envio.ocupado} onClick={() => { envio.setError(""); setLlegoMenos(true); }}>{menos}</button>
        </div>
        <button type="button" className="reg-enlace mat-izq" onClick={onCerrar}>Cerrar</button>
      </div>
    );
  }
  return (
    <div className="mat-formulario">
      <h3>{cuanto}</h3>
      <CampoKg label="Kg que llegaron" foco valor={texto} onChange={v => { setTexto(v); envio.setError(""); }} />
      <span className="mat-pregunta">¿Por qué?</span>
      <Falla texto={envio.error} />
      <Motivos opciones={["Bolsa rota", "La balanza marca distinto"]} confirmar="Confirmar" ocupado={envio.ocupado} onEnviar={recibir} />
      <button type="button" className="reg-enlace mat-izq" onClick={onCerrar}>Cerrar</button>
    </div>
  );
}

/** Pide un motivo dentro de la tarjeta. */
export function PedirPorQue({ titulo, nota, opciones, boton, envio, onEnviar, onCerrar, children }: {
  titulo: string;
  nota?: string;
  opciones: string[];
  boton: string;
  envio: Envio;
  onEnviar: (motivo: string) => void;
  onCerrar: () => void;
  children?: ReactNode;
}) {
  return (
    <div className="mat-formulario">
      <h3>{titulo}</h3>
      {children}
      <span className="mat-pregunta">¿Por qué?</span>
      {nota && <p className="reg-nota">{nota}</p>}
      <Falla texto={envio.error} />
      <Motivos opciones={opciones} confirmar={boton} ocupado={envio.ocupado} onEnviar={onEnviar} />
      <button type="button" className="reg-enlace mat-izq" onClick={onCerrar}>Cerrar</button>
    </div>
  );
}

const A_LA_VISTA = 8;

/** Lista para tocar. Con muchas opciones se escribe una parte del nombre. */
export function Buscador({ label, opciones, elegida, onElegir }: {
  label: string;
  opciones: Array<{ id: number; texto: string; detalle?: string; buscar?: string }>;
  elegida?: number | null;
  onElegir: (id: number) => void;
}) {
  const [texto, setTexto] = useState("");
  const halladas = opciones.filter(o => coincide(texto, o.texto, o.detalle, o.buscar));
  const visibles = halladas.slice(0, A_LA_VISTA);
  const ocultas = halladas.length - visibles.length;
  return (
    <div className="mat-buscador" role="group" aria-label={label}>
      {opciones.length > A_LA_VISTA && <input type="search" className="pid-input" aria-label={`Buscar: ${label}`} placeholder="Escribe una parte del nombre" value={texto} onChange={e => setTexto(e.target.value)} />}
      {visibles.map(o => (
        <button key={o.id} type="button" className={`mat-opcion${o.id === elegida ? " sel" : ""}`} aria-pressed={o.id === elegida} onClick={() => onElegir(o.id)}>
          {o.texto}{o.detalle && <small>{o.detalle}</small>}
        </button>
      ))}
      {!visibles.length && <p className="reg-nota">Ninguna coincide.</p>}
      {ocultas > 0 && <p className="reg-nota">Hay {ocultas} más. Escribe una parte del nombre para encontrarlas.</p>}
    </div>
  );
}

export interface Opcion<T extends string> {
  id: T;
  label: string;
}

/** «Más opciones»: lo que se usa poco. Cada una se abre debajo. */
export function MasOpciones<T extends string>({ opciones, abierta, onAbrir, children }: {
  opciones: Array<Opcion<T>>;
  abierta: T | null;
  onAbrir: (id: T | null) => void;
  children?: ReactNode;
}) {
  return (
    <details className="reg-mas" open={abierta !== null || undefined}>
      <summary>Más opciones</summary>
      <div className="dia-opciones">
        {opciones.map(o => <button key={o.id} type="button" className="reg-enlace" aria-pressed={o.id === abierta} onClick={() => onAbrir(o.id === abierta ? null : o.id)}>{o.label}</button>)}
      </div>
      {children}
    </details>
  );
}
