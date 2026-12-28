/**
 * Programación de producción — replica del prototipo INCORE V0.52-T.1.
 * API: /api/v1/produccion/cronogramas/
 */
import { useMemo, useRef, useState } from "react";
import { Factory, Layers, RefreshCw } from "lucide-react";

import { LoadingState } from "@/components/ui/States";
import { aLaVista, usePosicion } from "@/hooks/usePosicion";
import { CalendarioSemanas } from "./components/CalendarioSemanas";
import { ColaTrabajoModal } from "./components/ColaTrabajoModal";
import { IdsPendientes } from "./components/IdsPendientes";
import { ProgramaTrabajo } from "./components/ProgramaTrabajo";
import { AvanceProductivoModal, DocumentoCronogramaModal, EvaluacionModal } from "./components/Reportes";
import { ResumenKpis, type ResumenValores } from "./components/ResumenKpis";
import { ArchivoCronogramas, ConsolidadoMateriales, IntegralTabla, VersionAnterior } from "./components/Secundarios";
import {
  useAccionesProgramacion,
  useAreasProgramacion,
  useCronogramas,
  useHistorial,
  usePendientes,
  useTablero,
  useTableroIntegral,
} from "./programacion.hooks";
import {
  ESTADO_LABEL,
  addDays,
  agregarSaldos,
  asignar,
  borradorDesdeTablero,
  cronogramaDeSemana,
  erroresBorrador,
  etiquetaCronograma,
  fmt,
  lineasParaGuardar,
  lunesDe,
  mensajeError,
  normalizar,
  num,
  ordenarAreas,
  parseIso,
  semanaIso,
  semanasDelMes,
  toIso,
  tonoEstado,
  type LineaBorrador,
} from "./programacion.model";
import type { Cronograma, CronogramaListado, IdBasico, IdPendiente } from "./programacion.types";
import "../pedidos-ids/pedidos-ids.css";
import "./programacion.css";
import "../listas.css";

type Tab = "integral" | number;

interface Edicion {
  modo: "nuevo" | "borrador" | "reprogramar";
  planId: number | null;
  areaId: number;
  lunes: string;
  lineas: LineaBorrador[];
  motivo: string;
  cambios: boolean;
}

function mesDe(iso: string) {
  // El mes que muestra una semana es el de su jueves (criterio ISO).
  const jueves = parseIso(addDays(iso, 3));
  return { anio: jueves.getFullYear(), mes: jueves.getMonth() };
}

