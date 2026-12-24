import { Fragment, useState, type DragEvent, type ReactNode } from "react";
import { ArrowDown, ArrowLeft, ArrowUp, ChevronDown, ChevronRight, GripVertical, X } from "lucide-react";

import {
  DIAS_CORTOS,
  addDays,
  fmt,
  fmtBs,
  fmtPct,
  mover,
  num,
  parseIso,
  type LineaBorrador,
} from "../programacion.model";
import type { GrupoMaquina, LineaTablero, Maquina } from "../programacion.types";
import { Rechazado } from "./Rechazado";

/** Fila normalizada para mostrar (sale del tablero o del borrador en edición). */
interface Fila {
  key: string;
  equipoId: number | null;
  numero: string;
  pedido: string;
  cliente: string;
  producto: string;
  medida: string;
  material: string;
  fecha: string | null;
  plan: number;
  proc: number;
  conforme: number;
  saldo: number;
  avancePlan: number | null;
  avanceId: number | null;
  importe: number | null;
  /** Línea original del tablero (solo lectura). */
  origen?: LineaTablero;
}

/** Datos que viajan al arrastrar: IDs pendientes o una línea del borrador. */
export const ARRASTRE_IDS = "ids:";
const ARRASTRE_LINEA = "linea:";
const TERMINADO = "El área ya terminó con este ID: puedes conservarlo o quitarlo.";

function filaDeTablero(l: LineaTablero): Fila {
  return {
    origen: l,
    key: String(l.linea_id),
    equipoId: l.equipo?.id ?? null,
    numero: l.orden_produccion.numero,
    pedido: l.pedido?.numero ?? "—",
    cliente: l.pedido?.cliente ?? "",
    producto: l.producto?.nombre ?? "Producto",
    medida: l.producto?.medida ?? "",
    material: l.producto?.material ?? "",
    fecha: l.fecha_programada,
    plan: num(l.kg_plan),
    proc: num(l.kg_procesados),
    conforme: num(l.kg_conformes),
    saldo: num(l.kg_saldo),
    avancePlan: l.avance_plan,
    avanceId: l.avance_id,
    importe: l.importe_bs === null ? null : num(l.importe_bs),
  };
}

function filaDeBorrador(l: LineaBorrador): Fila {
  const plan = num(String(l.cantidad).replace(",", "."));
  return {
    key: l.key,
    equipoId: l.equipo,
    numero: l.numero,
    pedido: l.info.pedido?.numero ?? "—",
    cliente: l.info.pedido?.cliente ?? "",
    producto: l.info.producto?.nombre ?? "Producto",
    medida: l.info.producto?.medida ?? "",
    material: l.info.producto?.material ?? "",
    fecha: l.fecha,
    plan,
    proc: l.procesado,
    conforme: l.conforme,
    saldo: Math.max(plan - l.conforme, 0),
    avancePlan: plan > 0 ? Math.min(100, (Math.min(l.conforme, plan) / plan) * 100) : null,
    avanceId: l.info.avance_id,
    importe: l.info.importe_bs === null ? null : num(l.info.importe_bs),
  };
}

function totales(filas: Fila[]) {
  const plan = filas.reduce((s, f) => s + f.plan, 0);
  const conformePlan = filas.reduce((s, f) => s + Math.min(f.conforme, f.plan), 0);
  return {
    ids: new Set(filas.map(f => f.numero)).size,
    plan,
    proc: filas.reduce((s, f) => s + f.proc, 0),
    saldo: filas.reduce((s, f) => s + f.saldo, 0),
    cumplimiento: plan > 0 ? (conformePlan / plan) * 100 : null,
    monto: filas.reduce((s, f) => s + (f.importe ?? 0), 0),
  };
}

function diaCorto(iso: string) {
  const d = parseIso(iso);
  return `${DIAS_CORTOS[(d.getDay() + 6) % 7].toLowerCase()} ${d.getDate()}`;
}

function Barra({ value }: { value: number | null }) {
  const pct = Math.max(0, Math.min(100, value ?? 0));
  return (
    <div className="pid-prog">
      <div className="pid-track"><i className={pct >= 100 ? "done" : ""} style={{ width: `${pct}%` }} /></div>
      <small>{value === null ? "—" : fmtPct(value)}</small>
    </div>
  );
}

