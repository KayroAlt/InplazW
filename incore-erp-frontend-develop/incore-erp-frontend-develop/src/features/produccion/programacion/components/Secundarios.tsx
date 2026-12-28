/** Bloques secundarios de «Plan semanal»: todas las áreas, materiales, archivo y versiones. */
import { Fragment, useState } from "react";
import { ChevronDown, ChevronRight } from "lucide-react";

import { Rechazado } from "./Rechazado";
import {
  addDays,
  consolidadoMateriales,
  cronogramaDeSemana,
  etiquetaCronograma,
  fmt,
  fmtBs,
  fmtPct,
  kgTexto,
  num,
  semanaIso,
  tonoEstado,
} from "../programacion.model";
import { ESTADO_CORTO } from "../plan-semanal.model";
import type {
  AreaConMaquinas,
  Cronograma,
  CronogramaListado,
  LineaTablero,
  TableroIntegral,
  VersionCronograma,
} from "../programacion.types";

/* ------------------------------------------------------------------ */

export function TodasLasAreas({ areas, integral, lista, lunes, onAbrir }: {
  areas: AreaConMaquinas[];
  integral: TableroIntegral | undefined;
  lista: CronogramaListado[];
  lunes: string;
  onAbrir: (areaId: number) => void;
}) {
  return (
    <section className="pid-card pse-programa" aria-label="Todas las áreas">
      <div className="pse-card-head"><h2>Todas las áreas</h2></div>
      <div className="pid-scroll">
        <table className="pse-tabla areas">
          <thead>
            <tr>
              <th>Área</th>
              <th>Cronograma</th>
              <th>Estado</th>
              <th className="n">ID</th>
              <th className="n">Plan kg</th>
              <th className="n">Hecho kg</th>
              <th className="n">Saldo kg</th>
              <th className="n">Cumplimiento</th>
              <th className="n">Sin programar kg</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {areas.map(a => {
              const c = cronogramaDeSemana(lista, a.id, lunes);
              const t = integral?.areas.find(x => x.cronograma.area?.id === a.id)?.totales;
              return (
                <tr key={a.id}>
                  <td className="id"><b>{a.nombre}</b></td>
                  <td className="prod">{c ? etiquetaCronograma(c) : "—"}</td>
                  <td className="entrega">
                    <span className={`prg-chip ${c ? tonoEstado(c.estado_visual) : "none"}`}>{c ? ESTADO_CORTO[c.estado_visual] : "Sin plan"}</span>
                  </td>
                  <td className="n" data-t="ID">{t?.ids ?? 0}</td>
                  <td className="n" data-t="Plan">{kgTexto(t?.kg_plan ?? 0)}</td>
                  <td className="n" data-t="Hecho">{kgTexto(t?.kg_procesados ?? 0)}</td>
                  <td className="n" data-t="Saldo">{kgTexto(t?.kg_saldo ?? 0)}</td>
                  <td className="n" data-t="Cumplim.">{fmtPct(t?.cumplimiento)}</td>
                  <td className="n" data-t="Sin progr.">{kgTexto(integral?.cartera.find(x => x.area === a.id)?.kg_libres ?? 0)}</td>
                  <td className="n abrir"><button type="button" className="pid-btn" aria-label={`Abrir ${a.nombre}`} onClick={() => onAbrir(a.id)}>Abrir</button></td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </section>
  );
}

/* ------------------------------------------------------------------ */

export function ConsolidadoMateriales({ lineas, onAvance }: { lineas: LineaTablero[]; onAvance?: (linea: LineaTablero) => void }) {
  const [abiertos, setAbiertos] = useState<Set<string>>(new Set());
  const filas = consolidadoMateriales(lineas);
  const total = {
    ids: new Set(lineas.map(l => l.orden_produccion.id)).size,
    plan: filas.reduce((s, f) => s + f.kgPlan, 0),
    proc: filas.reduce((s, f) => s + f.kgProc, 0),
    saldo: filas.reduce((s, f) => s + f.kgSaldo, 0),
    monto: filas.reduce((s, f) => s + f.monto, 0),
  };
  const toggle = (m: string) => setAbiertos(s => {
    const n = new Set(s);
    if (n.has(m)) n.delete(m);
    else n.add(m);
    return n;
  });
  return (
    <>
      <div className="pid-scroll">
        <table className="pid-table prg-table">
          <thead>
            <tr>
              <th className="left">Material / ID</th>
              <th className="left">Cliente</th>
              <th className="left">Producto</th>
              <th className="left">Medida</th>
              <th>Kg plan</th>
              <th>Kg proc.</th>
              <th>Kg saldo</th>
              <th>Monto ID Bs</th>
              <th>Avance integral</th>
              {onAvance && <th>Acción</th>}
            </tr>
          </thead>
          <tbody>
            {filas.length === 0 && <tr><td colSpan={onAvance ? 10 : 9} className="pid-empty">Sin IDs programados.</td></tr>}
            {filas.map(f => (
              <Fragment key={f.material}>
                <tr className="prg-group">
                  <td className="left" colSpan={4}>
                    <button type="button" className="pid-link" aria-expanded={abiertos.has(f.material)} onClick={() => toggle(f.material)}>
                      {abiertos.has(f.material) ? <ChevronDown size={13} /> : <ChevronRight size={13} />} {f.material}
                    </button>{" "}
                    <small>· {f.ids} ID</small>
                  </td>
                  <td>{fmt(f.kgPlan)}</td>
                  <td>{fmt(f.kgProc)}</td>
                  <td>{fmt(f.kgSaldo)}</td>
                  <td>{fmtBs(f.monto)}</td>
                  <td>{fmtPct(f.avance)}</td>
                  {onAvance && <td />}
                </tr>
                {abiertos.has(f.material) && f.lineas.map(l => (
                  <tr key={l.linea_id} className="pid-row">
                    <td className="left">{l.orden_produccion.numero} <small>{l.equipo?.codigo ?? ""}</small></td>
                    <td className="left">{l.pedido?.cliente ?? "—"}</td>
                    <td className="left">{l.producto?.nombre ?? "—"}</td>
                    <td className="left">{l.producto?.medida || "—"}</td>
                    <td>{fmt(l.kg_plan)}</td>
                    <td>{fmt(l.kg_procesados)}<Rechazado kg={num(l.kg_procesados) - num(l.kg_conformes)} /></td>
                    <td>{fmt(l.kg_saldo)}</td>
                    <td>{l.importe_bs ? fmtBs(l.importe_bs) : "—"}</td>
                    <td>{fmtPct(l.avance_id)}</td>
                    {onAvance && (
                      <td>
                        <button type="button" className="pid-btn mini" aria-label={`Avance productivo de ${l.orden_produccion.numero}`} onClick={() => onAvance(l)}>
                          Avance productivo
                        </button>
                      </td>
                    )}
                  </tr>
                ))}
              </Fragment>
            ))}
            <tr className="prg-total">
              <td className="left" colSpan={4}>TOTAL · {filas.length} materiales · {total.ids} ID únicos</td>
              <td>{fmt(total.plan)}</td>
              <td>{fmt(total.proc)}</td>
              <td>{fmt(total.saldo)}</td>
              <td>{fmtBs(total.monto)}</td>
              <td />
              {onAvance && <td />}
            </tr>
          </tbody>
        </table>
      </div>
      <p className="prg-note">Material comercial · previsión del programa, no abastecimiento técnico.</p>
    </>
  );
}

/* ------------------------------------------------------------------ */

export function ArchivoCronogramas({ lista, areas, semana, onCargar, onVer, onCola, onEvaluar }: {
  lista: CronogramaListado[];
  areas: AreaConMaquinas[];
  semana: string;
  onCargar: (c: CronogramaListado) => void;
  onVer: (c: CronogramaListado) => void;
  onCola: (c: CronogramaListado) => void;
  onEvaluar: (c: CronogramaListado) => void;
}) {
  const [alcance, setAlcance] = useState<"semana" | "mes">("semana");
  const [area, setArea] = useState<number | "">("");
  const [busqueda, setBusqueda] = useState("");
  const q = busqueda.trim().toLowerCase();
  const visibles = lista.filter(c =>
    c.area
    && (alcance === "mes" || c.fecha_inicio === semana)
    && (area === "" || c.area.id === area)
    && (!q || [c.numero, c.fecha_inicio, c.fecha_fin, c.semana_iso, c.estado_visual_label].join(" ").toLowerCase().includes(q)));
  const iso = semanaIso(semana);
  return (
    <>
      <div className="prg-row" style={{ marginBottom: 6 }}>
        <select className="pid-select" aria-label="Alcance" value={alcance} onChange={e => setAlcance(e.target.value as "semana" | "mes")}>
          <option value="semana">Semana seleccionada</option>
          <option value="mes">Mes visible</option>
        </select>
        <select className="pid-select" aria-label="Área" value={area} onChange={e => setArea(e.target.value ? Number(e.target.value) : "")}>
          <option value="">Todas las áreas</option>
          {areas.map(a => <option key={a.id} value={a.id}>{a.nombre}</option>)}
        </select>
        <input className="pid-input" style={{ flex: 1, textAlign: "left" }} type="search" placeholder="Buscar cronograma, semana o fecha" aria-label="Buscar cronograma" value={busqueda} onChange={e => setBusqueda(e.target.value)} />
      </div>
      <p className="prg-note" style={{ margin: "0 0 6px" }}>
        {alcance === "semana" ? `Semana seleccionada · Semana ${iso.semana} · ${iso.anio}` : "Cronogramas del mes visible"}
      </p>
      <div className="pid-scroll">
        <table className="pid-table prg-table">
          <thead>
            <tr>
              <th className="left">Cronograma</th>
              <th className="left">Área</th>
              <th className="left">Semana N°</th>
              <th className="left">Desde</th>
              <th className="left">Hasta</th>
              <th className="left">Versión</th>
              <th>ID</th>
              <th>Kg plan</th>
              <th className="left">Estado</th>
              <th>Acciones</th>
            </tr>
          </thead>
          <tbody>
            {visibles.length === 0 && <tr><td colSpan={10} className="pid-empty">Sin cronogramas para este filtro.</td></tr>}
            {visibles.map(c => (
              <tr key={c.id} className="pid-row">
                <td className="left"><b>N° {c.numero}</b></td>
                <td className="left">{c.area?.nombre}</td>
                <td className="left">{c.semana_iso}</td>
                <td className="left">{c.fecha_inicio}</td>
                <td className="left">{c.fecha_fin}{c.fecha_fin && <small style={{ display: "block", color: "var(--pid-muted-2)" }}>Corte {addDays(c.fecha_fin, 1).slice(8, 10)}/{addDays(c.fecha_fin, 1).slice(5, 7)} 07:00</small>}</td>
                <td className="left">V{c.version}</td>
                <td>{c.ids}</td>
                <td>{fmt(c.kg_plan)}</td>
                <td className="left">{c.estado_visual_label}{c.motivo_ultimo_cambio ? <small style={{ display: "block", color: "var(--pid-muted-2)" }}>{c.motivo_ultimo_cambio}</small> : null}</td>
                <td>
                  <span className="prg-row" style={{ justifyContent: "flex-end" }}>
                    <button type="button" className="pid-btn mini" onClick={() => onCargar(c)}>Abrir</button>
                    <button type="button" className="pid-btn mini" aria-label={`Ver cronograma N° ${c.numero}`} onClick={() => onVer(c)}>Ver cronograma</button>
                    {c.estado !== "borrador" && (
                      <>
                        <button type="button" className="pid-btn mini" aria-label={`Ver cola N° ${c.numero}`} onClick={() => onCola(c)}>Ver cola</button>
                        <button type="button" className="pid-btn mini" aria-label={`Evaluar N° ${c.numero}`} onClick={() => onEvaluar(c)}>Evaluar</button>
                      </>
                    )}
                  </span>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}

/* ------------------------------------------------------------------ */

export function VersionesCronograma({ cronograma, versiones, cargando, onVer }: {
  cronograma: Cronograma;
  versiones: VersionCronograma[];
  cargando: boolean;
  onVer: (version: number | null) => void;
}) {
  return (
    <div className="pid-scroll">
      <table className="pid-table prg-table">
        <thead>
          <tr>
            <th className="left">Versión</th>
            <th className="left">Cambiada el</th>
            <th className="left">Por</th>
            <th className="left">Motivo del cambio</th>
            <th>ID</th>
            <th>Plan kg</th>
            <th />
          </tr>
        </thead>
        <tbody>
          <tr className="pid-row">
            <td className="left"><b>V{cronograma.version}</b></td>
            <td className="left" colSpan={5}>{cronograma.estado_visual_label}, la que vale</td>
            <td><button type="button" className="pid-btn mini" aria-label={`Ver V${cronograma.version}`} onClick={() => onVer(null)}>Ver</button></td>
          </tr>
          {cargando && <tr><td colSpan={7} className="pid-empty">Cargando…</td></tr>}
          {versiones.map(v => (
            <tr key={v.version} className="pid-row">
              <td className="left"><b>V{v.version}</b></td>
              <td className="left">{new Date(v.fecha).toLocaleString("es-BO", { timeZone: "America/La_Paz" })}</td>
              <td className="left">{v.usuario ?? "—"}</td>
              <td className="left">{v.motivo || "—"}</td>
              <td>{v.lineas.length}</td>
              <td>{kgTexto(v.lineas.reduce((t, l) => t + num(l.cantidad_programada), 0))}</td>
              <td><button type="button" className="pid-btn mini" aria-label={`Ver V${v.version}`} onClick={() => onVer(v.version)}>Ver</button></td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
