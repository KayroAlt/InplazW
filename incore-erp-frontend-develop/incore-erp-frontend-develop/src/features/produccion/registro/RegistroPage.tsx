/**
 * Anotar producción: la hoja de trabajo que llena el operador en Extrusión, Flexografía, Refilado y Confección.
 * En el celular se elige primero el trabajo y después se ve solo su hoja; en la computadora, los dos a la vez.
 * A Flexografía solo llegan los ID con impresión y a Refilado los que se cortan a medida: así lo decide su ruta.
 */
import { useMemo } from "react";
import { useSearchParams } from "react-router-dom";

import { LoadingState } from "@/components/ui/States";
import { useEjecucion } from "../ejecucion/ejecucion.hooks";
import { fmt, num, mensajeError } from "../programacion/programacion.model";
import { Barra } from "./Barra";
import { HojaTrabajo } from "./HojaTrabajo";
import { AREAS, estadoDe, trabajosDe } from "./registro.model";
import "../pedidos-ids/pedidos-ids.css";
import "../programacion/programacion.css";
import "../ejecucion/ejecucion.css";
import "./registro.css";

export default function RegistroPage() {
  const [params, setParams] = useSearchParams();
  const q = useEjecucion();
  const area = AREAS.find(a => a.clave === params.get("area")) ?? AREAS[0];
  const ids = useMemo(() => q.data?.ids ?? [], [q.data]);
  const trabajos = useMemo(() => trabajosDe(ids, area.clave), [ids, area.clave]);
  // Una etapa recién terminada sale de la lista, pero su hoja sigue abierta.
  const pedida = Number(params.get("etapa")) || null;
  const elegida = ids.some(id => id.operaciones.some(o => o.id === pedida && o.clave === area.clave));
  const etapa = elegida ? pedida : trabajos[0]?.etapa.id ?? null;

  if (q.isLoading) return <LoadingState message="Cargando trabajos…" />;

  return (
    <main className={`pid prg reg mx-auto w-full max-w-[1600px]${elegida ? " reg-elegida" : ""}`}>
      <header className="pid-top">
        <h1 className="pid-title">Anotar producción</h1>
      </header>
      {q.error && <div className="pid-banner error" role="alert">{mensajeError(q.error)}</div>}

      <nav className="prg-tabs" aria-label="Áreas de producción">
        {AREAS.map(a => (
          <button key={a.clave} type="button" className={`prg-tab${a.clave === area.clave ? " sel" : ""}`} aria-pressed={a.clave === area.clave} onClick={() => setParams({ area: a.clave }, { replace: true })}>
            {a.nombre} <span className="reg-cuenta">({trabajosDe(ids, a.clave).length})</span>
          </button>
        ))}
      </nav>
      <div className="reg-cuerpo">
        {trabajos.length === 0 && (
          <p className="pid-empty reg-vacio">No hay trabajos en {area.nombre}.{area.clave === "flexografia" ? " Aquí solo aparecen los ID con impresión." : area.clave === "refilado" ? " Aquí solo aparecen los ID con «Cortar a medida» en el pedido." : ""}</p>
        )}
        {trabajos.length > 0 && (
          <div className="reg-trabajos" role="group" aria-label={`Trabajos de ${area.nombre}`}>
            <h2>¿Con qué máquina trabajas?</h2>
            {trabajos.map(t => {
              const estado = estadoDe(t, area.clave);
              const empezo = num(t.fase?.hecho_kg) > 0;
              return (
                <button key={t.etapa.id} type="button" className={`reg-trabajo${t.etapa.id === etapa ? " sel" : ""}`} aria-pressed={t.etapa.id === etapa} onClick={() => setParams({ area: area.clave, etapa: String(t.etapa.id) })}>
                  <span className="reg-linea"><strong>{t.etapa.equipo.codigo}</strong><span className={`pid-badge ${estado.tono}`}>{estado.label}</span></span>
                  <span>{[t.id.orden_produccion.numero, t.id.producto?.nombre, t.id.producto?.medida].filter(Boolean).join(" · ")}</span>
                  {empezo && <Barra avance={t.fase?.avance} />}
                  <small>
                    {empezo
                      ? `${fmt(t.fase?.hecho_kg ?? null, 2)} de ${fmt(t.fase?.objetivo_kg ?? null, 0)} kg`
                      : t.fase?.objetivo_kg ? `${fmt(t.fase.objetivo_kg, 0)} kg por hacer` : "Sin objetivo en kg"}
                  </small>
                  <span className={`reg-toca${estado.toca ? "" : " falta"}`}>{estado.accion}</span>
                </button>
              );
            })}
          </div>
        )}
        {etapa !== null && <HojaTrabajo key={etapa} etapa={etapa} area={area.clave} onVolver={() => setParams({ area: area.clave })} />}
      </div>
    </main>
  );
}
