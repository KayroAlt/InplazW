/** Bloques secundarios de Programación: integral, consolidado, archivo y versión anterior. */
import { Fragment, useState } from "react";
import { ChevronDown, ChevronRight } from "lucide-react";

import { ProgramaTrabajo } from "./ProgramaTrabajo";
import { Rechazado } from "./Rechazado";
import {
  addDays,
  consolidadoMateriales,
  etiquetaCronograma,
  fmt,
  fmtBs,
  fmtPct,
  num,
  semanaIso,
} from "../programacion.model";
import type {
  AreaConMaquinas,
  CronogramaListado,
  LineaTablero,
  TableroIntegral,
  VersionCronograma,
} from "../programacion.types";

/* ------------------------------------------------------------------ */

export function IntegralTabla({ integral, areas, onCargar, onAvance }: {
  integral: TableroIntegral | undefined;
  areas: AreaConMaquinas[];
  onCargar: (areaId: number) => void;
  onAvance?: (linea: LineaTablero) => void;
}) {
  const [abiertas, setAbiertas] = useState<Set<number>>(new Set());
  const toggle = (id: number) => setAbiertas(s => {
    const n = new Set(s);
    if (n.has(id)) n.delete(id);
    else n.add(id);
    return n;
  });
  return (
    <section className="pid-card prg-card" aria-label="Cronograma integral">
      <div className="prg-card-head"><h2>Cronograma integral · Área → máquina → ID</h2></div>
      <div className="pid-scroll">
        <table className="pid-table prg-table">
          <thead>
            <tr>
              <th className="left">Área</th>
              <th className="left">Cronograma / versión</th>
              <th className="left">Estado</th>
              <th>ID</th>
              <th>Kg plan</th>
              <th>Kg procesados</th>
              <th>Kg saldo</th>
              <th>Cumplimiento</th>
              <th>Bs ID</th>
            </tr>
          </thead>
          <tbody>
            {areas.map(area => {
              const t = integral?.areas.find(a => a.cronograma.area?.id === area.id);
              const abierta = abiertas.has(area.id);
              return (
                <Fragment key={area.id}>
                  <tr className="prg-group">
                    <td className="left">
                      <button type="button" className="pid-link" aria-expanded={abierta} disabled={!t} onClick={() => toggle(area.id)}>
                        {t ? (abierta ? <ChevronDown size={13} /> : <ChevronRight size={13} />) : null} {area.nombre}
                      </button>
                    </td>
                    <td className="left">
                      {t ? (
                        <span className="prg-row">
                          {etiquetaCronograma(t.cronograma)}
                          <button type="button" className="pid-btn mini" onClick={() => onCargar(area.id)}>Cargar</button>
                        </span>
                      ) : <span className="prg-chip none">Sin cronograma publicado</span>}
                    </td>
                    <td className="left">{t?.cronograma.estado_visual_label ?? "—"}</td>
                    <td>{t?.totales.ids ?? 0}</td>
                    <td>{fmt(t?.totales.kg_plan ?? 0)}</td>
                    <td>{fmt(t?.totales.kg_procesados ?? 0)}</td>
                    <td>{fmt(t?.totales.kg_saldo ?? 0)}</td>
                    <td>{fmtPct(t?.totales.cumplimiento ?? null)}</td>
                    <td>{fmtBs(t?.totales.monto_bs ?? 0)}</td>
                  </tr>
                  {t && abierta && (
                    <tr>
                      <td colSpan={9} className="pid-panel-cell">
                        <ProgramaTrabajo maquinas={area.maquinas} grupos={t.maquinas} compacto onAvance={onAvance} />
                      </td>
                    </tr>
                  )}
                </Fragment>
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
    <section className="pid-card prg-card" aria-label="Consolidado de materiales" style={{ marginBottom: 12 }}>
      <div className="prg-card-head"><h2>Consolidado de materiales</h2></div>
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
    </section>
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
    <section className="pid-card prg-card" aria-label="Archivo de cronogramas y versiones" style={{ marginBottom: 12 }}>
      <div className="prg-card-head"><h2>Archivo de cronogramas y versiones</h2></div>
      <div className="prg-row" style={{ marginBottom: 6 }}>
        <select className="pid-select" aria-label="Alcance" value={alcance} onChange={e => setAlcance(e.target.value as "semana" | "mes")}>
          <option value="semana">Semana seleccionada</option>
          <option value="mes">Mes visible</option>
        </select>
        <select className="pid-select" aria-label="Área" value={area} onChange={e => setArea(e.target.value ? Number(e.target.value) : "")}>
          <option value="">Todas las áreas</option>
          {areas.map(a => <option key={a.id} value={a.id}>{a.nombre}</option>)}
        </select>
        <input className="pid-input" style={{ flex: 1 }} type="search" placeholder="Buscar cronograma, semana o fecha" aria-label="Buscar cronograma" value={busqueda} onChange={e => setBusqueda(e.target.value)} />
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
                    <button type="button" className="pid-btn mini" onClick={() => onCargar(c)}>Cargar</button>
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
    </section>
  );
}

/* ------------------------------------------------------------------ */

export function VersionAnterior({ version, onVolver }: { version: VersionCronograma; onVolver: () => void }) {
  const total = version.lineas.reduce((s, l) => s + num(l.cantidad_programada), 0);
  return (
    <section className="pid-card prg-card" aria-label={`Versión V${version.version}`}>
      <div className="prg-card-head">
        <h2>Versión V{version.version} · sustituida</h2>
        <button type="button" className="pid-btn mini" onClick={onVolver}>Volver a la versión vigente</button>
      </div>
      <div className="pid-banner">
        Reprogramada el {new Date(version.fecha).toLocaleString("es-BO")}{version.usuario ? ` por ${version.usuario}` : ""}. Motivo: {version.motivo}
      </div>
      <div className="pid-scroll">
        <table className="pid-table prg-table">
          <thead>
            <tr>
              <th className="left">#</th>
              <th className="left">ID</th>
              <th className="left">Máquina</th>
              <th className="left">Día</th>
              <th>Plan kg</th>
            </tr>
          </thead>
          <tbody>
            {version.lineas.map(l => (
              <tr key={`${l.orden_produccion}-${l.posicion}`} className="pid-row">
                <td className="left">{l.posicion}</td>
                <td className="left"><b>{l.numero}</b></td>
                <td className="left">{l.equipo_codigo ?? "—"}</td>
                <td className="left">{l.fecha_programada ?? "Semana"}</td>
                <td>{fmt(l.cantidad_programada)}</td>
              </tr>
            ))}
            <tr className="prg-total">
              <td className="left" colSpan={4}>TOTAL · {version.lineas.length} ID</td>
              <td>{fmt(total)}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>
  );
}
