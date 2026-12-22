import { useState, type FormEvent, type ReactNode } from "react";

import { Ventana } from "../programacion/components/Reportes";
import { mensajeError } from "../programacion/programacion.model";

export function Campo({ label, children }: { label: string; children: ReactNode }) {
  return <label className="eje-campo"><span>{label}</span>{children}</label>;
}

export function Aviso({ error }: { error: unknown }) {
  return error ? <div className="pid-banner error" role="alert">{mensajeError(error)}</div> : null;
}

/** Ventana que pide el motivo de una anulación. */
export function PedirMotivo({ titulo, detalle, ocupado, error, onConfirmar, onCerrar }: {
  titulo: string;
  detalle: string;
  ocupado: boolean;
  error: unknown;
  onConfirmar: (motivo: string) => void;
  onCerrar: () => void;
}) {
  const [motivo, setMotivo] = useState("");
  const enviar = (e: FormEvent) => {
    e.preventDefault();
    onConfirmar(motivo.trim());
  };
  return (
    <Ventana abierta onCerrar={onCerrar} titulo={titulo}>
      <form className="mat-form" onSubmit={enviar}>
        <Aviso error={error} />
        <p>{detalle}</p>
        <Campo label="Motivo">
          <input className="pid-input" maxLength={255} value={motivo} onChange={e => setMotivo(e.target.value)} />
        </Campo>
        <button type="submit" className="pid-btn danger" disabled={!motivo.trim() || ocupado}>Confirmar anulación</button>
      </form>
    </Ventana>
  );
}
