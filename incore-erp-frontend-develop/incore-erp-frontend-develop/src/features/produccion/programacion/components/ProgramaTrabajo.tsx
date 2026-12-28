/** Programa de la semana por máquina. En edición, cada fila cambia sus kg, su máquina, su día y su orden. */
import { useState, type DragEvent } from "react";
import { ArrowDown, ArrowUp, X } from "lucide-react";

import { addDays, fechaCorta, fmtPct, kgTexto, mover, num, type LineaBorrador } from "../programacion.model";
import { cabenTexto, cargaDe, cargaTexto, detalleDe, entregaDe, excede, kgDe, type Punto } from "../plan-semanal.model";
import type { GrupoMaquina, IdPendiente, LineaTablero, MaquinaArea } from "../programacion.types";
import { Entrega } from "./Entrega";
import { Rechazado } from "./Rechazado";

/** Datos que viajan al arrastrar: ID pendientes o una línea del programa. */
export const ARRASTRE_IDS = "ids:";
const ARRASTRE_LINEA = "linea:";
const TERMINADO = "El área ya terminó con este ID: puedes conservarlo o quitarlo.";

/** Fila normalizada: sale del tablero o del borrador en edición. */
interface Fila {
  key: string;
  equipoId: number | null;
  numero: string;
  pedido: IdPendiente["pedido"];
  producto: IdPendiente["producto"];
  fecha: string | null;
  plan: number;
  proc: number;
  conforme: number;
  saldo: number;
  linea?: LineaBorrador;
  origen?: LineaTablero;
}

const filaDeTablero = (l: LineaTablero): Fila => ({
  key: String(l.linea_id), equipoId: l.equipo?.id ?? null, numero: l.orden_produccion.numero, pedido: l.pedido, producto: l.producto,
  fecha: l.fecha_programada, plan: num(l.kg_plan), proc: num(l.kg_procesados), conforme: num(l.kg_conformes), saldo: num(l.kg_saldo), origen: l,
});

const filaDeBorrador = (l: LineaBorrador): Fila => ({
  key: l.key, equipoId: l.equipo, numero: l.numero, pedido: l.info.pedido, producto: l.info.producto, fecha: l.fecha,
  plan: kgDe(l), proc: l.procesado, conforme: l.conforme, saldo: Math.max(kgDe(l) - l.conforme, 0), linea: l,
});

const avance = (filas: Fila[]) => {
  const plan = filas.reduce((s, f) => s + f.plan, 0);
  return plan > 0 ? (filas.reduce((s, f) => s + Math.min(f.conforme, f.plan), 0) / plan) * 100 : null;
};
const suma = (filas: Fila[], campo: "plan" | "proc" | "saldo") => kgTexto(filas.reduce((s, f) => s + f[campo], 0));

