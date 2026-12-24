/**
 * Cola de producción — trabajos habilitados de todas las máquinas de un área, en su orden.
 * Usa la misma API que «Cola de trabajo» de Programación: /api/v1/produccion/cronogramas/{id}/cola/
 */
import { useMemo, useState } from "react";
import { ChevronLeft, ChevronRight, Factory, FileDown, RefreshCw } from "lucide-react";
import { Link, useSearchParams } from "react-router-dom";

import { LoadingState } from "@/components/ui/States";
import { CalendarioMaquinas, HabilitarJornada } from "./components/ColaPartes";
import { ColaMaquinas, HistorialCola } from "./components/ColaTablas";
import { construirPdfCola } from "./programacion-pdf";
import { useAreasProgramacion, useCronogramas } from "./programacion.hooks";
import {
  addDays,
  cronogramaDeSemana,
  esFechaIso,
  etiquetaCronograma,
  fmt,
  fmtPct,
  lunesDe,
  mensajeError,
  normalizar,
  ordenarAreas,
  toIso,
} from "./programacion.model";
import { etiquetaJornada, sustituidosSinReponer } from "./programacion.reportes";
import type { CronogramaListado } from "./programacion.types";
import { useGestionCola } from "./useGestionCola";
import "../pedidos-ids/pedidos-ids.css";
import "./programacion.css";

export default function ColaProduccionPage() {
  const [params, setParams] = useSearchParams();
  const areasQ = useAreasProgramacion();
  const areas = useMemo(() => ordenarAreas(areasQ.data?.areas ?? []), [areasQ.data]);
  const puede = areasQ.data?.puede_programar ?? false;
  const hoy = areasQ.data?.jornada_operativa ?? toIso(new Date());

  const jornadaUrl = params.get("jornada");
  const jornada = esFechaIso(jornadaUrl) ? jornadaUrl : hoy;
  const area = areas.find(a => a.id === Number(params.get("area")))
    ?? areas.find(a => normalizar(a.nombre).includes("extrus"))
    ?? areas[0]
    ?? null;

  const lunes = lunesDe(jornada);
  const listaQ = useCronogramas(lunes, addDays(lunes, 6));
  const cronograma = area ? cronogramaDeSemana(listaQ.data ?? [], area.id, lunes) : null;

  const ir = (cambios: { area?: number; jornada?: string }) => {
    const siguiente = new URLSearchParams(params);
    if (cambios.area) siguiente.set("area", String(cambios.area));
    if (cambios.jornada === hoy) siguiente.delete("jornada");
    else if (cambios.jornada) siguiente.set("jornada", cambios.jornada);
    setParams(siguiente, { replace: true });
  };

  if (areasQ.isLoading) return <LoadingState message="Cargando cola de producción…" />;

  return (
    <main className="pid prg mx-auto w-full max-w-[1600px]">
      <header className="pid-top">
        <div>
          <div className="pid-eyebrow">INCORE / Trazabilidad y control</div>
          <h1 className="pid-title">Cola de producción</h1>
          <p className="pid-subtitle">Trabajos habilitados por jornada, en el orden de cada máquina</p>
        </div>
        <div className="pid-top-actions">
          <span className="pid-chip">{puede ? "Jefatura de Producción" : "Consulta"}</span>
          <Link className="pid-btn" to={area ? `/produccion/panel?area=${area.id}` : "/produccion/panel"}>Panel aeropuerto</Link>
          <Link className="pid-btn" to="/produccion/programacion">Programación</Link>
        </div>
      </header>

      {areasQ.error && <div className="pid-banner error" role="alert">{mensajeError(areasQ.error)}</div>}
      {areasQ.isSuccess && !area && (
        <div className="pid-banner">No hay áreas de producción registradas. Créalas en «Máquinas y límites».</div>
      )}

      {area && (
        <>
          <nav className="prg-tabs" aria-label="Áreas de producción">
            {areas.map(a => (
              <button key={a.id} type="button" className={`prg-tab${a.id === area.id ? " sel" : ""}`} aria-pressed={a.id === area.id} onClick={() => ir({ area: a.id })}>
                <Factory /> {a.nombre}
              </button>
            ))}
          </nav>
          <section className="prg-board">
            <div className="prg-row">
              <label className="prg-field-label" htmlFor="cola-jornada" style={{ margin: 0 }}>Jornada</label>
              <button type="button" className="prg-icon-btn" aria-label="Jornada anterior" onClick={() => ir({ jornada: addDays(jornada, -1) })}><ChevronLeft /></button>
              <input
                id="cola-jornada"
                type="date"
                className="pid-input"
                value={jornada}
                onChange={e => { if (esFechaIso(e.target.value)) ir({ jornada: e.target.value }); }}
              />
              <button type="button" className="prg-icon-btn" aria-label="Jornada siguiente" onClick={() => ir({ jornada: addDays(jornada, 1) })}><ChevronRight /></button>
              <button type="button" className={`pid-btn mini${jornada === hoy ? " sel" : ""}`} onClick={() => ir({ jornada: hoy })}>Hoy</button>
              <span className="prg-note" style={{ margin: 0 }}>{etiquetaJornada(jornada)}</span>
            </div>

            {listaQ.error ? (
              <div className="pid-banner error" role="alert" style={{ marginTop: 12 }}>{mensajeError(listaQ.error)}</div>
            ) : listaQ.isLoading || listaQ.isPlaceholderData ? (
              <p className="pid-empty">Cargando…</p>
            ) : !cronograma || cronograma.estado === "borrador" ? (
              <div className="pid-banner" style={{ marginTop: 12 }}>
                {cronograma
                  ? `El cronograma ${etiquetaCronograma(cronograma)} de ${area.nombre} está en borrador: publícalo para habilitar trabajos.`
                  : `${area.nombre} no tiene cronograma en la semana del ${lunes}.`}{" "}
                <Link className="pid-link" to="/produccion/programacion">Ir a Programación</Link>
              </div>
            ) : (
              <ColaDeJornada
                key={`${cronograma.id}-${jornada}`}
                cronograma={cronograma}
                jornada={jornada}
                puede={puede}
                onJornada={fecha => ir({ jornada: fecha })}
              />
            )}
          </section>
        </>
      )}
    </main>
  );
}

