/** Ventanas de consulta: «Ver cronograma», «Avance productivo» y «Evaluar». */
import { useState, type FormEvent, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { FileDown } from "lucide-react";

import { Modal } from "@/components/ui/Modal";
import { RiskSignal } from "../../pedidos-ids/RiskSignal";
import { useDocumento, useEvaluacion } from "../programacion.hooks";
import { addDays, fechaDoc, fmt, fmtBs, fmtPct, mensajeError, num } from "../programacion.model";
import { construirPdfAvance, construirPdfCronograma, construirPdfEvaluacion } from "../programacion-pdf";
import {
  avanceDeId, etapaActual, etiquetaVersion, faltaMaterial, notaEvaluacion, plazoEntrega, resumenEvaluacion,
} from "../programacion.reportes";
import type { Cronograma, IdBasico } from "../programacion.types";
import { Rechazado } from "./Rechazado";

export function Ventana({ abierta, onCerrar, titulo, subtitulo, children, pie, ancha = false, etiqueta }: {
  abierta: boolean;
  onCerrar: () => void;
  titulo: string;
  subtitulo?: string;
  children: ReactNode;
  pie?: ReactNode;
  ancha?: boolean;
  etiqueta?: string;
}) {
  /** Con algo escrito, Esc o un clic afuera no la cierran: se perdería. */
  const [escrito, setEscrito] = useState(false);
  if (!abierta && escrito) setEscrito(false);
  const alEscribir = (e: FormEvent<HTMLDivElement>) => { if ((e.target as HTMLElement).closest("form")) setEscrito(true); };
  return (
    <Modal open={abierta} onClose={onCerrar} size="xl" className={ancha ? "prg-modal-wide" : undefined} closeOnEscape={!escrito} closeOnBackdrop={!escrito}>
      <div className="pid prg pid-modal" role="document" aria-label={etiqueta ?? titulo} onInput={alEscribir}>
        <div className="pid-modal-head">
          <div>
            <h2>{titulo}</h2>
            {subtitulo && <p>{subtitulo}</p>}
          </div>
        </div>
        <div className="pid-modal-body prg-modal-body">{children}</div>
        <div className="pid-modal-foot">
          {pie}
          <button type="button" className="pid-btn" onClick={onCerrar}>Cerrar</button>
        </div>
      </div>
    </Modal>
  );
}

function Barra({ value }: { value: number | null }) {
  const pct = Math.max(0, Math.min(100, value ?? 0));
  return (
    <div className="pid-prog">
      <div className="pid-track"><i className={pct >= 100 ? "done" : ""} style={{ width: `${pct}%` }} /></div>
      <small>{fmtPct(value)}</small>
    </div>
  );
}

function Cargando({ error, cargando }: { error: unknown; cargando: boolean }) {
  if (error) return <div className="pid-banner error" role="alert">{mensajeError(error)}</div>;
  if (cargando) return <p className="pid-empty">Cargando…</p>;
  return null;
}

/* ------------------------------------------------------------------ Ver cronograma */

export function DocumentoCronogramaModal({ planId, version, onCerrar }: {
  planId: number | null;
  version: number | null;
  onCerrar: () => void;
}) {
  const q = useDocumento(planId, version);
  const d = q.data && q.data.cronograma.id === planId ? q.data : undefined;
  const c = d?.cronograma;
  return (
    <Ventana
      abierta={planId !== null}
      onCerrar={onCerrar}
      ancha
      titulo={c ? `Cronograma N° ${c.numero ?? "—"} · ${etiquetaVersion(d.version)}` : "Cronograma"}
      subtitulo={c ? `${c.area?.nombre ?? ""} · ${d.estado_label}` : undefined}
      pie={d && (
        <button type="button" className="pid-btn" onClick={() => construirPdfCronograma(d).guardar(`Cronograma_N${c?.numero}_${etiquetaVersion(d.version)}_${c?.area?.nombre ?? ""}`)}>
          <FileDown /> Imprimir / PDF
        </button>
      )}
    >
      <Cargando error={q.error} cargando={q.isLoading} />
      {d && c && (
        <div className="prg-doc">
          <div className="prg-doc-head">
            <div>
              <small>INPLAZ SRL</small>
              <h3>Cronograma semanal · {c.area?.nombre}</h3>
            </div>
            <div className="prg-doc-ref">
              <b>N° {c.numero} / {etiquetaVersion(d.version)} · {d.estado_label}</b>
              {c.fecha_inicio && <span>{c.fecha_inicio} 07:00 → {addDays(c.fecha_inicio, 7)} 07:00</span>}
              {c.fecha_fin && <span>Cierre: {addDays(c.fecha_fin, 1)} 07:00</span>}
            </div>
          </div>
          {d.historico && (
            <div className="pid-banner">
              Versión sustituida{d.sustituido_en ? ` el ${new Date(d.sustituido_en).toLocaleString("es-BO")}` : ""}{d.sustituido_por ? ` por ${d.sustituido_por}` : ""}. Motivo: {d.motivo || "—"}
            </div>
          )}
          {d.maquinas.length === 0 && <p className="pid-empty">Este cronograma no tiene IDs.</p>}
          {d.maquinas.map(m => (
            <section key={m.equipo?.id ?? "sin"} className="prg-doc-machine" aria-label={`Máquina ${m.equipo?.codigo ?? "sin máquina"}`}>
              <h4>{m.equipo ? [m.equipo.codigo, m.equipo.nombre !== m.equipo.codigo ? m.equipo.nombre : ""].filter(Boolean).join(" · ") : "Sin máquina"}</h4>
              <table className="pid-table prg-table">
                <thead>
                  <tr>
                    <th>Sec.</th>
                    <th className="left">ID / producto</th>
                    <th className="left">Día</th>
                    <th>Plan kg</th>
                    <th>Hecho</th>
                    <th>Pendiente</th>
                  </tr>
                </thead>
                <tbody>
                  {m.lineas.map((l, i) => (
                    <tr key={l.orden_produccion.id} className="pid-row">
                      <td>{i + 1}</td>
                      <td className="prg-prod">
                        <b>{l.orden_produccion.numero}{l.pedido ? ` · ${l.pedido.numero}` : ""}</b>
                        {l.producto?.nombre ?? "Producto"}{l.pedido?.cliente ? ` · ${l.pedido.cliente}` : ""}<br />
                        {[l.producto?.medida, l.producto?.material?.toUpperCase()].filter(Boolean).join(" · ") || "—"}
                      </td>
                      <td className="left">{l.fecha_programada ? fechaDoc(l.fecha_programada).slice(0, 5) : "Semana"}</td>
                      <td>{fmt(l.kg_plan)}</td>
                      <td>{fmt(l.kg_procesados)}{l.kg_no_conformes && <Rechazado kg={l.kg_no_conformes} />}</td>
                      <td>{fmt(l.kg_saldo)}</td>
                    </tr>
                  ))}
                  <tr className="prg-total">
                    <td colSpan={3} className="left">Subtotal {m.equipo?.codigo ?? ""}</td>
                    <td>{fmt(m.totales.kg_plan)}</td>
                    <td>{fmt(m.totales.kg_procesados)}</td>
                    <td>{fmt(m.totales.kg_saldo)}</td>
                  </tr>
                </tbody>
              </table>
            </section>
          ))}
          <div className="prg-doc-total">
            <span>{d.maquinas.length} máquinas · {d.maquinas.reduce((s, m) => s + m.lineas.length, 0)} ID</span>
            <span>Plan <b>{fmt(d.totales.kg_plan)} kg</b></span>
            <span>Hecho <b>{fmt(d.totales.kg_procesados)} kg</b></span>
            <span>Pendiente <b>{fmt(d.totales.kg_saldo)} kg</b></span>
          </div>
          <p className="prg-note">Hecho: producción registrada del ID en el área durante la semana (lunes 07:00 a lunes 07:00). Los kg rechazados por Calidad vuelven a quedar pendientes.{d.historico ? " En versiones sustituidas solo se muestra lo planificado." : ""}</p>
        </div>
      )}
    </Ventana>
  );
}

/* ------------------------------------------------------------------ Avance productivo */

export function AvanceProductivoModal({ linea, hoy, onCerrar }: {
  linea: IdBasico | null;
  hoy: string;
  onCerrar: () => void;
}) {
  const consulta = new Date().toLocaleString("es-BO");
  if (!linea) return <Ventana abierta={false} onCerrar={onCerrar} titulo=""><span /></Ventana>;
  const a = avanceDeId(linea);
  const plazo = plazoEntrega(linea.pedido?.fecha_entrega, hoy);
  const fases = linea.fases ?? [];
  return (
    <Ventana
      abierta
      onCerrar={onCerrar}
      titulo={`Reporte integral · ${linea.orden_produccion.numero}`}
      subtitulo={linea.pedido ? `${linea.pedido.numero} · ${linea.pedido.cliente}` : undefined}
      pie={(
        <>
          {linea.pedido && (
            <Link className="pid-btn" to={`/produccion/pedidos-ids/${linea.pedido.id}`}>Ver en Pedidos e IDs</Link>
          )}
          <button type="button" className="pid-btn" onClick={() => construirPdfAvance(linea, consulta).guardar(`Avance_${linea.orden_produccion.numero}`)}>
            <FileDown /> Imprimir / PDF
          </button>
        </>
      )}
    >
      <div className="prg-doc">
        <div className="prg-doc-head">
          <div>
            <small>INPLAZ SRL · INCORE · Operaciones y producción</small>
            <h3>Reporte integral de avance</h3>
          </div>
          <div className="prg-doc-ref">
            <b>{linea.orden_produccion.numero}{linea.pedido ? ` / ${linea.pedido.numero}` : ""}</b>
            <span>Consulta: {consulta}</span>
          </div>
        </div>
        <div className="prg-info prg-info-3">
          <div><small>Cliente</small><b>{linea.pedido?.cliente || "—"}</b></div>
          <div><small>Entrega comprometida</small><b>{linea.pedido?.fecha_entrega ? fechaDoc(linea.pedido.fecha_entrega) : "Sin fecha"}</b></div>
          <div><small>Producto</small><b>{linea.producto?.nombre ?? "—"}</b><small>{[linea.producto?.medida, linea.producto?.material?.toUpperCase()].filter(Boolean).join(" · ") || "—"}</small></div>
        </div>
        <p className="prg-status-line">
          <RiskSignal riesgo={plazo.tono} label={plazo.texto} size="sm" /> {etapaActual(linea)} · {plazo.texto}
        </p>
        <div className="prg-kpis prg-kpis-5" aria-label="Indicadores del ID">
          <div><small>Objetivo</small><b>{fmt(linea.kg_objetivo, 3)} kg</b></div>
          <div><small>PT aceptado</small><b>{fmt(linea.kg_pt ?? 0, 3)} kg</b></div>
          <div><small>Pendiente</small><b>{a.pendiente === null ? "—" : `${fmt(a.pendiente, 3)} kg`}</b></div>
          <div><small>Avance integral</small><b>{fmtPct(linea.avance_id)}</b></div>
          <div><small>Cumplimiento PT</small><b>{fmtPct(a.cumplimientoPt)}</b></div>
        </div>
        <h4>Avance por ruta productiva</h4>
        <table className="pid-table prg-table">
          <thead>
            <tr>
              <th className="left">Etapa</th>
              <th>Objetivo kg</th>
              <th>Conforme kg</th>
              <th>Pendiente kg</th>
              <th className="left">Avance</th>
            </tr>
          </thead>
          <tbody>
            {fases.length === 0 && <tr><td colSpan={5} className="pid-empty">El ID no tiene ruta registrada.</td></tr>}
            {fases.map(f => (
              <tr key={f.etapa} className="pid-row">
                <td className="left"><b>{f.etapa}</b></td>
                <td>{fmt(f.objetivo_kg, 3)}</td>
                <td>{fmt(f.hecho_kg, 3)}</td>
                <td>{fmt(f.pendiente_kg, 3)}</td>
                <td className="prg-av"><Barra value={f.avance} /></td>
              </tr>
            ))}
          </tbody>
        </table>
        <h4>Resumen comercial</h4>
        <div className="prg-info prg-info-3">
          <div><small>Importe esperado</small><b>{linea.importe_bs ? fmtBs(linea.importe_bs) : "Sin precio en la cotización"}</b></div>
          <div><small>Cantidad del ID</small><b>{fmt(linea.objetivo, 3)} {linea.producto?.unidad ?? ""}</b></div>
          <div><small>Ruta</small><b>{(linea.ruta ?? []).join(" → ") || "—"}</b>{linea.ruta_origen === "comercial" && <small>Ruta prevista (sin ruta de producción)</small>}</div>
        </div>
        <p className="prg-note">
          Avance integral: promedio del avance de las etapas de la ruta y de lo aceptado por Almacenes. Cumplimiento PT: producto terminado aceptado sobre el objetivo.
          Los kg por etapa se convierten desde la unidad comercial del ID.
        </p>
      </div>
    </Ventana>
  );
}

/* ------------------------------------------------------------------ Evaluación */

export function EvaluacionModal({ planId, puede, ocupado, onCerrar, onVerCronograma, onSiguienteCiclo }: {
  planId: number | null;
  puede: boolean;
  ocupado: boolean;
  onCerrar: () => void;
  onVerCronograma: (id: number) => void;
  onSiguienteCiclo: (c: Cronograma) => void;
}) {
  const q = useEvaluacion(planId);
  const e = q.data && q.data.cronograma.id === planId ? q.data : undefined;
  const c = e?.cronograma;
  return (
    <Ventana
      abierta={planId !== null}
      onCerrar={onCerrar}
      ancha
      titulo={c ? `Evaluación · Cronograma N° ${c.numero} · ${etiquetaVersion(c.version)}` : "Evaluación semanal"}
      subtitulo={c ? `${c.area?.nombre ?? ""} · ${c.fecha_inicio} → ${c.fecha_fin} · ${c.estado_visual_label}` : undefined}
      pie={e && c && (
        <>
          <button type="button" className="pid-btn" onClick={() => onVerCronograma(c.id)}>Ver cronograma</button>
          <button type="button" className="pid-btn" onClick={() => construirPdfEvaluacion(e).guardar(`Evaluacion_N${c.numero}_${c.area?.nombre ?? ""}`)}>
            <FileDown /> Imprimir / PDF
          </button>
          {puede && c.estado === "cerrado" && !e.cierre.siguiente && (
            <button type="button" className="pid-btn blue" disabled={ocupado} onClick={() => onSiguienteCiclo(c)}>Preparar siguiente cronograma</button>
          )}
        </>
      )}
    >
      <Cargando error={q.error} cargando={q.isLoading} />
      {e && c && (
        <>
          <div className="prg-kpis prg-kpis-5" aria-label="Resumen de la evaluación">
            {resumenEvaluacion(e).map(k => (
              <div key={k.titulo}><small>{k.titulo}</small><b>{k.valor}</b>{k.detalle && <small>{k.detalle}</small>}</div>
            ))}
          </div>
          <div className="pid-scroll">
            <table className="pid-table prg-table">
              <thead>
                <tr>
                  <th className="left">Máquina</th>
                  <th className="left">ID / producto</th>
                  <th>Programado</th>
                  <th>Producido</th>
                  <th>Conforme</th>
                  <th>Pendiente</th>
                  <th>Cumpl. programa</th>
                  <th>Entró al área</th>
                  <th>Salió del área</th>
                  <th>Avance del ID</th>
                  <th>Habilitado cola</th>
                  <th>Saldo real área</th>
                </tr>
              </thead>
              <tbody>
                {e.filas.length === 0 && <tr><td colSpan={12} className="pid-empty">Sin IDs en este cronograma.</td></tr>}
                {e.filas.map(f => {
                  const falta = faltaMaterial(f, e.cierre.cerrado_en !== null);
                  return (
                    <tr key={f.orden_produccion.id} className="pid-row">
                      <td className="left">{f.equipo?.codigo ?? "—"}</td>
                      <td className="prg-prod">
                        <b>{f.orden_produccion.numero}{f.pedido ? ` · ${f.pedido.numero}` : ""}</b>
                        {f.producto?.nombre ?? "Producto"}{f.pedido?.cliente ? ` · ${f.pedido.cliente}` : ""}
                        {f.retirado_del_plan && <span className="prg-chip none">Retirado del plan</span>}
                        {falta && <span className="prg-chip draft">{falta}</span>}
                      </td>
                      <td>
                        {fmt(f.kg_final, 2)}
                        {num(f.kg_inicial) !== num(f.kg_final) && <small className="prg-sub">inicial {fmt(f.kg_inicial, 2)}</small>}
                      </td>
                      <td>{fmt(f.kg_procesados, 2)}<Rechazado kg={f.kg_no_conformes} /></td>
                      <td>{fmt(f.kg_conformes, 2)}</td>
                      <td>{fmt(f.kg_pendiente, 2)}</td>
                      <td className={(f.cumplimiento ?? 0) >= 100 ? "prg-good" : ""}><b>{fmtPct(f.cumplimiento)}</b></td>
                      <td>{fmt(f.kg_entrado, 2)}</td>
                      <td>{fmt(f.kg_salido, 2)}</td>
                      <td className={(f.avance_id_area ?? 0) >= 100 ? "prg-good" : ""}><b>{fmtPct(f.avance_id_area)}</b></td>
                      <td>{fmt(f.kg_habilitados, 2)}</td>
                      <td>{fmt(f.kg_saldo_area, 2)}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          <p className="prg-note">{notaEvaluacion(e)} Saldo real área: lo que le falta al ID en el área.</p>
          {e.cierre.cerrado_en ? (
            <div className="pid-banner ok">
              Cerrado {c.cierre_automatico ? "automáticamente " : ""}el {new Date(e.cierre.cerrado_en).toLocaleString("es-BO", { timeZone: "America/La_Paz" })}{e.cierre.cerrado_por ? ` por ${e.cierre.cerrado_por}` : ""}.
              {e.cierre.siguiente ? ` Siguiente ciclo: cronograma N° ${e.cierre.siguiente.numero}.` : " Los saldos se sugieren al programar la semana siguiente."}
            </div>
          ) : (
            <div className="pid-banner">
              Se cierra solo el {c.fecha_fin ? addDays(c.fecha_fin, 1) : "—"} a las 07:00. Lo que no se termine queda disponible para la semana siguiente.
            </div>
          )}
        </>
      )}
    </Ventana>
  );
}
