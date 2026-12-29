/**
 * Plan semanal: qué hace cada máquina del área en la semana.
 * API: /api/v1/produccion/cronogramas/
 */
import { useMemo, useRef, useState, type ReactNode } from "react";
import { useNavigate } from "react-router-dom";

import { CATEGORIA } from "@/app/config/categorias";
import { LoadingState } from "@/components/ui/States";
import { aLaVista, usePosicion } from "@/hooks/usePosicion";
import { useSalidaSinGuardar } from "@/hooks/useSalidaSinGuardar";
import { CalendarioSemanas } from "./components/CalendarioSemanas";
import { ColaTrabajoModal } from "./components/ColaTrabajoModal";
import { IdsPendientes } from "./components/IdsPendientes";
import { PlanElegido, type AccionPlan, type ResumenValores } from "./components/PlanElegido";
import { ProgramaTrabajo } from "./components/ProgramaTrabajo";
import { AvanceProductivoModal, DocumentoCronogramaModal, EvaluacionModal, Ventana } from "./components/Reportes";
import { ArchivoCronogramas, ConsolidadoMateriales, TodasLasAreas, VersionesCronograma } from "./components/Secundarios";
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
  addDays,
  agregarSaldos,
  asignar,
  borradorDesdeTablero,
  cronogramaDeSemana,
  erroresBorrador,
  etiquetaCronograma,
  fechaCorta,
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
import { ESTADO_CORTO, entregaDe, kgDe, kgPorProgramar, maquinaMasLibre, porProgramar, puntosPorRevisar, type Punto } from "./plan-semanal.model";
import type { Cronograma, CronogramaListado, IdBasico } from "./programacion.types";
import "../pedidos-ids/pedidos-ids.css";
import "./programacion.css";
import "./plan-semanal.css";
import "../listas.css";

const TODAS = "todas";
const SIN_GUARDAR = "Hay cambios sin guardar en el programa. ¿Descartarlos?";
type Tab = typeof TODAS | number;