export function ProgramaTrabajo({ maquinas, grupos, borrador, onChange, onSoltar, onAvance, lunes, hoy, puntos, cargando }: {
  maquinas: MaquinaArea[];
  grupos: GrupoMaquina[];
  /** Con borrador se edita; sin él se muestran los grupos. */
  borrador?: LineaBorrador[];
  onChange: (borrador: LineaBorrador[]) => void;
  /** ID pendientes soltados sobre una máquina. */
  onSoltar: (ids: number[], equipoId: number) => void;
  onAvance: (linea: LineaTablero) => void;
  lunes: string;
  hoy: string;
  puntos: Punto[];
  cargando: boolean;
}) {
  const [sobre, setSobre] = useState<string | null>(null);
  const editando = Boolean(borrador);
  const filas = borrador ? borrador.map(filaDeBorrador) : grupos.flatMap(g => g.lineas.map(filaDeTablero));
  const sinMaquina = filas.filter(f => !maquinas.some(m => m.id === f.equipoId));
  const bloques: Array<{ key: string; maquina: MaquinaArea | null; filas: Fila[] }> = [
    ...maquinas.map(m => ({ key: String(m.id), maquina: m, filas: filas.filter(f => f.equipoId === m.id) })),
    ...(sinMaquina.length ? [{ key: "sin", maquina: null, filas: sinMaquina }] : []),
  ];
  const dias = Array.from({ length: 7 }, (_, i) => addDays(lunes, i));
  const editar = (key: string, cambio: Partial<LineaBorrador>) => onChange(borrador!.map(l => (l.key === key ? { ...l, ...cambio } : l)));
  const marcado = new Set(puntos.map(p => p.key));

  /** Cada máquina recibe ID pendientes o líneas movidas desde otra máquina. */
  const soltarEn = (clave: string, maquina: MaquinaArea | null) => (editando && maquina ? {
    onDragOver: (e: DragEvent) => {
      e.preventDefault();
      // Debe coincidir con effectAllowed del origen o el navegador no dispara «drop».
      e.dataTransfer.dropEffect = e.dataTransfer.effectAllowed === "move" ? "move" : "copy";
      if (sobre !== clave) setSobre(clave);
    },
    onDragLeave: (e: DragEvent) => {
      if (!e.currentTarget.contains(e.relatedTarget as Node | null)) setSobre(s => (s === clave ? null : s));
    },
    onDrop: (e: DragEvent) => {
      e.preventDefault();
      setSobre(null);
      const dato = e.dataTransfer.getData("text/plain");
      if (dato.startsWith(ARRASTRE_LINEA)) editar(dato.slice(ARRASTRE_LINEA.length), { equipo: maquina.id });
      if (dato.startsWith(ARRASTRE_IDS)) {
        const ids = dato.slice(ARRASTRE_IDS.length).split(",").map(Number).filter(Boolean);
        if (ids.length) onSoltar(ids, maquina.id);
      }
    },
  } : {});

  return (
    <section className="pid-card pse-programa" aria-label="Programa por máquina">
      <div className="pse-card-head">
        <h2>Programa por máquina</h2>
        {editando && <small>Arrastra un ID pendiente a su máquina o márcalo y asígnalo</small>}
      </div>
      {maquinas.length === 0 && <p className="pse-vacio">Esta área no tiene máquinas. Regístralas en «Máquinas y límites».</p>}
      {cargando ? <p className="pse-vacio">Cargando…</p> : bloques.length > 0 && (
        <div className="pid-scroll">
          <table className={`pse-tabla${editando ? " edita" : ""}`}>
            <thead>
              <tr>
                <th>ID / pedido</th>
                <th>Producto · cliente</th>
                <th>Entrega</th>
                <th className="n">Plan kg</th>
                {editando
                  ? <><th>Máquina</th><th>Día</th><th className="n">Orden</th></>
                  : <><th className="n">Hecho kg</th><th className="n">Saldo kg</th><th className="n">Avance</th></>}
              </tr>
            </thead>
            {bloques.map(({ key, maquina, filas: suyas }) => {
              const carga = maquina && cargaDe(maquina, suyas.map(f => ({ kg: f.plan, material: f.producto?.material })));
              const llena = carga !== null && excede(carga);
              return (
                <tbody key={key} aria-label={maquina?.codigo ?? "Sin máquina"} className={sobre === key ? "sobre" : undefined} {...soltarEn(key, maquina)}>
                  <tr className={`maq${llena ? " llena" : ""}`}>
                    <th colSpan={3} scope="rowgroup">
                      <span>
                        <b>{maquina?.codigo ?? "Sin máquina"}</b>
                        <small>{suyas.length ? `${suyas.length} ID` : "Libre"}</small>
                        {carga?.dias != null && (
                          <><i className="pse-carga"><i style={{ width: `${Math.min(100, (carga.dias / 7) * 100)}%` }} /></i><em>{cargaTexto(carga)}</em></>
                        )}
                      </span>
                    </th>
                    <td className="n plan" data-t="Plan">{suma(suyas, "plan")}</td>
                    {editando
                      ? <td colSpan={3} className="n caben">{carga && cabenTexto(carga)}</td>
                      : (
                        <>
                          <td className="n" data-t="Hecho">{suma(suyas, "proc")}</td>
                          <td className="n" data-t="Saldo">{suma(suyas, "saldo")}</td>
                          <td className="n" data-t="Avance">{fmtPct(avance(suyas))}</td>
                        </>
                      )}
                  </tr>
                  {suyas.map((f, i) => (
                    <tr key={f.key}>
                      <td
                        className={`id${f.linea && !f.linea.terminado ? " prg-draggable" : ""}`}
                        draggable={f.linea && !f.linea.terminado ? true : undefined}
                        title={f.linea && !f.linea.terminado ? "Arrástralo a otra máquina" : undefined}
                        onDragStart={f.linea && (e => {
                          e.dataTransfer.setData("text/plain", `${ARRASTRE_LINEA}${f.key}`);
                          e.dataTransfer.effectAllowed = "move";
                        })}
                      >
                        {f.origen
                          ? <button type="button" className="pid-link" aria-label={`Avance productivo de ${f.numero}`} onClick={() => onAvance(f.origen!)}>{f.numero}</button>
                          : <b>{f.numero}</b>}
                        <small>{f.pedido?.numero ?? "—"}</small>
                      </td>
                      <td className="prod">
                        {f.producto?.nombre ?? "Producto"}
                        <small>{detalleDe(f)}</small>
                        {f.linea?.terminado && <small>Área terminada</small>}
                        {!editando && f.fecha && <small>Para el {fechaCorta(f.fecha)}</small>}
                      </td>
                      <td className="entrega"><Entrega fecha={entregaDe(f)} hoy={hoy} lunes={lunes} /></td>
                      {f.linea ? (
                        <>
                          <td className="kg">
                            <input
                              className={`pid-input${marcado.has(`kg-${f.key}`) ? " mal" : ""}`}
                              inputMode="decimal"
                              aria-label={`Kg de ${f.numero}`}
                              aria-invalid={marcado.has(`kg-${f.key}`)}
                              value={f.linea.cantidad}
                              disabled={f.linea.terminado}
                              title={f.linea.terminado ? TERMINADO : undefined}
                              onChange={e => editar(f.key, { cantidad: e.target.value })}
                            />
                            {f.proc > 0 && <small>Hecho {kgTexto(f.proc)}</small>}
                          </td>
                          <td className="maquina">
                            <select
                              className="pid-select"
                              aria-label={`Máquina de ${f.numero}`}
                              value={f.linea.equipo}
                              disabled={f.linea.terminado}
                              title={f.linea.terminado ? TERMINADO : undefined}
                              onChange={e => editar(f.key, { equipo: Number(e.target.value) })}
                            >
                              {!maquina && <option value={f.linea.equipo}>Elegir</option>}
                              {maquinas.map(m => <option key={m.id} value={m.id}>{m.codigo}</option>)}
                            </select>
                          </td>
                          <td className="dia">
                            <select
                              className={`pid-select${marcado.has(`dia-${f.key}`) ? " ojo" : ""}`}
                              aria-label={`Día de ${f.numero}`}
                              value={f.fecha ?? ""}
                              onChange={e => editar(f.key, { fecha: e.target.value || null })}
                            >
                              <option value="">Semana</option>
                              {dias.map(d => <option key={d} value={d}>{fechaCorta(d).split(" ").slice(0, 2).join(" ")}</option>)}
                            </select>
                          </td>
                          <td className="n orden">
                            <span>
                              <button type="button" className="pse-ico" aria-label={`Subir ${f.numero}`} disabled={i === 0} onClick={() => onChange(mover(borrador!, f.key, -1))}><ArrowUp /></button>
                              <button type="button" className="pse-ico" aria-label={`Bajar ${f.numero}`} disabled={i === suyas.length - 1} onClick={() => onChange(mover(borrador!, f.key, 1))}><ArrowDown /></button>
                              <button type="button" className="pse-ico quitar" aria-label={`Quitar ${f.numero}`} onClick={() => onChange(borrador!.filter(l => l.key !== f.key))}><X /></button>
                            </span>
                          </td>
                        </>
                      ) : (
                        <>
                          <td className="n" data-t="Plan">{kgTexto(f.plan)}</td>
                          <td className="n" data-t="Hecho">{kgTexto(f.proc)}<Rechazado kg={f.proc - f.conforme} /></td>
                          <td className="n" data-t="Saldo">{kgTexto(f.saldo)}</td>
                          <td className="n" data-t="Avance">{fmtPct(f.origen!.avance_plan)}</td>
                        </>
                      )}
                    </tr>
                  ))}
                </tbody>
              );
            })}
          </table>
        </div>
      )}
    </section>
  );
}
