/** Cronograma de la semana elegida: estado, acciones, números y lo que conviene revisar antes de publicar. */
import type { ReactNode } from "react";

import { fmt, fmtPct } from "../programacion.model";
import type { Punto } from "../plan-semanal.model";

export interface ResumenValores {
  ids: number;
  kgPlan: number;
  kgProc: number;
  kgSaldo: number;
  monto: number;
  montoParcial: boolean;
  cumplimiento: number | null;
  sinProgramar: number;
}

export interface AccionPlan {
  texto: string;
  onClick: () => void;
  principal?: boolean;
  /** Por qué no se puede usar ahora. */
  bloqueo?: string | null;
}

export function PlanElegido({ titulo, estado, fechas, resumen, acciones, enlaces, puntos, onPunto, nota, motivo }: {
  titulo: string;
  estado: { texto: string; tono: string };
  fechas: string;
  resumen: ResumenValores;
  acciones: AccionPlan[];
  enlaces: Array<{ texto: string; onClick: () => void }>;
  puntos: Punto[];
  onPunto: (punto: Punto) => void;
  nota: ReactNode;
  /** Solo al reprogramar. */
  motivo?: { valor: string; onChange: (valor: string) => void };
}) {
  const kpis: Array<[string, string, string?]> = [
    [`Plan kg · ${resumen.ids} ID`, fmt(resumen.kgPlan, 0)],
    ["Hecho kg", fmt(resumen.kgProc, 0)],
    ["Saldo kg", fmt(resumen.kgSaldo, 0)],
    ["Cumplimiento", fmtPct(resumen.cumplimiento)],
    ["Monto Bs", fmt(resumen.monto, 0), resumen.montoParcial ? "Hay ID sin precio en su cotización: no están sumados." : undefined],
    ["Sin programar kg", fmt(resumen.sinProgramar, 0)],
  ];
  return (
    <section className="pid-card pse-plan" aria-label="Plan elegido">
      <div className="pse-plan-head">
        <div>
          <h2>{titulo} <span className={`prg-chip ${estado.tono}`}>{estado.texto}</span></h2>
          <p>{fechas}</p>
        </div>
        <div className="pse-botones">
          {acciones.map(a => (
            <button
              key={a.texto}
              type="button"
              className={`pid-btn prg-btn-lg${a.principal ? " blue" : ""}`}
              disabled={Boolean(a.bloqueo)}
              title={a.bloqueo ?? undefined}
              onClick={a.onClick}
            >
              {a.texto}
            </button>
          ))}
        </div>
      </div>
      <dl className="pse-kpis">
        {kpis.map(([t, valor, detalle]) => (
          <div key={t} title={detalle}><dt>{t}{detalle && " *"}</dt><dd>{valor}</dd></div>
        ))}
      </dl>
      {motivo && (
        <label className="pse-motivo">
          <span>Motivo del cambio</span>
          <input className="pid-input" placeholder="Queda en el historial de versiones" value={motivo.valor} onChange={e => motivo.onChange(e.target.value)} />
        </label>
      )}
      <div className="pse-puntos">
        {puntos.length > 0 ? (
          <>
            <h3>{puntos.length === 1 ? "1 punto por revisar" : `${puntos.length} puntos por revisar`}</h3>
            <ul>
              {puntos.map(p => (
                <li key={p.key} className={p.bloquea ? "mal" : undefined}>
                  <span><b>{p.titulo}</b> · {p.texto}</span>
                  {p.arreglo && <button type="button" className="pid-link" onClick={() => onPunto(p)}>{p.arreglo.texto}</button>}
                </li>
              ))}
            </ul>
          </>
        ) : <p>{nota}</p>}
      </div>
      <div className="pse-enlaces">
        {enlaces.map(e => <button key={e.texto} type="button" className="pid-link" onClick={e.onClick}>{e.texto}</button>)}
      </div>
    </section>
  );
}