interface ProgramaTrabajoProps {
  maquinas: Maquina[];
  /** Lectura: grupos del tablero. */
  grupos?: GrupoMaquina[];
  /** Edición: líneas del borrador. */
  borrador?: LineaBorrador[];
  onChange?: (borrador: LineaBorrador[]) => void;
  /** Lunes de la semana (para elegir el día opcional). */
  lunes?: string;
  seleccionados?: number;
  onAsignar?: (equipoId: number) => void;
  titulo?: string;
  compacto?: boolean;
  acciones?: ReactNode;
  /** Lectura: abre el reporte «Avance productivo» del ID. */
  onAvance?: (linea: LineaTablero) => void;
  /** Edición: IDs pendientes soltados sobre una máquina. */
  onSoltar?: (ids: number[], equipoId: number) => void;
}

export function ProgramaTrabajo({
  maquinas, grupos, borrador, onChange, lunes, seleccionados = 0, onAsignar, titulo = "Programa de trabajo", compacto = false, acciones,
  onAvance, onSoltar,
}: ProgramaTrabajoProps) {
  const editando = Boolean(borrador && onChange);
  const conAvance = !editando && Boolean(onAvance);
  const [destinoArrastre, setDestinoArrastre] = useState<string | null>(null);
  const filas: Fila[] = editando ? borrador!.map(filaDeBorrador) : (grupos ?? []).flatMap(g => g.lineas.map(filaDeTablero));
  const [cerradas, setCerradas] = useState<Set<string>>(new Set());

  const ids = maquinas.map(m => m.id);
  const huerfanas = filas.filter(f => f.equipoId === null || !ids.includes(f.equipoId));
  const bloques: Array<{ key: string; maquina: Maquina | null; filas: Fila[] }> = [
    ...maquinas.map(m => ({ key: String(m.id), maquina: m, filas: filas.filter(f => f.equipoId === m.id) })),
    ...(huerfanas.length ? [{ key: "sin", maquina: null, filas: huerfanas }] : []),
  ];

  const todasAbiertas = bloques.every(b => !cerradas.has(b.key));
  const toggle = (key: string) => setCerradas(c => {
    const n = new Set(c);
    if (n.has(key)) n.delete(key);
    else n.add(key);
    return n;
  });

  const editar = (key: string, cambio: Partial<LineaBorrador>) =>
    onChange?.(borrador!.map(l => (l.key === key ? { ...l, ...cambio } : l)));

  const total = totales(filas);
  const dias = lunes ? Array.from({ length: 7 }, (_, i) => addDays(lunes, i)) : [];

  /** Cada máquina recibe IDs pendientes o líneas movidas desde otra máquina. */
  const soltarEn = (bloque: { key: string; maquina: Maquina | null }) => (editando && bloque.maquina ? {
    onDragOver: (e: DragEvent) => {
      e.preventDefault();
      // Debe coincidir con effectAllowed del origen o el navegador no dispara «drop».
      e.dataTransfer.dropEffect = e.dataTransfer.effectAllowed === "move" ? "move" : "copy";
      if (destinoArrastre !== bloque.key) setDestinoArrastre(bloque.key);
    },
    onDragLeave: (e: DragEvent) => {
      if (!e.currentTarget.contains(e.relatedTarget as Node | null)) setDestinoArrastre(d => (d === bloque.key ? null : d));
    },
    onDrop: (e: DragEvent) => {
      e.preventDefault();
      setDestinoArrastre(null);
      const dato = e.dataTransfer.getData("text/plain");
      const equipo = bloque.maquina!.id;
      if (dato.startsWith(ARRASTRE_LINEA)) {
        editar(dato.slice(ARRASTRE_LINEA.length), { equipo });
      } else if (dato.startsWith(ARRASTRE_IDS)) {
        const ids = dato.slice(ARRASTRE_IDS.length).split(",").map(Number).filter(Number.isFinite);
        if (ids.length) onSoltar?.(ids, equipo);
      }
    },
  } : {});
  const columnas = 7 + (editando || conAvance ? 1 : 0);

  return (
    <section className={compacto ? "" : "pid-card prg-card"} aria-label={titulo}>
      {!compacto && (
        <div className="prg-card-head">
          <h2>{titulo}</h2>
          <div className="prg-row">
            <button type="button" className="pid-btn mini" onClick={() => setCerradas(todasAbiertas ? new Set(bloques.map(b => b.key)) : new Set())}>
              Expandir / contraer
            </button>
            {acciones}
          </div>
        </div>
      )}
      <div className="pid-scroll">
        <table className="pid-table prg-table">
          <thead>
            <tr>
              <th className="left">Máquina / ID</th>
              <th className="left">Producto · cliente · medida · material</th>
              <th>Plan kg</th>
              <th>Proc. kg</th>
              <th>Saldo kg</th>
              <th className="left">Av. ID</th>
              <th>Bs ID</th>
              {(editando || conAvance) && <th>Acciones</th>}
            </tr>
          </thead>
          <tbody>
            {bloques.map(bloque => {
              const t = totales(bloque.filas);
              const abierta = !cerradas.has(bloque.key);
              return (
                <Fragment key={bloque.key}>
                  <tr className={`prg-group${destinoArrastre === bloque.key ? " prg-drop-over" : ""}`} {...soltarEn(bloque)}>
                    <td className="left" colSpan={2}>
                      <span className="prg-group-name">
                        <button type="button" className="pid-link" aria-expanded={abierta} onClick={() => toggle(bloque.key)}>
                          {abierta ? <ChevronDown size={13} /> : <ChevronRight size={13} />} {bloque.maquina ? bloque.maquina.codigo : "Sin máquina"}
                        </button>
                        <small>· {t.ids} ID</small>
                        {editando && bloque.maquina && (
                          <button
                            type="button"
                            className="prg-assign"
                            disabled={!seleccionados}
                            title={seleccionados ? `Asignar ${seleccionados} ID a ${bloque.maquina.codigo}` : "Marca IDs en la lista de pendientes"}
                            aria-label={`Asignar selección a ${bloque.maquina.codigo}`}
                            onClick={() => onAsignar?.(bloque.maquina!.id)}
                          >
                            <ArrowLeft />
                          </button>
                        )}
                      </span>
                    </td>
                    <td>{fmt(t.plan)}</td>
                    <td>{fmt(t.proc)}</td>
                    <td>{fmt(t.saldo)}</td>
                    <td className="prg-av">{t.cumplimiento === null ? "—" : fmtPct(t.cumplimiento)}<small>plan</small></td>
                    <td>{fmtBs(t.monto)}</td>
                    {(editando || conAvance) && <td />}
                  </tr>
                  {abierta && editando && bloque.maquina && bloque.filas.length === 0 && (
                    <tr className={`prg-drop-empty${destinoArrastre === bloque.key ? " prg-drop-over" : ""}`} {...soltarEn(bloque)}>
                      <td colSpan={columnas}>Arrastra IDs pendientes aquí o márcalos y pulsa ←</td>
                    </tr>
                  )}
                  {abierta && bloque.filas.map((f, i) => {
                    const linea = editando ? borrador!.find(l => l.key === f.key)! : null;
                    const mismas = bloque.filas.length;
                    return (
                      <tr
                        key={f.key}
                        className={`pid-row${editando ? " prg-edit-row" : ""}${destinoArrastre === bloque.key ? " prg-drop-over" : ""}`}
                        {...soltarEn(bloque)}
                      >
                        <td className="prg-idcell">
                          {editando && !linea!.terminado && (
                            <span
                              className="prg-grip"
                              draggable
                              title={`Arrastrar ${f.numero} a otra máquina`}
                              onDragStart={e => {
                                e.dataTransfer.setData("text/plain", `${ARRASTRE_LINEA}${f.key}`);
                                e.dataTransfer.effectAllowed = "move";
                              }}
                            >
                              <GripVertical aria-hidden="true" />
                            </span>
                          )}
                          {i + 1}.
                          <b>{f.numero}</b>
                          <span>{f.pedido}</span>
                        </td>
                        <td className="prg-prod">
                          <b>{f.producto}</b>
                          {f.cliente && <>{f.cliente}<br /></>}
                          {[f.medida, f.material.toUpperCase()].filter(Boolean).join(" · ") || "—"}
                          {linea?.terminado && <><br />Área terminada</>}
                          {!editando && f.fecha && <><br />Día: {diaCorto(f.fecha)}</>}
                        </td>
                        <td>
                          {editando ? (
                            <input
                              className="pid-input prg-input-kg"
                              inputMode="decimal"
                              aria-label={`Kg plan del ID ${f.numero}`}
                              value={linea!.cantidad}
                              disabled={linea!.terminado}
                              title={linea!.terminado ? TERMINADO : undefined}
                              onChange={e => editar(f.key, { cantidad: e.target.value })}
                            />
                          ) : fmt(f.plan)}
                        </td>
                        <td className={f.plan > 0 && f.conforme >= f.plan ? "prg-good" : ""}>{fmt(f.proc)}<Rechazado kg={f.proc - f.conforme} /></td>
                        <td>{fmt(f.saldo)}</td>
                        <td className="prg-av">
                          {conAvance && f.origen ? (
                            <button type="button" className="prg-bar-btn" title="Ver avance productivo" onClick={() => onAvance!(f.origen!)}>
                              <Barra value={f.avanceId} />
                            </button>
                          ) : <Barra value={f.avanceId} />}
                          <small>Plan {fmtPct(f.avancePlan)}</small>
                        </td>
                        <td>{f.importe === null ? "—" : fmtBs(f.importe)}</td>
                        {conAvance && (
                          <td>
                            {f.origen && (
                              <button type="button" className="pid-btn mini" aria-label={`Avance productivo de ${f.numero}`} onClick={() => onAvance!(f.origen!)}>
                                Avance productivo
                              </button>
                            )}
                          </td>
                        )}
                        {editando && <td>
                          {editando ? (
                            <div className="prg-actions">
                              <button type="button" className="prg-icon-btn" aria-label={`Subir ${f.numero}`} disabled={i === 0} onClick={() => onChange!(mover(borrador!, f.key, -1))}><ArrowUp /></button>
                              <button type="button" className="prg-icon-btn" aria-label={`Bajar ${f.numero}`} disabled={i === mismas - 1} onClick={() => onChange!(mover(borrador!, f.key, 1))}><ArrowDown /></button>
                              <button type="button" className="prg-icon-btn danger" aria-label={`Quitar ${f.numero}`} onClick={() => onChange!(borrador!.filter(l => l.key !== f.key))}><X /></button>
                              <select
                                className="pid-select prg-input-sm"
                                aria-label={`Máquina del ID ${f.numero}`}
                                value={linea!.equipo}
                                disabled={linea!.terminado}
                                title={linea!.terminado ? TERMINADO : undefined}
                                onChange={e => editar(f.key, { equipo: Number(e.target.value) })}
                              >
                                {maquinas.map(m => <option key={m.id} value={m.id}>{m.codigo}</option>)}
                              </select>
                              <select
                                className="pid-select prg-input-sm"
                                aria-label={`Día del ID ${f.numero}`}
                                value={linea!.fecha ?? ""}
                                onChange={e => editar(f.key, { fecha: e.target.value || null })}
                              >
                                <option value="">Semana</option>
                                {dias.map(d => <option key={d} value={d}>{diaCorto(d)}</option>)}
                              </select>
                            </div>
                          ) : null}
                        </td>}
                      </tr>
                    );
                  })}
                </Fragment>
              );
            })}
            <tr className="prg-total">
              <td className="left" colSpan={2}>TOTAL · {total.ids} ID únicos</td>
              <td>{fmt(total.plan)}</td>
              <td>{fmt(total.proc)}</td>
              <td>{fmt(total.saldo)}</td>
              <td className="prg-av">{total.cumplimiento === null ? "—" : fmtPct(total.cumplimiento)}<small>plan</small></td>
              <td>{fmtBs(total.monto)}</td>
              {(editando || conAvance) && <td />}
            </tr>
          </tbody>
        </table>
      </div>
      {!compacto && (
        <p className="prg-note">
          {editando ? "Arrastra un ID pendiente a una máquina, o una fila a otra máquina para moverla. " : ""}
          Kg PROC.: producción registrada del ID en el área durante la semana (lunes 07:00 a lunes 07:00). Avance ID: ruta integral.
          Monto ID: valor comercial prorrateado por la cantidad del ID.
        </p>
      )}
    </section>
  );
}