export default function ProgramacionPage() {
  const areasQ = useAreasProgramacion();
  const areas = useMemo(() => ordenarAreas(areasQ.data?.areas ?? []), [areasQ.data]);
  const puede = areasQ.data?.puede_programar ?? false;
  const hoy = areasQ.data?.jornada_operativa ?? toIso(new Date());

  const [tab, setTab] = useState<Tab | null>(null);
  const [semana, setSemana] = useState(() => lunesDe(toIso(new Date())));
  const [vistaMes, setVistaMes] = useState(() => mesDe(lunesDe(toIso(new Date()))));
  const [edicion, setEdicion] = useState<Edicion | null>(null);
  const [seleccion, setSeleccion] = useState<Set<number>>(new Set());
  const [destino, setDestino] = useState<number | null>(null);
  const [versionVista, setVersionVista] = useState<number | null>(null);
  const [maximizado, setMaximizado] = useState(false);
  const [mensaje, setMensaje] = useState<{ tipo: "ok" | "error"; texto: string } | null>(null);
  const [documento, setDocumento] = useState<{ planId: number; version: number | null } | null>(null);
  const [cola, setCola] = useState<{ planId: number; version: number | null } | null>(null);
  const [evaluacionId, setEvaluacionId] = useState<number | null>(null);
  const [avance, setAvance] = useState<IdBasico | null>(null);
  const tableroRef = useRef<HTMLElement>(null);
  usePosicion();

  const tabActual: Tab = tab ?? (areas.find(a => normalizar(a.nombre).includes("extrus"))?.id ?? areas[0]?.id ?? "integral");
  const area = typeof tabActual === "number" ? areas.find(a => a.id === tabActual) ?? null : null;

  const semanas = useMemo(() => semanasDelMes(vistaMes.anio, vistaMes.mes), [vistaMes]);
  const listaQ = useCronogramas(semanas[0].lunes, semanas[semanas.length - 1].domingo);
  const lista = useMemo(() => listaQ.data ?? [], [listaQ.data]);
  const cronograma = area ? cronogramaDeSemana(lista, area.id, semana) : null;

  const tableroQ = useTablero(cronograma?.id ?? null);
  const tablero = tableroQ.data && tableroQ.data.cronograma.id === cronograma?.id ? tableroQ.data : undefined;
  const historialQ = useHistorial(cronograma && cronograma.version > 0 ? cronograma.id : null);
  const pendQ = usePendientes(area?.id ?? null, cronograma?.id ?? null);
  const integralQ = useTableroIntegral(semana, tabActual === "integral");
  const acciones = useAccionesProgramacion();

  const semanaTerminada = addDays(semana, 6) < hoy;

  /* Edición: explícita (Reprogramar o cambios hechos) o implícita (borrador / semana vacía). */
  const implicita: Edicion | null = useMemo(() => {
    if (!puede || !area) return null;
    if (cronograma?.estado === "borrador") {
      return tablero
        ? { modo: "borrador", planId: cronograma.id, areaId: area.id, lunes: semana, lineas: borradorDesdeTablero(tablero), motivo: "", cambios: false }
        : null;
    }
    if (!cronograma && listaQ.isSuccess && !semanaTerminada) {
      return { modo: "nuevo", planId: null, areaId: area.id, lunes: semana, lineas: [], motivo: "", cambios: false };
    }
    return null;
  }, [puede, area, cronograma, tablero, listaQ.isSuccess, semana, semanaTerminada]);

  const activa = edicion && area && edicion.areaId === area.id && edicion.lunes === semana && edicion.planId === (cronograma?.id ?? null)
    ? edicion
    : implicita;
  const destinoActual = destino !== null && area?.maquinas.some(m => m.id === destino) ? destino : area?.maquinas[0]?.id ?? null;

  /* Lo que quedó sin terminar en cronogramas cerrados y aún no está en el programa. */
  const saldosAnteriores = activa
    ? (pendQ.data ?? []).filter(p => p.arrastre && !activa.lineas.some(l => l.orden_produccion === p.orden_produccion.id))
    : [];

  const ocupado = Object.values(acciones).some(m => m.isPending);

  /* ------------------------------------------------------------ navegación */

  function puedeSalir() {
    if (activa?.cambios && !window.confirm("Hay cambios sin guardar en el programa. ¿Descartarlos?")) return false;
    setEdicion(null);
    setSeleccion(new Set());
    setVersionVista(null);
    return true;
  }

  function irASemana(lunes: string) {
    if (lunes === semana || !puedeSalir()) return;
    setSemana(lunes);
    const m = mesDe(lunes);
    if (m.anio !== vistaMes.anio || m.mes !== vistaMes.mes) setVistaMes(m);
  }

  function cambiarTab(t: Tab) {
    if (t === tabActual || !puedeSalir()) return;
    setTab(t);
    setMensaje(null);
  }

  function cambiarMes(delta: -1 | 1) {
    const d = new Date(vistaMes.anio, vistaMes.mes + delta, 1);
    setVistaMes({ anio: d.getFullYear(), mes: d.getMonth() });
  }

  /* ---------------------------------------------------------------- edición */

  function actualizar(lineas: LineaBorrador[]) {
    if (!activa) return;
    setEdicion({ ...activa, lineas, cambios: true });
  }

  function agregar(ids: IdPendiente[], equipo: number) {
    if (!activa) return;
    actualizar(asignar(activa.lineas, ids, equipo));
    setSeleccion(new Set());
  }

  function agregarSaldosAnteriores() {
    if (!activa || !area || destinoActual === null) return;
    actualizar(agregarSaldos(activa.lineas, saldosAnteriores, area.maquinas, destinoActual));
    setSeleccion(new Set());
  }

  async function ejecutar(accion: () => Promise<string | void>) {
    setMensaje(null);
    try {
      const texto = await accion();
      if (texto) setMensaje({ tipo: "ok", texto });
    } catch (error) {
      setMensaje({ tipo: "error", texto: mensajeError(error) });
    }
  }

  function lineasValidas() {
    if (!activa || !area) return null;
    const error = erroresBorrador(activa.lineas);
    if (error) {
      setMensaje({ tipo: "error", texto: error });
      return null;
    }
    return lineasParaGuardar(activa.lineas, area.maquinas);
  }

  const guardarBorrador = () => {
    const lineas = lineasValidas();
    if (!lineas || !activa || !area) return;
    void ejecutar(async () => {
      const r = activa.modo === "nuevo"
        ? await acciones.crear.mutateAsync({ area_produccion: area.id, fecha_inicio: semana, lineas })
        : await acciones.guardar.mutateAsync({ id: activa.planId!, lineas });
      setEdicion(null);
      return `Borrador del cronograma N° ${r.cronograma.numero} guardado.`;
    });
  };

  const publicar = () => {
    const lineas = lineasValidas();
    if (!lineas || !activa || !area) return;
    if (!lineas.length) {
      setMensaje({ tipo: "error", texto: "Añade al menos un ID antes de publicar." });
      return;
    }
    void ejecutar(async () => {
      let id = activa.planId;
      if (activa.modo === "nuevo") {
        id = (await acciones.crear.mutateAsync({ area_produccion: area.id, fecha_inicio: semana, lineas })).cronograma.id;
        const r = await acciones.publicar.mutateAsync({ id });
        setEdicion(null);
        return `Cronograma N° ${r.cronograma.numero} publicado.`;
      }
      const r = await acciones.publicar.mutateAsync({ id: id!, lineas });
      setEdicion(null);
      return `Cronograma N° ${r.cronograma.numero} publicado.`;
    });
  };

  const guardarReprogramacion = () => {
    const lineas = lineasValidas();
    if (!lineas || !activa) return;
    if (!activa.motivo.trim()) {
      setMensaje({ tipo: "error", texto: "Indica el motivo de la reprogramación." });
      return;
    }
    void ejecutar(async () => {
      const r = await acciones.reprogramar.mutateAsync({ id: activa.planId!, motivo: activa.motivo, lineas });
      setEdicion(null);
      return `Cronograma N° ${r.cronograma.numero} reprogramado: ahora está vigente la V${r.cronograma.version}.`;
    });
  };

  const eliminarBorrador = () => {
    if (!cronograma || !window.confirm(`¿Eliminar el borrador N° ${cronograma.numero}? No afecta inventarios ni ejecución.`)) return;
    void ejecutar(async () => {
      await acciones.eliminar.mutateAsync(cronograma.id);
      setEdicion(null);
      return "Borrador eliminado.";
    });
  };

  const siguienteCicloDe = (c: Cronograma) => {
    void ejecutar(async () => {
      const r = await acciones.siguienteCiclo.mutateAsync(c.id);
      const lunes = r.cronograma.fecha_inicio!;
      setEvaluacionId(null);
      setEdicion(null);
      setSeleccion(new Set());
      setVersionVista(null);
      if (r.cronograma.area) setTab(r.cronograma.area.id);
      setSemana(lunes);
      setVistaMes(mesDe(lunes));
      return `Se creó el borrador N° ${r.cronograma.numero} con los saldos pendientes.`;
    });
  };

  const siguienteCiclo = () => {
    if (cronograma) siguienteCicloDe(cronograma);
  };

  const reprogramar = () => {
    if (!cronograma || !tablero || !area) return;
    setVersionVista(null);
    setEdicion({ modo: "reprogramar", planId: cronograma.id, areaId: area.id, lunes: semana, lineas: borradorDesdeTablero(tablero), motivo: "", cambios: false });
  };

  /* -------------------------------------------------------------- vistas */

  if (areasQ.isLoading) return <LoadingState message="Cargando plan semanal…" />;

  const iso = semanaIso(semana);
  const integral = integralQ.data;
  const publicadas = integral?.areas.length ?? 0;

  const celda = (s: { lunes: string }) => {
    if (tabActual === "integral") {
      const pub = lista.filter(c => c.area && c.fecha_inicio === s.lunes && (c.estado === "publicado" || c.estado === "cerrado")).length;
      return <span className={`prg-chip ${pub ? "pub" : "none"}`}>{pub}/{areas.length} pub.</span>;
    }
    const c = area ? cronogramaDeSemana(lista, area.id, s.lunes) : null;
    return c ? <span className={`prg-chip ${tonoEstado(c.estado_visual)}`}>{etiquetaCronograma(c)}</span> : <span className="prg-chip none">—</span>;
  };

  // Resumen
  let resumen: ResumenValores;
  if (tabActual === "integral") {
    const r = integral?.resumen;
    resumen = {
      ids: r?.ids ?? 0, kgPlan: num(r?.kg_plan), kgProc: num(r?.kg_procesados), kgSaldo: num(r?.kg_saldo),
      monto: num(r?.monto_bs), montoParcial: r?.monto_parcial ?? false, cumplimiento: r?.cumplimiento ?? null,
    };
  } else {
    const r = tablero?.resumen;
    const pend = pendQ.data ?? [];
    const areaStats = r?.ids_pendientes_area !== undefined
      ? { idsPendientes: r.ids_pendientes_area ?? 0, kgObjetivo: num(r.kg_objetivo_cartera), kgPendientes: num(r.kg_pendientes_area), kgLibres: num(r.kg_libres) }
      : {
        idsPendientes: pend.length,
        kgObjetivo: pend.reduce((s, p) => s + num(p.kg_objetivo), 0),
        kgPendientes: pend.reduce((s, p) => s + num(p.kg_saldo_area), 0),
        kgLibres: pend.reduce((s, p) => s + num(p.kg_libre), 0),
      };
    if (activa) {
      const plan = activa.lineas.reduce((s, l) => s + num(String(l.cantidad).replace(",", ".")), 0);
      const proc = activa.lineas.reduce((s, l) => s + l.procesado, 0);
      const conformePlan = activa.lineas.reduce((s, l) => s + Math.min(l.conforme, num(String(l.cantidad).replace(",", "."))), 0);
      resumen = {
        ids: new Set(activa.lineas.map(l => l.orden_produccion)).size,
        kgPlan: plan, kgProc: proc, kgSaldo: Math.max(plan - conformePlan, 0),
        monto: activa.lineas.reduce((s, l) => s + num(l.info.importe_bs), 0),
        montoParcial: activa.lineas.some(l => l.info.importe_bs === null),
        cumplimiento: plan > 0 ? (conformePlan / plan) * 100 : null,
        area: areaStats,
      };
    } else {
      resumen = {
        ids: r?.ids ?? 0, kgPlan: num(r?.kg_plan), kgProc: num(r?.kg_procesados), kgSaldo: num(r?.kg_saldo),
        monto: num(r?.monto_bs), montoParcial: r?.monto_parcial ?? false, cumplimiento: r?.cumplimiento ?? null, area: areaStats,
      };
    }
  }

  // Panel
  let titulo = "Sin cronograma registrado";
  let subtitulo = semanaTerminada ? "Semana terminada sin cronograma" : puede ? "Programa vacío · Disponible para programar" : "Programa vacío";
  if (tabActual === "integral") {
    titulo = "Cronograma integral de fábrica";
    subtitulo = `${publicadas} / ${areas.length} áreas publicadas`;
  } else if (cronograma) {
    titulo = `Cronograma ${etiquetaCronograma(cronograma)}`;
    subtitulo = ESTADO_LABEL[cronograma.estado_visual];
    if (cronograma.cierre_automatico) subtitulo += ` automáticamente el ${addDays(semana, 7)} a las 07:00`;
    if (activa?.modo === "reprogramar") {
      titulo = `Cronograma N° ${cronograma.numero} · V${cronograma.version + 1}`;
      subtitulo = "Reprogramación en edición";
    } else if (activa?.modo === "borrador") {
      subtitulo = "Borrador en edición";
    }
    if (cronograma.origen) subtitulo += ` · arrastre de N° ${cronograma.origen.numero}`;
  }

  const lineasTablero = tabActual === "integral"
    ? (integral?.areas ?? []).flatMap(t => t.maquinas.flatMap(m => m.lineas))
    : (tablero?.maquinas ?? []).flatMap(m => m.lineas);
  const version = versionVista !== null ? historialQ.data?.find(v => v.version === versionVista) : undefined;
  const enBorrador = new Set((activa?.lineas ?? []).map(l => l.orden_produccion));

  const cargarDesdeArchivo = (c: CronogramaListado) => {
    if (!c.area || !c.fecha_inicio) return;
    if (!puedeSalir()) return;
    setTab(c.area.id);
    setSemana(c.fecha_inicio);
    setVistaMes(mesDe(c.fecha_inicio));
    aLaVista(tableroRef.current);
  };

  return (
    <main className="pid prg pagina-larga mx-auto w-full max-w-[1600px]">
      <header className="pid-top">
        <div>
          <div className="pid-eyebrow">INCORE / Trazabilidad y control</div>
          <h1 className="pid-title">Plan semanal</h1>
          <p className="pid-subtitle">Plan previsto, independiente de la ejecución real</p>
        </div>
        <div className="pid-top-actions">
          <span className="pid-chip">{puede ? "Jefatura de Producción" : "Consulta"}</span>
          <span className="pid-date-today">Jornada {hoy}</span>
          <button
            type="button"
            className="pid-btn"
            disabled={listaQ.isFetching}
            onClick={() => { void listaQ.refetch(); void tableroQ.refetch(); void pendQ.refetch(); void integralQ.refetch(); }}
          >
            <RefreshCw className={listaQ.isFetching ? "pid-spin" : undefined} /> Actualizar
          </button>
        </div>
      </header>

      {!puede && <div className="pid-banner">Modo consulta: solo el Jefe de Producción puede crear, publicar o reprogramar cronogramas.</div>}
      {mensaje && (
        <div className={`pid-banner aviso-fijo ${mensaje.tipo === "error" ? "error" : "ok"}`} role={mensaje.tipo === "error" ? "alert" : "status"}>
          {mensaje.texto}{" "}
          <button type="button" className="pid-link" onClick={() => setMensaje(null)}>Cerrar</button>
        </div>
      )}
      {areas.length === 0 && (
        <div className="pid-banner">No hay áreas de producción registradas. Créalas en «Máquinas y límites» para poder programar.</div>
      )}

      <div className="prg-section-label">Tableros de trabajo</div>
      <nav className="prg-tabs" aria-label="Tableros de trabajo">
        <button type="button" className={`prg-tab${tabActual === "integral" ? " sel" : ""}`} aria-pressed={tabActual === "integral"} onClick={() => cambiarTab("integral")}>
          <Layers /> Integral
        </button>
        {areas.map(a => (
          <button key={a.id} type="button" className={`prg-tab${tabActual === a.id ? " sel" : ""}`} aria-pressed={tabActual === a.id} onClick={() => cambiarTab(a.id)}>
            <Factory /> {a.nombre}
          </button>
        ))}
      </nav>

      <section ref={tableroRef} className="prg-board">
        <div className="prg-top">
          <CalendarioSemanas
            anio={vistaMes.anio}
            mes={vistaMes.mes}
            semanas={semanas}
            hoy={hoy}
            seleccion={semana}
            onMes={cambiarMes}
            onSelect={irASemana}
            celda={celda}
          />

          <div>
            <div className="prg-panel-head">
              <small>Cronograma seleccionado</small>
              <h2>{titulo}</h2>
              <p>{subtitulo}</p>
            </div>
            <div className="prg-info">
              <div><small>Semana N°</small><b>Semana {iso.semana} · {iso.anio}</b></div>
              <div><small>Desde · 07:00</small><b>{semana}</b></div>
              <div><small>Hasta · última jornada</small><b>{addDays(semana, 6)}</b></div>
              <div><small>Corte · 07:00</small><b>{addDays(semana, 7)}</b></div>
            </div>
            <div className="prg-row">
              <button type="button" className="pid-btn mini" onClick={() => irASemana(addDays(semana, -7))}>‹ Anterior</button>
              <button type="button" className={`pid-btn mini${semana === lunesDe(hoy) ? " sel" : ""}`} onClick={() => irASemana(lunesDe(hoy))}>Esta semana</button>
              <button type="button" className={`pid-btn mini${semana === addDays(lunesDe(hoy), 7) ? " sel" : ""}`} onClick={() => irASemana(addDays(lunesDe(hoy), 7))}>Próxima semana</button>
              <button type="button" className="pid-btn mini" onClick={() => irASemana(addDays(semana, 7))}>Siguiente ›</button>
            </div>

            {cronograma && tabActual !== "integral" && (
              <>
                <label className="prg-field-label" htmlFor="prg-version">Versión</label>
                <select
                  id="prg-version"
                  className="pid-select prg-select-full"
                  value={versionVista ?? "actual"}
                  disabled={activa?.modo === "reprogramar"}
                  onChange={e => setVersionVista(e.target.value === "actual" ? null : Number(e.target.value))}
                >
                  <option value="actual">V{cronograma.version} · {ESTADO_LABEL[cronograma.estado_visual]}</option>
                  {(historialQ.data ?? []).map(v => (
                    <option key={v.version} value={v.version}>V{v.version} · Sustituida ({new Date(v.fecha).toLocaleDateString("es-BO")})</option>
                  ))}
                </select>
              </>
            )}

            {cronograma && tabActual !== "integral" && (
              <div className="prg-row" style={{ marginTop: 10 }}>
                <button type="button" className="pid-btn" onClick={() => setDocumento({ planId: cronograma.id, version: versionVista })}>Ver cronograma</button>
                {cronograma.estado !== "borrador" && (
                  <>
                    <button type="button" className="pid-btn blue" onClick={() => setCola({ planId: cronograma.id, version: versionVista })}>Cola de trabajo</button>
                    <button type="button" className="pid-btn" onClick={() => setEvaluacionId(cronograma.id)}>Evaluar</button>
                  </>
                )}
              </div>
            )}

            {tabActual !== "integral" && puede && (
              <div className="prg-row" style={{ marginTop: 10 }}>
                {cronograma?.puede_reprogramar && activa?.modo !== "reprogramar" && (
                  <button type="button" className="pid-btn blue prg-btn-lg" disabled={!tablero || ocupado} onClick={reprogramar}>Reprogramar</button>
                )}
                {cronograma?.estado === "cerrado" && (
                  <button type="button" className="pid-btn blue prg-btn-lg" disabled={ocupado} onClick={siguienteCiclo}>Siguiente ciclo</button>
                )}
                {cronograma?.estado === "borrador" && (
                  <button type="button" className="pid-btn danger prg-btn-lg" disabled={ocupado} onClick={eliminarBorrador}>Eliminar borrador</button>
                )}
              </div>
            )}
          </div>
        </div>

        <ResumenKpis valores={resumen} integral={tabActual === "integral"} />
      </section>

      {tabActual === "integral" ? (
        <>
          <IntegralTabla integral={integral} areas={areas} onCargar={id => { if (puedeSalir()) { setTab(id); aLaVista(tableroRef.current); } }} onAvance={setAvance} />
          <div style={{ height: 12 }} />
          <ConsolidadoMateriales lineas={lineasTablero} onAvance={setAvance} />
        </>
      ) : area ? (
        <>
          {activa && (
            <div className="pid-banner prg-banner-edit">
              {activa.modo === "reprogramar"
                ? "Reprogramación en edición: ajusta los IDs, indica el motivo y guarda la nueva versión. La versión actual queda en el historial."
                : activa.modo === "nuevo"
                  ? "Semana sin cronograma: añade IDs desde «ID pendientes» a una máquina y guarda el borrador o publícalo."
                  : "Borrador en edición: los cambios no afectan a producción hasta que publiques."}
            </div>
          )}
          {saldosAnteriores.length > 0 && !version && (
            <div className="pid-banner prg-banner-saldos" role="note">
              <span>
                <b>Ya estaba en tu cronograma anterior:</b> {saldosAnteriores.length} ID sin terminar ·{" "}
                {fmt(saldosAnteriores.reduce((s, p) => s + num(p.arrastre!.kg_saldo), 0))} kg. Se añaden a la máquina que tenían y puedes cambiarla.
              </span>
              <button type="button" className="pid-btn blue" disabled={destinoActual === null} onClick={agregarSaldosAnteriores}>Añadir saldos al programa</button>
            </div>
          )}
          <div className={`prg-cols${maximizado ? " max" : ""}`}>
            {version ? (
              <VersionAnterior version={version} onVolver={() => setVersionVista(null)} />
            ) : (
              <ProgramaTrabajo
                maquinas={area.maquinas}
                grupos={tablero?.maquinas ?? []}
                borrador={activa?.lineas}
                onChange={activa ? actualizar : undefined}
                lunes={semana}
                seleccionados={seleccion.size}
                onAsignar={equipo => agregar((pendQ.data ?? []).filter(p => seleccion.has(p.orden_produccion.id)), equipo)}
                onSoltar={(ids, equipo) => agregar((pendQ.data ?? []).filter(p => ids.includes(p.orden_produccion.id)), equipo)}
                onAvance={activa ? undefined : setAvance}
                acciones={<button type="button" className="pid-btn mini" onClick={() => setMaximizado(m => !m)}>{maximizado ? "Restaurar" : "Maximizar"}</button>}
              />
            )}
            {!maximizado && (
              <IdsPendientes
                pendientes={pendQ.data ?? []}
                cargando={pendQ.isLoading}
                editando={Boolean(activa) && !version}
                enBorrador={enBorrador}
                seleccion={seleccion}
                onSeleccion={setSeleccion}
                maquinas={area.maquinas}
                maquinaDestino={destinoActual}
                onMaquinaDestino={setDestino}
                onAgregar={agregar}
                hoy={hoy}
              />
            )}
          </div>

          {activa && !version && (
            <div className="prg-edit-bar">
              {activa.modo === "reprogramar" && (
                <label>
                  <span className="prg-field-label">Motivo de reprogramación</span>
                  <input
                    className="pid-input"
                    placeholder="Motivo del cambio"
                    value={activa.motivo}
                    onChange={e => setEdicion({ ...activa, motivo: e.target.value, cambios: true })}
                  />
                </label>
              )}
              <span className="prg-row" style={{ marginLeft: "auto" }}>
                {(activa.cambios || activa.modo === "reprogramar") && (
                  <button type="button" className="pid-btn prg-btn-lg" disabled={ocupado} onClick={() => { setEdicion(null); setSeleccion(new Set()); }}>
                    {activa.modo === "reprogramar" ? "Cancelar" : "Descartar cambios"}
                  </button>
                )}
                {activa.modo === "reprogramar" ? (
                  <button type="button" className="pid-btn blue prg-btn-lg" disabled={ocupado} onClick={guardarReprogramacion}>Guardar nueva versión</button>
                ) : (
                  <>
                    <button type="button" className="pid-btn prg-btn-lg" disabled={ocupado || (activa.modo === "nuevo" && !activa.lineas.length)} onClick={guardarBorrador}>Guardar borrador</button>
                    <button type="button" className="pid-btn blue prg-btn-lg" disabled={ocupado || !activa.lineas.length} onClick={publicar}>Publicar</button>
                  </>
                )}
              </span>
            </div>
          )}

          <ConsolidadoMateriales lineas={lineasTablero} onAvance={setAvance} />
        </>
      ) : null}

      <ArchivoCronogramas
        lista={lista}
        areas={areas}
        semana={semana}
        onCargar={cargarDesdeArchivo}
        onVer={c => setDocumento({ planId: c.id, version: null })}
        onCola={c => setCola({ planId: c.id, version: null })}
        onEvaluar={c => setEvaluacionId(c.id)}
      />

      {cola && (
        <ColaTrabajoModal
          key={`${cola.planId}-${cola.version ?? "v"}`}
          planId={cola.planId}
          versionInicial={cola.version}
          puede={puede}
          onCerrar={() => setCola(null)}
        />
      )}
      {evaluacionId !== null && (
        <EvaluacionModal
          planId={evaluacionId}
          puede={puede}
          ocupado={ocupado}
          onCerrar={() => setEvaluacionId(null)}
          onVerCronograma={id => setDocumento({ planId: id, version: null })}
          onSiguienteCiclo={siguienteCicloDe}
        />
      )}
      <AvanceProductivoModal linea={avance} hoy={hoy} onCerrar={() => setAvance(null)} />
      {/* Va al final para quedar encima si se abre desde «Evaluar». */}
      {documento && <DocumentoCronogramaModal planId={documento.planId} version={documento.version} onCerrar={() => setDocumento(null)} />}
    </main>
  );
}