function ColaDeJornada({ cronograma, jornada, puede, onJornada }: {
  cronograma: CronogramaListado;
  jornada: string;
  puede: boolean;
  onJornada: (fecha: string) => void;
}) {
  const [equipo, setEquipo] = useState<number | null>(null);
  const g = useGestionCola(cronograma.id, { jornada, historial: 1 });
  const { consulta: q, mensaje } = g;
  // Al cambiar de jornada la consulta conserva la anterior: aquí no se muestra como si fuera la nueva.
  const c = g.cola?.jornada === jornada ? g.cola : undefined;

  const filtrar = (maquina: number | null) => {
    setEquipo(maquina);
    g.limpiar();
  };

  if (!c) {
    return q.error
      ? <div className="pid-banner error" role="alert" style={{ marginTop: 12 }}>{mensajeError(q.error)}</div>
      : <p className="pid-empty">Cargando…</p>;
  }

  const abiertos = c.trabajos.filter(t => t.posicion !== null).length;
  const sustituidos = sustituidosSinReponer(c.trabajos);
  const maquina = c.maquinas.find(m => m.equipo.id === equipo)?.equipo;
  const visible = equipo ? { ...c, candidatos: c.candidatos.filter(k => k.equipo?.id === equipo) } : c;

  return (
    <>
      <div className="prg-kpis prg-kpis-5" style={{ marginTop: 12 }}>
        <div className="prg-kpi"><small>Cronograma</small><b>{etiquetaCronograma(c.cronograma)}</b><small>{c.cronograma.estado_visual_label}</small></div>
        <div className="prg-kpi"><small>Carga semanal</small><b>{fmt(cronograma.kg_plan)} kg</b><small>{cronograma.ids} ID</small></div>
        <div className="prg-kpi"><small>Cola pendiente</small><b>{fmt(c.resumen.kg_saldo)} kg</b><small>{abiertos} trabajos · arrastre {fmt(c.resumen.kg_arrastre)} kg</small></div>
        <div className="prg-kpi">
          <small>Cumplimiento de la cola del día</small>
          <b>{fmtPct(c.resumen.cumplimiento_dia)}</b>
          <small>{fmt(c.resumen.kg_hechos_dia)} de {fmt(c.resumen.kg_cola_dia)} kg</small>
        </div>
        <div className="prg-kpi"><small>Disponible por habilitar</small><b>{c.puede_habilitar ? `${fmt(c.resumen.kg_habilitable)} kg` : "—"}</b></div>
      </div>

      {q.error && <div className="pid-banner error" role="alert" style={{ marginTop: 12 }}>{mensajeError(q.error)}</div>}
      {mensaje && (
        <div className={`pid-banner ${mensaje.tipo === "error" ? "error" : "ok"}`} role={mensaje.tipo === "error" ? "alert" : "status"} style={{ marginTop: 12 }}>
          {mensaje.texto}
        </div>
      )}
      {sustituidos > 0 && (
        <div className="pid-banner" style={{ marginTop: 12 }}>
          {sustituidos} trabajo(s) de una versión sustituida ya no autorizan producción. Habilítalos de nuevo desde el cronograma vigente.
        </div>
      )}

      <div className="prg-card-head" style={{ marginTop: 14 }}>
        <h2>Cola habilitada{maquina ? ` · ${maquina.codigo}` : ""}</h2>
        <span className="prg-row">
          {maquina && <button type="button" className="pid-btn mini" onClick={() => filtrar(null)}>Ver todas las máquinas</button>}
          <button type="button" className="pid-btn mini" disabled={q.isFetching} onClick={() => void q.refetch()}>
            <RefreshCw className={q.isFetching ? "pid-spin" : undefined} /> Actualizar
          </button>
          <button type="button" className="pid-btn mini" onClick={() => construirPdfCola(c).guardar(`Cola_N${c.cronograma.numero}_${c.jornada}`)}>
            <FileDown /> PDF
          </button>
        </span>
      </div>
      <ColaMaquinas cola={c} equipo={equipo} gestion={g} puede={puede} />
      <p className="prg-note">
        Las flechas cambian el orden dentro de la máquina sin crear otra versión del cronograma. El saldo sin producir pasa como arrastre a la jornada siguiente.
      </p>

      <div className="prg-card-head" style={{ marginTop: 18 }}>
        <h2>Habilitar trabajos del cronograma{maquina ? ` · ${maquina.codigo}` : ""}</h2>
      </div>
      {c.puede_habilitar && puede ? (
        <HabilitarJornada cola={visible} borrador={g.borrador} ocupado={g.ocupado} habilitando={g.habilitando} onKg={g.setKg} onHabilitar={g.habilitar} />
      ) : (
        <div className="pid-banner">
          {c.puede_habilitar ? "Modo consulta: solo el Jefe de Producción habilita y ordena trabajos." : c.motivo_bloqueo}
        </div>
      )}

      <div className="prg-card-head" style={{ marginTop: 18 }}><h2>Semana por máquina (kg habilitados)</h2></div>
      <CalendarioMaquinas
        cola={c}
        equipo={equipo}
        onElegir={(fecha, id) => {
          if (fecha === jornada) filtrar(id);
          else onJornada(fecha);
        }}
      />

      <div className="prg-card-head" style={{ marginTop: 18 }}><h2>Historial de la semana</h2></div>
      <HistorialCola trabajos={(c.historial ?? []).filter(t => !equipo || t.equipo?.id === equipo)} />
    </>
  );
}
