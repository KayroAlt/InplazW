/** Piezas de la cola que comparten la ventana «Cola de trabajo» y la página «Cola de producción». */
import { DIAS_CORTOS, fmt, num, parseIso } from "../programacion.model";
import { totalBorrador } from "../programacion.reportes";
import type { ColaTrabajo, TrabajoCola } from "../programacion.types";
import type { GestionCola } from "../useGestionCola";
import { Rechazado } from "./Rechazado";

function cabeceraDia(fecha: string) {
  const d = parseIso(fecha);
  return `${DIAS_CORTOS[(d.getDay() + 6) % 7]} ${fecha.slice(8, 10)}/${fecha.slice(5, 7)}`;
}

/** Kg habilitados por máquina y jornada de la semana. */
export function CalendarioMaquinas({ cola, equipo, onElegir }: {
  cola: ColaTrabajo;
  equipo: number | null;
  onElegir: (fecha: string, equipo: number) => void;
}) {
  return (
    <div className="pid-scroll">
      <table className="pid-table prg-table prg-cola-cal" aria-label="Habilitado por máquina y jornada">
        <thead>
          <tr>
            <th className="left">Máquina</th>
            {cola.jornadas.map(j => <th key={j.fecha} className={j.hoy ? "prg-hoy" : undefined}>{cabeceraDia(j.fecha)}</th>)}
            <th>Total kg</th>
          </tr>
        </thead>
        <tbody>
          {cola.maquinas.map(m => (
            <tr key={m.equipo.id} className="pid-row">
              <td className="left"><b>{m.equipo.codigo}</b></td>
              {cola.jornadas.map(j => {
                const kg = num(m.dias[j.fecha]);
                const sel = j.fecha === cola.jornada && (!equipo || equipo === m.equipo.id);
                return (
                  <td key={j.fecha}>
                    <button
                      type="button"
                      className={`pid-btn mini${sel ? " sel" : ""}`}
                      aria-label={`${m.equipo.codigo} · ${j.fecha}: ${kg ? `${fmt(kg)} kg` : "sin habilitar"}`}
                      onClick={() => onElegir(j.fecha, m.equipo.id)}
                    >
                      {kg ? fmt(kg) : "—"}
                    </button>
                  </td>
                );
              })}
              <td><b>{fmt(m.total)}</b></td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** IDs del cronograma con saldo y los kg que se habilitan en la jornada. */
export function HabilitarJornada({ cola, borrador, ocupado, habilitando, onKg, onHabilitar }: {
  cola: ColaTrabajo;
  borrador: Record<number, string>;
  ocupado: boolean;
  habilitando: boolean;
  onKg: (ordenId: number, kg: string) => void;
  onHabilitar: () => void;
}) {
  const total = totalBorrador(borrador);
  return (
    <>
      <div className="pid-scroll">
        <table className="pid-table prg-table" aria-label="IDs habilitables">
          <thead>
            <tr>
              <th className="left">Máquina</th>
              <th className="left">ID / producto</th>
              <th>Plan kg</th>
              <th>Procesado</th>
              <th>En cola</th>
              <th>Saldo habilitable kg</th>
              <th>Habilitar kg</th>
            </tr>
          </thead>
          <tbody>
            {cola.candidatos.length === 0 && <tr><td colSpan={7} className="pid-empty">No hay IDs del cronograma en esta selección.</td></tr>}
            {cola.candidatos.map(k => {
              const max = num(k.kg_habilitable);
              return (
                <tr key={k.linea_id} className="pid-row">
                  <td className="left">{k.equipo?.codigo ?? "—"}</td>
                  <td className="prg-prod">
                    <b>{k.orden_produccion.numero}{k.pedido ? ` · ${k.pedido.numero}` : ""}</b>
                    {k.producto?.nombre ?? "Producto"}<br />
                    {[k.producto?.medida, k.producto?.material?.toUpperCase()].filter(Boolean).join(" · ") || "—"}
                  </td>
                  <td>{fmt(k.kg_plan, 2)}</td>
                  <td>{fmt(k.kg_procesados, 2)}<Rechazado kg={k.kg_no_conformes} /></td>
                  <td>{fmt(k.kg_en_cola, 2)}</td>
                  <td><b>{fmt(k.kg_habilitable, 2)}</b></td>
                  <td>
                    <span className="prg-row" style={{ justifyContent: "flex-end", flexWrap: "nowrap" }}>
                      <input
                        className="pid-input prg-input-kg"
                        inputMode="decimal"
                        placeholder="0"
                        disabled={max <= 0 || ocupado}
                        aria-label={`Kg a habilitar de ${k.orden_produccion.numero}`}
                        value={borrador[k.orden_produccion.id] ?? ""}
                        onChange={e => onKg(k.orden_produccion.id, e.target.value)}
                      />
                      <button
                        type="button"
                        className="pid-btn mini"
                        disabled={max <= 0 || ocupado}
                        aria-label={`Habilitar todo el saldo de ${k.orden_produccion.numero}`}
                        onClick={() => onKg(k.orden_produccion.id, max.toFixed(2))}
                      >
                        Todo
                      </button>
                    </span>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <div className="prg-cola-bottom">
        <span>Total a habilitar: <b>{fmt(total, 2)} kg</b></span>
        <button type="button" className="pid-btn blue" disabled={ocupado || total <= 0} onClick={onHabilitar}>
          {habilitando ? "Habilitando…" : "Habilitar jornada"}
        </button>
      </div>
    </>
  );
}

/** Botón «Retirar saldo» y el motivo que exige. */
export function RetirarSaldo({ trabajo: t, gestion: g }: { trabajo: TrabajoCola; gestion: GestionCola }) {
  if (g.retiro?.id === t.id) {
    return (
      <span className="prg-row" style={{ flexWrap: "nowrap" }}>
        <input
          className="pid-input"
          style={{ width: 170, textAlign: "left" }}
          placeholder="Motivo"
          aria-label={`Motivo para retirar ${t.referencia}`}
          value={g.retiro.motivo}
          onChange={e => g.setRetiro({ id: t.id, motivo: e.target.value })}
        />
        <button type="button" className="pid-btn mini blue" disabled={g.ocupado} onClick={g.retirar}>Confirmar</button>
        <button type="button" className="pid-btn mini" onClick={() => g.setRetiro(null)}>Cancelar</button>
      </span>
    );
  }
  if (!t.puede_retirar) return null;
  return <button type="button" className="pid-btn mini danger" onClick={() => g.setRetiro({ id: t.id, motivo: "" })}>Retirar saldo</button>;
}
