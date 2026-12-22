/** «Cola de trabajo»: habilitación diaria de kg por máquina y jornada (07:00 → 07:00). */
import { useState } from "react";
import { FileDown } from "lucide-react";

import { useAccionesCola, useCola } from "../programacion.hooks";
import { DIAS_CORTOS, fmt, mensajeError, num, parseIso } from "../programacion.model";
import { construirPdfCola } from "../programacion-pdf";
import { etiquetaVersion, lineasHabilitar, totalBorrador } from "../programacion.reportes";
import { Ventana } from "./Reportes";

const tonoEstado: Record<string, string> = {
  habilitado: "pub",
  futuro: "draft",
  parcial: "draft",
  completado: "pub",
  retirado: "closed",
  sustituido: "closed",
  liberado_cierre: "closed",
};

function cabeceraDia(fecha: string) {
  const d = parseIso(fecha);
  return `${DIAS_CORTOS[(d.getDay() + 6) % 7]} ${fecha.slice(8, 10)}/${fecha.slice(5, 7)}`;
}

export function ColaTrabajoModal({ planId, versionInicial, puede, onCerrar }: {
  planId: number | null;
  versionInicial: number | null;
  puede: boolean;
  onCerrar: () => void;
}) {
  const [jornada, setJornada] = useState<string | undefined>(undefined);
  const [equipo, setEquipo] = useState<number | null>(null);
  const [version, setVersion] = useState<number | null>(versionInicial);
  const [borrador, setBorrador] = useState<Record<number, string>>({});
  const [retiro, setRetiro] = useState<{ id: number; motivo: string } | null>(null);
  const [mensaje, setMensaje] = useState<{ tipo: "ok" | "error"; texto: string } | null>(null);

  const q = useCola(planId, {
    ...(jornada ? { jornada } : {}),
    ...(equipo ? { equipo } : {}),
    ...(version !== null ? { version } : {}),
  });
  const acciones = useAccionesCola();
  const c = q.data && q.data.cronograma.id === planId ? q.data : undefined;
  // Mientras llega la jornada elegida se muestran los datos anteriores: no se permite habilitar sobre ellos.
  const ocupado = acciones.habilitar.isPending || acciones.retirar.isPending || q.isPlaceholderData;

  const elegirJornada = (fecha: string, maquina: number | null) => {
    setJornada(fecha);
    setEquipo(maquina);
    setBorrador({});
    setRetiro(null);
    setMensaje(null);
  };

  const habilitar = () => {
    if (!c || planId === null || q.isPlaceholderData) return;
    const r = lineasHabilitar(c.candidatos, borrador);
    if (r.error) {
      setMensaje({ tipo: "error", texto: r.error });
      return;
    }
    setMensaje(null);
    acciones.habilitar.mutate({ id: planId, jornada: c.jornada, lineas: r.lineas }, {
      onSuccess: data => {
        setBorrador({});
        setMensaje({ tipo: "ok", texto: data.mensaje ?? "Jornada habilitada." });
      },
      onError: error => setMensaje({ tipo: "error", texto: mensajeError(error) }),
    });
  };

  const retirar = () => {
    if (!c || !retiro || planId === null || q.isPlaceholderData) return;
    if (!retiro.motivo.trim()) {
      setMensaje({ tipo: "error", texto: "Indica el motivo para retirar el saldo." });
      return;
    }
    acciones.retirar.mutate({ id: planId, habilitacion: retiro.id, motivo: retiro.motivo, jornada: c.jornada }, {
      onSuccess: data => {
        setRetiro(null);
        setMensaje({ tipo: "ok", texto: data.mensaje ?? "Saldo retirado." });
      },
      onError: error => setMensaje({ tipo: "error", texto: mensajeError(error) }),
    });
  };

  const total = totalBorrador(borrador);
  const versiones = c ? Array.from({ length: c.cronograma.version + 1 }, (_, i) => c.cronograma.version - i) : [];
  // Se usa el estado local (no la respuesta) para no arrastrar un filtro viejo mientras se recarga.
  const maquinaFiltrada = equipo ? c?.maquinas.find(m => m.equipo.id === equipo) : undefined;

  return (
    <Ventana
      abierta={planId !== null}
      onCerrar={onCerrar}
      ancha
      etiqueta="Cola de trabajo"
      titulo={c ? `Cola de trabajo · Cronograma N° ${c.cronograma.numero} · ${etiquetaVersion(c.version_consultada)}` : "Cola de trabajo"}
      subtitulo={c ? `${c.cronograma.area?.nombre ?? ""} · ${c.historico ? `${etiquetaVersion(c.version_consultada)} · historial` : "Cronograma completo"}` : undefined}
      pie={c && (
        <button type="button" className="pid-btn" onClick={() => construirPdfCola(c).guardar(`Cola_N${c.cronograma.numero}_${c.jornada}`)}>
          <FileDown /> Imprimir / PDF
        </button>
      )}
    >
      {q.error && <div className="pid-banner error" role="alert">{mensajeError(q.error)}</div>}
      {q.isLoading && <p className="pid-empty">Cargando…</p>}
      {mensaje && (
        <div className={`pid-banner ${mensaje.tipo === "error" ? "error" : "ok"}`} role={mensaje.tipo === "error" ? "alert" : "status"}>
          {mensaje.texto}
        </div>
      )}
      {c && (
        <div className="prg-cola">
          {c.cronograma.version > 0 && (
            <div className="prg-row">
              <label className="prg-field-label" htmlFor="prg-cola-version" style={{ margin: 0 }}>Versión</label>
              <select
                id="prg-cola-version"
                className="pid-select"
                value={version ?? c.cronograma.version}
                onChange={e => {
                  const v = Number(e.target.value);
                  setVersion(v === c.cronograma.version ? null : v);
                  setBorrador({});
                  setRetiro(null);
                  setMensaje(null);
                }}
              >
                {versiones.map(v => (
                  <option key={v} value={v}>{etiquetaVersion(v)} · {v === c.cronograma.version ? "vigente" : "histórica"}</option>
                ))}
              </select>
            </div>
          )}

          <div className="pid-scroll">
            <table className="pid-table prg-table prg-cola-cal" aria-label="Habilitado por máquina y jornada">
              <thead>
                <tr>
                  <th className="left">Máquina</th>
                  {c.jornadas.map(j => <th key={j.fecha} className={j.hoy ? "prg-hoy" : undefined}>{cabeceraDia(j.fecha)}</th>)}
                  <th>Total kg</th>
                </tr>
              </thead>
              <tbody>
                {c.maquinas.map(m => (
                  <tr key={m.equipo.id} className="pid-row">
                    <td className="left"><b>{m.equipo.codigo}</b></td>
                    {c.jornadas.map(j => {
                      const kg = num(m.dias[j.fecha]);
                      const sel = j.fecha === c.jornada && (!equipo || equipo === m.equipo.id);
                      return (
                        <td key={j.fecha}>
                          <button
                            type="button"
                            className={`pid-btn mini${sel ? " sel" : ""}`}
                            aria-label={`${m.equipo.codigo} · ${j.fecha}: ${kg ? `${fmt(kg)} kg` : "sin habilitar"}`}
                            onClick={() => elegirJornada(j.fecha, m.equipo.id)}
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

          <div className="prg-row" style={{ marginTop: 10 }}>
            <label className="prg-field-label" htmlFor="prg-cola-jornada" style={{ margin: 0 }}>Jornada productiva</label>
            <select
              id="prg-cola-jornada"
              className="pid-select"
              value={c.jornada}
              onChange={e => elegirJornada(e.target.value, equipo)}
            >
              {c.jornadas.map(j => <option key={j.fecha} value={j.fecha}>{j.etiqueta}{j.hoy ? " · hoy" : ""}</option>)}
            </select>
            {maquinaFiltrada && (
              <>
                <b>{maquinaFiltrada.equipo.codigo}</b>
                <button type="button" className="pid-btn mini" onClick={() => elegirJornada(c.jornada, null)}>Ver todas las máquinas</button>
              </>
            )}
          </div>
          <p className="prg-note">
            <b>{c.jornada_etiqueta}</b> · Turnos y operadores se registran en Ejecución.
            {q.isPlaceholderData && <span className="pid-date-today"> Actualizando…</span>}
          </p>

          {c.puede_habilitar && puede ? (
            <>
              <h4>Habilitar jornada</h4>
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
                    {c.candidatos.length === 0 && <tr><td colSpan={7} className="pid-empty">No hay IDs del cronograma en esta selección.</td></tr>}
                    {c.candidatos.map(k => {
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
                          <td>{fmt(k.kg_procesados, 2)}</td>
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
                                onChange={e => setBorrador(b => ({ ...b, [k.orden_produccion.id]: e.target.value }))}
                              />
                              <button
                                type="button"
                                className="pid-btn mini"
                                disabled={max <= 0 || ocupado}
                                aria-label={`Habilitar todo el saldo de ${k.orden_produccion.numero}`}
                                onClick={() => setBorrador(b => ({ ...b, [k.orden_produccion.id]: max.toFixed(2) }))}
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
                <button type="button" className="pid-btn blue" disabled={ocupado || total <= 0} onClick={habilitar}>
                  {acciones.habilitar.isPending ? "Habilitando…" : "Habilitar jornada"}
                </button>
              </div>
            </>
          ) : (
            <div className="pid-banner">
              {c.puede_habilitar ? "Modo consulta: solo el Jefe de Producción habilita jornadas." : c.motivo_bloqueo}
            </div>
          )}

          <h4>Trabajos de la jornada y arrastre</h4>
          <div className="pid-scroll">
            <table className="pid-table prg-table" aria-label="Trabajos de la jornada">
              <thead>
                <tr>
                  <th className="left">Jornada origen</th>
                  <th className="left">Ref.</th>
                  <th className="left">Versión</th>
                  <th className="left">Máquina</th>
                  <th className="left">ID</th>
                  <th>Habilitado</th>
                  <th>Hecho</th>
                  <th>Saldo</th>
                  <th className="left">Estado</th>
                  {puede && <th>Acción</th>}
                </tr>
              </thead>
              <tbody>
                {c.trabajos.length === 0 && <tr><td colSpan={puede ? 10 : 9} className="pid-empty">Sin trabajos habilitados para esta jornada.</td></tr>}
                {c.trabajos.map(t => (
                  <tr key={t.id} className={`pid-row${t.arrastre ? " prg-arrastre" : ""}`}>
                    <td className="left">{t.jornada}</td>
                    <td className="left">{t.referencia}</td>
                    <td className="left">{etiquetaVersion(t.version)}</td>
                    <td className="left">{t.equipo?.codigo ?? "—"}</td>
                    <td className="left">
                      <b>{t.orden_produccion.numero}</b>
                      <small style={{ display: "block", color: "var(--pid-muted-2)" }}>{t.producto?.nombre ?? ""}</small>
                    </td>
                    <td>{fmt(t.kg_habilitados, 2)}</td>
                    <td>{fmt(t.kg_hechos, 2)}</td>
                    <td>{fmt(t.kg_saldo, 2)}</td>
                    <td className="left">
                      <span className={`prg-chip ${tonoEstado[t.estado] ?? "none"}`} title={t.motivo_liberacion || undefined}>{t.estado_label}</span>
                    </td>
                    {puede && (
                      <td>
                        {retiro?.id === t.id ? (
                          <span className="prg-row" style={{ flexWrap: "nowrap" }}>
                            <input
                              className="pid-input"
                              style={{ width: 170, textAlign: "left" }}
                              placeholder="Motivo"
                              aria-label={`Motivo para retirar ${t.referencia}`}
                              value={retiro.motivo}
                              onChange={e => setRetiro({ id: t.id, motivo: e.target.value })}
                            />
                            <button type="button" className="pid-btn mini blue" disabled={ocupado} onClick={retirar}>Confirmar</button>
                            <button type="button" className="pid-btn mini" onClick={() => setRetiro(null)}>Cancelar</button>
                          </span>
                        ) : t.puede_retirar ? (
                          <button type="button" className="pid-btn mini danger" onClick={() => setRetiro({ id: t.id, motivo: "" })}>Retirar saldo</button>
                        ) : null}
                      </td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="prg-note">
            Lo hecho se toma de los resultados de producción registrados en esa máquina desde el inicio de la jornada.
            El arrastre conserva la habilitación original sin pedir material de nuevo. Retirar libera solo el saldo pendiente;
            las filas sustituidas o retiradas se mantienen para trazabilidad.
          </p>
        </div>
      )}
    </Ventana>
  );
}
