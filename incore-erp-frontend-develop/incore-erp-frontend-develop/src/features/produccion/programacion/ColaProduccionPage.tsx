/**
 * Trabajos del día: qué hace cada máquina en la jornada, cómo va y qué falta ponerle del plan de la semana.
 * Los datos vienen de /api/v1/produccion/cronogramas/trabajos-dia/; poner, quitar y ordenar usan la misma cola que Plan semanal.
 */
import { useMemo, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";

import { CATEGORIA } from "@/app/config/categorias";
import { LoadingState } from "@/components/ui/States";
import { useAbiertoALaVista, usePosicion } from "@/hooks/usePosicion";
import { Hecho } from "../materiales/piezas";
import { Barra } from "../registro/Barra";
import { HistorialCola } from "./components/HistorialCola";
import { MaquinasDia } from "./components/MaquinasDia";
import { FaltaPonerLista, Repartir, type Lineas } from "./components/PonerTrabajo";
import { construirPdfCola } from "./programacion-pdf";
import { programacionApi } from "./programacion.api";
import { useAccionesCola, useAreasProgramacion, useCola, useTrabajosDia } from "./programacion.hooks";
import { addDays, esFechaIso, lunesDe, mensajeError, normalizar, num, ordenarAreas, toIso } from "./programacion.model";
import type { DetalleDia, FaltaPoner, ResumenAreaDia, TrabajosDia } from "./programacion.types";
import { diaCorto, diaLargo, enDia, fechaTexto, kgTexto, kgTotal, lista, queSigue, resumenArea, type AccionSiguiente } from "./trabajos-dia.model";
import "../pedidos-ids/pedidos-ids.css";
import "./programacion.css";
import "../ejecucion/ejecucion.css";
import "../registro/registro.css";
import "./trabajos-dia.css";
import "../listas.css";

const TODAS = "todas";

export default function ColaProduccionPage() {
  usePosicion();
  const [params, setParams] = useSearchParams();
  const areasQ = useAreasProgramacion();
  const areas = useMemo(() => ordenarAreas(areasQ.data?.areas ?? []), [areasQ.data]);

  const jornadaUrl = params.get("jornada");
  const elegida = esFechaIso(jornadaUrl) ? jornadaUrl : null;
  const todas = params.get("area") === TODAS;
  const area = todas ? null : areas.find(a => a.id === Number(params.get("area")))
    ?? areas.find(a => normalizar(a.nombre).includes("extrus"))
    ?? areas[0]
    ?? null;
  const q = useTrabajosDia(elegida, area?.id ?? null, areas.length > 0);
  const datos = q.data;
  const hoy = datos?.hoy ?? areasQ.data?.jornada_operativa ?? toIso(new Date());
  const jornada = elegida ?? hoy;

  const ir = (cambios: { area?: number | typeof TODAS; jornada?: string }) => {
    const siguiente = new URLSearchParams(params);
    if (cambios.area) siguiente.set("area", String(cambios.area));
    if (cambios.jornada === hoy) siguiente.delete("jornada");
    else if (cambios.jornada) siguiente.set("jornada", cambios.jornada);
    setParams(siguiente, { replace: true });
  };

  if (areasQ.isLoading) return <LoadingState message="Cargando trabajos del día…" />;

  const resumen = new Map(datos?.areas.map(a => [a.id, a]));
  const lunes = lunesDe(jornada);
  // Al cambiar de área o de día se conservan los datos anteriores: no se muestran como si fueran los nuevos.
  const listos = datos && !q.isPlaceholderData ? datos : undefined;
  const actual = area && resumen.get(area.id);

  return (
    <main className={`${CATEGORIA.produccion} pid prg reg dia pagina-larga mx-auto w-full max-w-[1600px]`}>
      <header className="pid-top">
        <h1 className="pid-title">Trabajos del día</h1>
        <div className="pid-top-actions">
          <Link className="pid-btn" to={area ? `/produccion/panel?area=${area.id}` : "/produccion/panel"}>Pantalla de planta</Link>
        </div>
      </header>

      {areasQ.error && <div className="pid-banner error" role="alert">{mensajeError(areasQ.error)}</div>}
      {areasQ.isSuccess && !areas.length && (
        <div className="pid-banner">No hay áreas de producción registradas. Créalas en «Máquinas y límites».</div>
      )}

      {areas.length > 0 && (
        <>
          <div className="dia-areas" role="group" aria-label="Área">
            {areas.map(a => {
              const r = resumen.get(a.id);
              const sel = a.id === area?.id;
              return (
                <button key={a.id} type="button" className={`dia-area${sel ? " sel" : ""}`} aria-pressed={sel} onClick={() => ir({ area: a.id })}>
                  {a.nombre}<small>{r && !q.isPlaceholderData ? resumenArea(r, jornada < hoy).corto : "…"}</small>
                </button>
              );
            })}
            <button type="button" className={`dia-area${todas ? " sel" : ""}`} aria-pressed={todas} onClick={() => ir({ area: TODAS })}>Todas<small>Resumen</small></button>
          </div>

          <div className="dia-dias" role="group" aria-label="Día">
            {Array.from({ length: 7 }, (_, i) => addDays(lunes, i)).map(fecha => {
              const kg = listos?.dias.find(d => d.fecha === fecha)?.kg_hechos;
              const clases = `dia-dia${fecha === jornada ? " sel" : ""}${fecha === hoy ? " hoy" : ""}`;
              return (
                <button key={fecha} type="button" className={clases} aria-pressed={fecha === jornada} aria-label={`${fecha === hoy ? "Hoy, " : ""}${diaLargo(fecha)}`} onClick={() => ir({ jornada: fecha })}>
                  {fecha === hoy ? "Hoy" : diaCorto(fecha)}
                  <b>{Number(fecha.slice(8))}</b>
                  <small>{fecha > hoy ? "Preparar" : kg === undefined ? "…" : `${kgTotal(kg)} kg hechos`}</small>
                </button>
              );
            })}
          </div>

          {q.error && <div className="pid-banner error" role="alert">{mensajeError(q.error)}</div>}
          {!listos && !q.error && <p className="pid-empty">Cargando…</p>}
          {listos && todas && <TodasLasAreas datos={listos} areas={areas} onAbrir={id => ir({ area: id })} />}
          {listos && actual && (
            <DiaDeArea
              key={`${actual.id}-${jornada}`}
              datos={listos}
              area={actual}
              puede={areasQ.data?.puede_programar ?? false}
              onJornada={fecha => ir({ jornada: fecha })}
            />
          )}
        </>
      )}
    </main>
  );
}

function TodasLasAreas({ datos, areas, onAbrir }: { datos: TrabajosDia; areas: Array<{ id: number }>; onAbrir: (id: number) => void }) {
  return (
    <section className="dia-todas" aria-label="Todas las áreas">
      {areas.map(({ id }) => {
        const area = datos.areas.find(a => a.id === id);
        if (!area) return null;
        const r = resumenArea(area, datos.jornada < datos.hoy);
        return (
          <article key={id} className="pid-card reg-tarjeta" aria-label={area.nombre}>
            <h2>{area.nombre}</h2>
            {r.avance !== null && <Barra avance={r.avance} />}
            <b>{r.titulo}</b>
            {r.detalle && <p className="reg-nota">{r.detalle}</p>}
            <button type="button" className="reg-boton" onClick={() => onAbrir(id)}>Abrir {area.nombre}</button>
          </article>
        );
      })}
    </section>
  );
}

function DiaDeArea({ datos, area, puede, onJornada }: {
  datos: TrabajosDia;
  area: ResumenAreaDia;
  puede: boolean;
  onJornada: (fecha: string) => void;
}) {
  const { jornada, hoy, detalle } = datos;
  const navegar = useNavigate();
  const acciones = useAccionesCola();
  /** Trabajos que se están repartiendo: se fijan al empezar para que una actualización no los cambie. */
  const [reparto, setReparto] = useState<FaltaPoner[] | null>(null);
  const [poniendo, setPoniendo] = useState<number | null>(null);
  const [cambiando, setCambiando] = useState<string | null>(null);
  const [vista, setVista] = useState<"maquinas" | "falta">("maquinas");
  const [aviso, setAviso] = useState("");
  const [error, setError] = useState("");

  useAbiertoALaVista(cambiando ?? poniendo, ".dia-cambiar");

  const editable = puede && detalle !== null && !detalle.bloqueo;
  const ocupado = acciones.habilitar.isPending || acciones.retirar.isPending || acciones.reordenar.isPending;
  const sigue = queSigue(datos, area, puede);
  const carga = num(area.kg_carga);

  const cerrar = () => { setReparto(null); setPoniendo(null); setCambiando(null); setAviso(""); setError(""); };
  const onError = (e: unknown) => setError(mensajeError(e));

  const poner = (d: DetalleDia, lineas: Lineas) => {
    setError("");
    const nombres = lineas.map(l => {
      const t = d.falta_poner.find(x => x.orden_produccion.id === l.orden_produccion);
      return t ? `${t.orden_produccion.numero} en ${t.equipo.codigo} con ${kgTexto(l.kg)} kg` : "";
    }).filter(Boolean);
    acciones.habilitar.mutate({ id: d.cronograma.id, jornada, lineas }, {
      onSuccess: () => { cerrar(); setAviso(`Listo para ${enDia(jornada, hoy)}: ${lista(nombres)}.`); },
      onError,
    });
  };

  const seguir: Record<AccionSiguiente, () => void> = {
    poner: () => {
      cerrar();
      const ids = detalle?.maquinas.map(m => m.propuesta) ?? [];
      setReparto(detalle?.falta_poner.filter(t => ids.includes(t.orden_produccion.id)) ?? []);
    },
    plan: () => navegar("/produccion/programacion"),
    hoy: () => onJornada(hoy),
    ejecucion: () => navegar(`/produccion/ejecucion?${sigue.abre?.id ? `id=${sigue.abre.id}` : `buscar=${sigue.abre?.numero ?? ""}`}`),
    planta: () => navegar(`/produccion/panel?area=${area.id}`),
  };

  const formulario = { jornada, hoy, ocupado, error, onPoner: (lineas: Lineas) => { if (detalle) poner(detalle, lineas); } };

  return (
    <>
      <Hecho mensaje={aviso} />
      {detalle && detalle.sin_reponer.length > 0 && (
        <div className="pid-banner reg-aviso">El plan cambió: vuelve a poner {lista(detalle.sin_reponer)}.</div>
      )}

      <section className="pid-card dia-sigue" aria-label="Qué sigue">
        <span className="reg-nota">{fechaTexto(jornada, hoy)}</span>
        {reparto && editable ? (
          <Repartir trabajos={reparto} {...formulario} onVolver={cerrar} />
        ) : (
          <div className="dia-principal">
            <div>
              <h2>{sigue.titulo}</h2>
              {sigue.detalle && <p className="reg-nota">{sigue.detalle}</p>}
            </div>
            <button type="button" className="reg-boton verde" onClick={seguir[sigue.accion]}>{sigue.boton}</button>
          </div>
        )}
        {detalle && carga > 0 && jornada === hoy && !reparto && (
          <div className="eje-avance">
            <Barra avance={(num(area.kg_hechos) / carga) * 100} />
            <b>Hecho hoy: {kgTotal(area.kg_hechos)} de {kgTotal(carga)} kg</b>
          </div>
        )}
        {detalle && num(detalle.kg_rechazados) >= 0.5 && (
          <span className="dia-aviso mal">Calidad rechazó {kgTotal(detalle.kg_rechazados)} kg de lo hecho: no cuentan como cumplidos.</span>
        )}
      </section>

      {detalle && (
        <>
          {!detalle.bloqueo && (
            <div className="dia-pestanas" role="group" aria-label="Ver">
              {([["maquinas", "Máquinas"], ["falta", `Falta poner (${detalle.falta_poner.length})`]] as const).map(([clave, texto]) => (
                <button key={clave} type="button" className={`reg-chip${vista === clave ? " sel" : ""}`} aria-pressed={vista === clave} onClick={() => { cerrar(); setVista(clave); }}>{texto}</button>
              ))}
            </div>
          )}
          <div className={`dia-cols${detalle.bloqueo ? " sola" : ` ver-${vista}`}`}>
            <section aria-label="Máquinas">
              <h2>Máquinas</h2>
              <MaquinasDia
                detalle={detalle}
                jornada={jornada}
                hoy={hoy}
                abierto={cambiando}
                onAbrir={clave => { cerrar(); setCambiando(clave); }}
                acciones={editable ? {
                  ocupado,
                  error,
                  onOrden: (equipo, habilitaciones) => {
                    setError("");
                    acciones.reordenar.mutate({ id: detalle.cronograma.id, jornada, equipo, habilitaciones }, { onError });
                  },
                  onQuitar: (m, t, motivo) => {
                    setError("");
                    acciones.retirar.mutate({ id: detalle.cronograma.id, habilitaciones: t.habilitaciones, motivo, jornada }, {
                      onSuccess: () => {
                        cerrar();
                        setAviso(`${t.orden_produccion.numero} salió de ${m.equipo.codigo}. Sus ${kgTexto(t.kg_falta)} kg volvieron a «falta poner».`);
                      },
                      onError,
                    });
                  },
                } : null}
              />
            </section>
            {!detalle.bloqueo && (
              <section aria-label="Del plan, falta poner">
                <h2>Del plan, falta poner ({detalle.falta_poner.length})</h2>
                <FaltaPonerLista trabajos={detalle.falta_poner} abierto={poniendo} onAbrir={id => { cerrar(); setPoniendo(id); }} puede={editable} {...formulario} />
              </section>
            )}
          </div>
        </>
      )}

      <MasOpciones jornada={jornada} detalle={detalle} onJornada={onJornada} />
    </>
  );
}

function MasOpciones({ jornada, detalle, onJornada }: { jornada: string; detalle: DetalleDia | null; onJornada: (fecha: string) => void }) {
  const [historial, setHistorial] = useState(false);
  const [error, setError] = useState("");
  const plan = detalle?.cronograma;
  const q = useCola(historial && plan ? plan.id : null, { jornada, historial: 1 });

  const descargar = async () => {
    if (!plan) return;
    setError("");
    try {
      construirPdfCola(await programacionApi.cola(plan.id, { jornada })).guardar(`Cola_N${plan.numero}_${jornada}`);
    } catch (e) {
      setError(mensajeError(e));
    }
  };

  return (
    <details className="reg-mas">
      <summary>Más opciones</summary>
      <div className="dia-opciones">
        <label>
          Ver otra semana
          <input type="date" className="pid-input" value={jornada} onChange={e => { if (esFechaIso(e.target.value)) onJornada(e.target.value); }} />
        </label>
        {plan && <button type="button" className="reg-enlace" aria-expanded={historial} onClick={() => setHistorial(v => !v)}>Historial de la semana</button>}
        {plan && <button type="button" className="reg-enlace" onClick={() => void descargar()}>Descargar PDF</button>}
        <Link className="reg-enlace" to="/produccion/programacion">Ir a Plan semanal</Link>
      </div>
      {error && <p className="reg-error" role="alert">{error}</p>}
      {historial && plan && (
        q.error ? <p className="reg-error" role="alert">{mensajeError(q.error)}</p>
          : q.data?.historial ? <HistorialCola trabajos={q.data.historial} />
            : <p className="pid-empty">Cargando…</p>
      )}
    </details>
  );
}