interface Edicion {
  modo: "nuevo" | "borrador" | "reprogramar";
  planId: number | null;
  /** Versión que se está cambiando; solo al reprogramar. */
  version?: number;
  /** Cuándo se guardó por última vez el borrador que se está cambiando. */
  visto?: string;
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

/** El área que se miraba: al volver al plan desde otra pantalla se abre la misma. Dura lo que la pestaña del navegador. */
const CLAVE_TAB = "inplaz-plan-area";

function leerTab(): Tab | null {
  try {
    const valor = sessionStorage.getItem(CLAVE_TAB);
    return valor === TODAS ? TODAS : Number(valor) || null;
  } catch {
    return null;
  }
}

function guardarTab(tab: Tab) {
  try {
    sessionStorage.setItem(CLAVE_TAB, String(tab));
  } catch {
    // Sin espacio o en modo privado: solo se pierde la comodidad.
  }
}

export default function ProgramacionPage() {
  const navegar = useNavigate();
  const areasQ = useAreasProgramacion();
  const areas = useMemo(() => ordenarAreas(areasQ.data?.areas ?? []), [areasQ.data]);
  const puede = areasQ.data?.puede_programar ?? false;
  const hoy = areasQ.data?.jornada_operativa ?? toIso(new Date());

  const [tab, setTab] = useState<Tab | null>(leerTab);
  const [semana, setSemana] = useState(() => lunesDe(toIso(new Date())));
  const [vistaMes, setVistaMes] = useState(() => mesDe(lunesDe(toIso(new Date()))));
  const [edicion, setEdicion] = useState<Edicion | null>(null);
  const [seleccion, setSeleccion] = useState<Set<number>>(new Set());
  const [mensaje, setMensaje] = useState<{ tipo: "ok" | "error"; texto: string } | null>(null);
  const [ventana, setVentana] = useState<"materiales" | "archivo" | "versiones" | null>(null);
  const [documento, setDocumento] = useState<{ planId: number; version: number | null } | null>(null);
  const [colaId, setColaId] = useState<number | null>(null);
  const [evaluacionId, setEvaluacionId] = useState<number | null>(null);
  const [avance, setAvance] = useState<IdBasico | null>(null);
  const planRef = useRef<HTMLDivElement>(null);
  const pendientesRef = useRef<HTMLDivElement>(null);
  usePosicion();

  const tabActual: Tab = (tab === TODAS || areas.some(a => a.id === tab) ? tab : null) ?? (areas.find(a => normalizar(a.nombre).includes("extrus"))?.id ?? areas[0]?.id ?? TODAS);
  const area = areas.find(a => a.id === tabActual) ?? null;

  const semanas = useMemo(() => semanasDelMes(vistaMes.anio, vistaMes.mes), [vistaMes]);
  const listaQ = useCronogramas(semanas[0].lunes, semanas[semanas.length - 1].domingo);
  // La semana elegida puede no estar en el mes que se mira: su cronograma se consulta aparte.
  const semanaQ = useCronogramas(semana, addDays(semana, 6));
  const lista = useMemo(() => listaQ.data ?? [], [listaQ.data]);
  const deSemana = useMemo(() => (semanaQ.isPlaceholderData ? [] : semanaQ.data ?? []), [semanaQ.data, semanaQ.isPlaceholderData]);
  const semanaLista = semanaQ.isSuccess && !semanaQ.isPlaceholderData;
  const cronograma = area ? cronogramaDeSemana(deSemana, area.id, semana) : null;

  const tableroQ = useTablero(cronograma?.id ?? null);
  const tablero = tableroQ.data && tableroQ.data.cronograma.id === cronograma?.id ? tableroQ.data : undefined;
  const historialQ = useHistorial(ventana === "versiones" ? cronograma?.id ?? null : null);
  const pendQ = usePendientes(semanaLista ? area?.id ?? null : null, cronograma?.id ?? null);
  const integralQ = useTableroIntegral(semana, tabActual === TODAS);
  const integral = integralQ.data;
  const acciones = useAccionesProgramacion();
  const ocupado = Object.values(acciones).some(m => m.isPending);
  const semanaTerminada = addDays(semana, 6) < hoy;

  /* Edición: explícita (Reprogramar o cambios hechos) o implícita (borrador / semana vacía). */
  const implicita: Edicion | null = useMemo(() => {
    if (!puede || !area) return null;
    const base = { areaId: area.id, lunes: semana, motivo: "", cambios: false };
    if (cronograma?.estado === "borrador") {
      return tablero ? { ...base, modo: "borrador", planId: cronograma.id, visto: tablero.cronograma.actualizado_en, lineas: borradorDesdeTablero(tablero) } : null;
    }
    return !cronograma && semanaLista && !semanaTerminada ? { ...base, modo: "nuevo", planId: null, lineas: [] } : null;
  }, [puede, area, cronograma, tablero, semanaLista, semana, semanaTerminada]);

  const activa = edicion && area && edicion.areaId === area.id && edicion.lunes === semana && edicion.planId === (cronograma?.id ?? null)
    ? edicion
    : implicita;
  const reprograma = activa?.modo === "reprogramar";
  useSalidaSinGuardar(activa?.cambios ?? false, SIN_GUARDAR);

  /* Lo que el cronograma de la pantalla ya toma de cada ID; uno cerrado o vencido no reserva kg. */
  const enPlan = activa
    ? activa.lineas.map(l => ({ orden_produccion: l.orden_produccion, kg: kgDe(l), conforme: l.conforme }))
    : cronograma?.estado !== "cerrado" && !semanaTerminada
      ? (tablero?.maquinas ?? []).flatMap(m => m.lineas).map(l => ({ orden_produccion: l.orden_produccion.id, kg: num(l.kg_plan), conforme: num(l.kg_conformes) }))
      : [];
  const sinProgramar = porProgramar(cronograma && !tablero ? [] : pendQ.data ?? [], enPlan);
  const saldos = activa ? sinProgramar.filter(p => p.arrastre && !activa.lineas.some(l => l.orden_produccion === p.orden_produccion.id)) : [];
  const puntos = activa && area
    ? puntosPorRevisar({ lineas: activa.lineas, maquinas: area.maquinas, pendientes: pendQ.data, sinProgramar, lunes: semana, reprograma, antes: reprograma && tablero ? borradorDesdeTablero(tablero) : [] })
    : [];

  /* ------------------------------------------------------------ navegación */

  function limpiar() {
    setEdicion(null);
    setSeleccion(new Set());
  }

  function puedeSalir() {
    if (activa?.cambios && !window.confirm(SIN_GUARDAR)) return false;
    limpiar();
    return true;
  }

  function abrirSemana(lunes: string) {
    setSemana(lunes);
    setVistaMes(mesDe(lunes));
  }

  function irASemana(lunes: string) {
    if (lunes === semana || !puedeSalir()) return;
    setMensaje(null);
    setSemana(lunes);
    // Se queda en el mes que se mira si la semana está en él.
    if (!semanas.some(s => s.lunes === lunes)) setVistaMes(mesDe(lunes));
  }

  function cambiarTab(t: Tab) {
    if (t === tabActual || !puedeSalir()) return;
    setTab(t);
    guardarTab(t);
    setMensaje(null);
  }

  function cambiarMes(delta: -1 | 1) {
    const d = new Date(vistaMes.anio, vistaMes.mes + delta, 1);
    setVistaMes({ anio: d.getFullYear(), mes: d.getMonth() });
  }

  /* ---------------------------------------------------------------- edición */

  function actualizar(lineas: LineaBorrador[]) {
    if (activa) setEdicion({ ...activa, lineas, cambios: true });
  }

  function agregar(ids: number[], equipo: number) {
    if (!activa || !area) return;
    const elegidos = sinProgramar.filter(p => ids.includes(p.orden_produccion.id));
    if (!elegidos.length) return;
    const yaEstaban = activa.lineas.filter(l => l.equipo !== equipo && ids.includes(l.orden_produccion));
    actualizar(asignar(activa.lineas, elegidos, equipo));
    setSeleccion(new Set());
    // Hay una línea por ID: los kg que faltaban van a la máquina donde ya estaba.
    setMensaje(yaEstaban.length ? {
      tipo: "ok",
      texto: `${yaEstaban.map(l => `${l.numero} ya estaba en ${area.maquinas.find(m => m.id === l.equipo)?.codigo ?? "otra máquina"}`).join(", ")}: los kg se sumaron ahí.`,
    } : null);
  }

  function agregarSaldosAnteriores() {
    const respaldo = area && maquinaMasLibre(area.maquinas, activa?.lineas ?? [])?.id;
    if (!activa || !area || !respaldo) return;
    actualizar(agregarSaldos(activa.lineas, saldos, area.maquinas, respaldo));
    setSeleccion(new Set());
  }

  function resolver({ arreglo }: Punto) {
    if (!arreglo) return;
    if ("lineas" in arreglo) return actualizar(arreglo.lineas);
    setSeleccion(new Set(arreglo.marcar));
    aLaVista(pendientesRef.current);
  }

  async function ejecutar(accion: () => Promise<string>) {
    setMensaje(null);
    try {
      setMensaje({ tipo: "ok", texto: await accion() });
    } catch (error) {
      setMensaje({ tipo: "error", texto: mensajeError(error) });
    }
  }

  function guardarCon(accion: (lineas: ReturnType<typeof lineasParaGuardar>, edicion: Edicion, areaId: number) => Promise<string>) {
    if (!activa || !area) return;
    const error = erroresBorrador(activa.lineas);
    if (error) return setMensaje({ tipo: "error", texto: error });
    void ejecutar(async () => {
      const texto = await accion(lineasParaGuardar(activa.lineas, area.maquinas), activa, area.id);
      limpiar();
      return texto;
    });
  }

  const guardarBorrador = () => guardarCon(async (lineas, { modo, planId, visto }, areaId) => {
    const r = modo === "nuevo"
      ? await acciones.crear.mutateAsync({ area_produccion: areaId, fecha_inicio: semana, lineas })
      : await acciones.guardar.mutateAsync({ id: planId!, lineas, visto });
    return `Borrador del cronograma N° ${r.cronograma.numero} guardado.`;
  });

  const publicar = () => guardarCon(async (lineas, { modo, planId, visto }, areaId) => {
    const r = modo === "nuevo"
      ? await acciones.publicar.mutateAsync({
        id: (await acciones.crear.mutateAsync({ area_produccion: areaId, fecha_inicio: semana, lineas })).cronograma.id,
      })
      : await acciones.publicar.mutateAsync({ id: planId!, lineas, visto });
    return `Cronograma N° ${r.cronograma.numero} publicado.`;
  });

  const guardarVersion = () => guardarCon(async (lineas, { planId, motivo, version }) => {
    const r = await acciones.reprogramar.mutateAsync({ id: planId!, motivo, version: version!, lineas });
    return `Cronograma N° ${r.cronograma.numero} reprogramado: ahora vale la V${r.cronograma.version}.`;
  });

  const eliminarBorrador = () => {
    if (!cronograma || !window.confirm(`¿Eliminar el borrador N° ${cronograma.numero}? No afecta inventarios ni ejecución.`)) return;
    void ejecutar(async () => {
      await acciones.eliminar.mutateAsync(cronograma.id);
      limpiar();
      return "Borrador eliminado.";
    });
  };

  const siguienteCiclo = (c: Cronograma) => {
    if (!puedeSalir()) return;
    void ejecutar(async () => {
      const r = await acciones.siguienteCiclo.mutateAsync(c.id);
      setEvaluacionId(null);
      if (r.cronograma.area) setTab(r.cronograma.area.id);
      abrirSemana(r.cronograma.fecha_inicio!);
      return `Se creó el borrador N° ${r.cronograma.numero} con los saldos pendientes.`;
    });
  };

  const reprogramar = () => {
    if (!cronograma || !tablero || !area) return;
    setMensaje(null);
    setEdicion({ modo: "reprogramar", planId: cronograma.id, version: tablero.cronograma.version, areaId: area.id, lunes: semana, lineas: borradorDesdeTablero(tablero), motivo: "", cambios: false });
  };

  const cargarDesdeArchivo = (c: CronogramaListado) => {
    if (!c.area || !c.fecha_inicio || !puedeSalir()) return;
    setVentana(null);
    setTab(c.area.id);
    abrirSemana(c.fecha_inicio);
    aLaVista(planRef.current);
  };

  /* -------------------------------------------------------------- vistas */

  if (areasQ.isLoading) return <LoadingState message="Cargando plan semanal…" />;

  const publicadasDe = (cronogramas: CronogramaListado[], lunes: string) =>
    cronogramas.filter(c => c.area && c.fecha_inicio === lunes && (c.estado === "publicado" || c.estado === "cerrado")).length;
  const celda = ({ lunes }: { lunes: string }) => {
    if (tabActual === TODAS) {
      const publicadas = publicadasDe(lista, lunes);
      return <span className={`prg-chip ${publicadas ? "pub" : "none"}`}>{publicadas} de {areas.length}</span>;
    }
    const c = area && cronogramaDeSemana(lista, area.id, lunes);
    return c ? <span className={`prg-chip ${tonoEstado(c.estado_visual)}`}>N° {c.numero ?? "—"} · {ESTADO_CORTO[c.estado_visual]}</span> : "—";
  };

  const entregas = new Set(tabActual === TODAS
    ? (integral?.cartera ?? []).flatMap(a => a.entregas_sin_programar)
    : sinProgramar.map(entregaDe).filter((f): f is string => f !== null));

  const { semana: numeroSemana } = semanaIso(semana);
  const lineasTablero = (tabActual === TODAS ? integral?.areas ?? [] : tablero ? [tablero] : []).flatMap(t => t.maquinas.flatMap(m => m.lineas));

  let resumen: ResumenValores;
  if (activa) {
    const plan = activa.lineas.reduce((s, l) => s + kgDe(l), 0);
    const cumplido = activa.lineas.reduce((s, l) => s + Math.min(l.conforme, kgDe(l)), 0);
    resumen = {
      ids: activa.lineas.length, kgPlan: plan, kgProc: activa.lineas.reduce((s, l) => s + l.procesado, 0), kgSaldo: plan - cumplido,
      monto: activa.lineas.reduce((s, l) => s + num(l.info.importe_bs), 0), montoParcial: activa.lineas.some(l => l.info.importe_bs === null),
      cumplimiento: plan > 0 ? (cumplido / plan) * 100 : null, sinProgramar: kgPorProgramar(sinProgramar),
    };
  } else {
    const r = tabActual === TODAS ? integral?.resumen : tablero?.resumen;
    resumen = {
      ids: r?.ids ?? 0, kgPlan: num(r?.kg_plan), kgProc: num(r?.kg_procesados), kgSaldo: num(r?.kg_saldo),
      monto: num(r?.monto_bs), montoParcial: r?.monto_parcial ?? false, cumplimiento: r?.cumplimiento ?? null,
      sinProgramar: tabActual === TODAS ? (integral?.cartera ?? []).reduce((s, a) => s + num(a.kg_libres), 0) : kgPorProgramar(sinProgramar),
    };
  }

  // Panel de la semana elegida
  const rango = `${fechaCorta(semana)} al ${fechaCorta(addDays(semana, 6))} · corte ${fechaCorta(addDays(semana, 7))}, 07:00`;
  let titulo = `Semana ${numeroSemana}`;
  let estado = { texto: "Sin plan", tono: "none" };
  let nota: ReactNode = semanaTerminada ? "Semana terminada sin cronograma." : "Todavía no hay cronograma para esta semana.";
  const botones: AccionPlan[] = [];
  const enlaces: Array<{ texto: string; onClick: () => void }> = [];
  const espera = ocupado ? "Guardando…" : null;

  if (tabActual === TODAS) {
    titulo = `Semana ${numeroSemana} · fábrica`;
    const publicadas = publicadasDe(deSemana, semana);
    estado = { texto: `${publicadas} de ${areas.length} áreas publicadas`, tono: publicadas ? "pub" : "none" };
    nota = "Abre un área en la tabla para armar o cambiar su plan.";
    if (integral?.areas.length) enlaces.push({ texto: "Materiales del plan", onClick: () => setVentana("materiales") });
  } else {
    if (!semanaLista) {
      estado = { texto: "Cargando…", tono: "none" };
      nota = "";
    }
    if (cronograma) {
      const { estado_visual: visual, version } = cronograma;
      titulo = `Cronograma ${etiquetaCronograma({ ...cronograma, version: reprograma ? version + 1 : version })}`;
      estado = reprograma ? { texto: "En cambio", tono: "draft" } : { texto: ESTADO_CORTO[visual], tono: tonoEstado(visual) };
      if (cronograma.estado === "cerrado") {
        nota = `Se cerró${cronograma.cierre_automatico ? ` solo el ${fechaCorta(addDays(semana, 7))} a las 07:00` : ""}. Lo que no se terminó se sugiere al armar otra semana.`;
      } else if (cronograma.puede_reprogramar) {
        nota = `${visual === "vigente" ? "Vigente." : `Empieza el ${fechaCorta(semana)}.`}${puede ? " Para cambiar ID, kg o máquinas, usa Reprogramar; la versión actual queda en el historial." : ""}`;
      } else {
        nota = "";
      }
      if (version > 0 && cronograma.motivo_ultimo_cambio) nota = <>{nota}<br />Último cambio: {cronograma.motivo_ultimo_cambio}</>;
    }
    if (activa) {
      const bloqueo = espera ?? (!activa.lineas.length ? "Añade al menos un ID." : puntos.some(p => p.bloquea) ? "Corrige los kg marcados en rojo." : null);
      if (reprograma) {
        botones.push({ texto: "Cancelar", onClick: limpiar, bloqueo: espera });
        botones.push({ texto: `Guardar V${cronograma!.version + 1}`, principal: true, onClick: guardarVersion, bloqueo: bloqueo ?? (activa.motivo.trim() ? null : "Escribe el motivo del cambio.") });
      } else {
        botones.push({ texto: "Guardar borrador", onClick: guardarBorrador, bloqueo: activa.modo === "nuevo" ? bloqueo : espera });
        botones.push({ texto: "Publicar", principal: true, onClick: publicar, bloqueo });
      }
      nota = activa.lineas.length ? "Nada por revisar." : "Marca o arrastra ID pendientes a sus máquinas para armar el plan.";
      if (activa.cambios && !reprograma) enlaces.push({ texto: "Descartar cambios", onClick: limpiar });
    } else if (cronograma) {
      if (cronograma.puede_reprogramar) {
        if (puede) botones.push({ texto: "Reprogramar", onClick: reprogramar, bloqueo: espera ?? (tablero ? null : "Cargando…") });
        const jornada = semana > hoy ? `&jornada=${semana}` : "";
        botones.push({ texto: "Trabajos del día", principal: true, onClick: () => navegar(`/produccion/cola?area=${area!.id}${jornada}`) });
      } else if (cronograma.estado !== "borrador") {
        botones.push({ texto: "Evaluar", principal: true, onClick: () => setEvaluacionId(cronograma.id) });
      }
    }
    if (cronograma) {
      enlaces.push({ texto: "Ver cronograma", onClick: () => setDocumento({ planId: cronograma.id, version: null }) });
      if (cronograma.puede_reprogramar) enlaces.push({ texto: "Evaluar", onClick: () => setEvaluacionId(cronograma.id) });
      if (cronograma.version > 0) enlaces.push({ texto: "Versiones", onClick: () => setVentana("versiones") });
      enlaces.push({ texto: "Materiales del plan", onClick: () => setVentana("materiales") });
    }
  }
  enlaces.push({ texto: "Archivo de cronogramas", onClick: () => setVentana("archivo") });
  if (cronograma?.estado === "borrador" && puede && !ocupado) enlaces.push({ texto: "Eliminar borrador", onClick: eliminarBorrador });

  const fallo = areasQ.error ?? listaQ.error ?? semanaQ.error ?? tableroQ.error ?? pendQ.error ?? integralQ.error;
  const cerrarVentana = () => setVentana(null);

  return (
    <main className={`${CATEGORIA.produccion} pid prg pse pagina-larga mx-auto w-full max-w-[1600px]`}>
      <header className="pid-top">
        <h1 className="pid-title">Plan semanal</h1>
        <span className="pse-jornada">Jornada {fechaCorta(hoy)} {hoy.slice(0, 4)}</span>
      </header>

      {areasQ.isSuccess && !puede && <div className="pid-banner">Modo consulta: solo el Jefe de Producción puede crear, publicar o reprogramar cronogramas.</div>}
      {fallo && <div className="pid-banner error" role="alert">{mensajeError(fallo)}</div>}
      {mensaje && (
        <div className={`pid-banner aviso-fijo ${mensaje.tipo}`} role={mensaje.tipo === "error" ? "alert" : "status"}>
          {mensaje.texto}{" "}
          <button type="button" className="pid-link" onClick={() => setMensaje(null)}>Cerrar</button>
        </div>
      )}
      {areasQ.isSuccess && areas.length === 0 && (
        <div className="pid-banner">No hay áreas de producción registradas. Créalas en «Máquinas y límites» para poder programar.</div>
      )}

      {areas.length > 0 && (
        <nav className="pse-tabs" aria-label="Área">
          {[...areas.map(a => ({ id: a.id as Tab, nombre: a.nombre })), { id: TODAS as Tab, nombre: "Todas" }].map(t => (
            <button key={t.id} type="button" aria-pressed={t.id === tabActual} onClick={() => cambiarTab(t.id)}>{t.nombre}</button>
          ))}
        </nav>
      )}

      <div ref={planRef} className="pse-cols arriba">
        <CalendarioSemanas
          anio={vistaMes.anio}
          mes={vistaMes.mes}
          semanas={semanas}
          hoy={hoy}
          seleccion={semana}
          entregas={entregas}
          onMes={cambiarMes}
          onSelect={irASemana}
          celda={celda}
        />
        <PlanElegido
          titulo={titulo}
          estado={estado}
          fechas={cronograma ? `Semana ${numeroSemana} · ${rango}` : rango}
          resumen={resumen}
          acciones={botones}
          enlaces={enlaces}
          puntos={puntos}
          onPunto={resolver}
          nota={nota}
          motivo={reprograma ? { valor: activa.motivo, onChange: motivo => setEdicion({ ...activa, motivo, cambios: true }) } : undefined}
        />
      </div>

      {tabActual === TODAS ? (
        areas.length > 0 && <TodasLasAreas areas={areas} integral={integral} lista={deSemana} lunes={semana} onAbrir={cambiarTab} />
      ) : area && (
        <div className="pse-cols">
          <div ref={pendientesRef}>
            <IdsPendientes
              key={`${area.id}-${semana}`}
              ids={sinProgramar}
              cargando={pendQ.isPending || Boolean(cronograma && !tablero)}
              borrador={activa?.lineas}
              seleccion={seleccion}
              onSeleccion={setSeleccion}
              maquinas={area.maquinas}
              saldos={saldos}
              onSaldos={agregarSaldosAnteriores}
              onAsignar={agregar}
              hoy={hoy}
              lunes={semana}
            />
          </div>
          <ProgramaTrabajo
            maquinas={area.maquinas}
            grupos={tablero?.maquinas ?? []}
            borrador={activa?.lineas}
            onChange={actualizar}
            onSoltar={agregar}
            onAvance={setAvance}
            lunes={semana}
            hoy={hoy}
            puntos={puntos}
            cargando={!semanaLista || Boolean(cronograma && !tablero)}
          />
        </div>
      )}

      <Ventana abierta={ventana === "materiales"} onCerrar={cerrarVentana} ancha titulo="Materiales del plan" subtitulo={activa?.cambios ? "Según lo último guardado: los cambios sin guardar no están incluidos." : titulo}>
        <ConsolidadoMateriales lineas={lineasTablero} onAvance={setAvance} />
      </Ventana>
      <Ventana abierta={ventana === "archivo"} onCerrar={cerrarVentana} ancha titulo="Archivo de cronogramas">
        <ArchivoCronogramas
          lista={[...new Map([...lista, ...deSemana].map(c => [c.id, c])).values()]}
          areas={areas}
          semana={semana}
          onCargar={cargarDesdeArchivo}
          onVer={c => setDocumento({ planId: c.id, version: null })}
          onCola={c => setColaId(c.id)}
          onEvaluar={c => setEvaluacionId(c.id)}
        />
      </Ventana>
      {cronograma && (
        <Ventana abierta={ventana === "versiones"} onCerrar={cerrarVentana} ancha titulo={`Versiones del cronograma N° ${cronograma.numero}`}>
          <VersionesCronograma
            cronograma={cronograma}
            versiones={historialQ.data ?? []}
            cargando={historialQ.isPending}
            onVer={version => setDocumento({ planId: cronograma.id, version })}
          />
        </Ventana>
      )}
      {colaId !== null && <ColaTrabajoModal key={colaId} planId={colaId} versionInicial={null} puede={puede} onCerrar={() => setColaId(null)} />}
      {evaluacionId !== null && (
        <EvaluacionModal
          planId={evaluacionId}
          puede={puede}
          ocupado={ocupado}
          onCerrar={() => setEvaluacionId(null)}
          onVerCronograma={id => setDocumento({ planId: id, version: null })}
          onSiguienteCiclo={siguienteCiclo}
        />
      )}
      <AvanceProductivoModal linea={avance} hoy={hoy} onCerrar={() => setAvance(null)} />
      {/* Va al final para quedar encima si se abre desde otra ventana. */}
      {documento && <DocumentoCronogramaModal planId={documento.planId} version={documento.version} onCerrar={() => setDocumento(null)} />}
    </main>
  );
}
