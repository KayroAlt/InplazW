/**
 * Registro por área — la hoja de trabajo que llena el operador en Extrusión, Flexografía, Refilado y Confección.
 * A Flexografía solo llegan los ID con impresión y a Refilado los que se cortan a medida: así lo decide su ruta.
 */
import { useMemo } from "react";
import { useSearchParams } from "react-router-dom";

import { LoadingState } from "@/components/ui/States";
import { useEjecucion } from "../ejecucion/ejecucion.hooks";
import { fmt, fmtPct, mensajeError } from "../programacion/programacion.model";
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
  const valida = ids.some(id => id.operaciones.some(o => o.id === pedida && o.clave === area.clave));
  const etapa = valida ? pedida : trabajos[0]?.etapa.id ?? null;

  if (q.isLoading) return <LoadingState message="Cargando trabajos…" />;

  return (
    <main className="pid prg mx-auto w-full max-w-[1600px]">
      <header className="pid-top">
        <div>
          <div className="pid-eyebrow">INCORE / Producción</div>
          <h1 className="pid-title">Registro por área</h1>
          <p className="pid-subtitle">Hoja de trabajo del operador</p>
        </div>
      </header>
      {q.error && <div className="pid-banner error" role="alert">{mensajeError(q.error)}</div>}

      <nav className="prg-tabs" aria-label="Áreas de producción">
        {AREAS.map(a => (
          <button key={a.clave} type="button" className={`prg-tab${a.clave === area.clave ? " sel" : ""}`} aria-pressed={a.clave === area.clave} onClick={() => setParams({ area: a.clave }, { replace: true })}>
            {a.nombre} ({trabajosDe(ids, a.clave).length})
          </button>
        ))}
      </nav>
      <div className="reg-cuerpo">
        {trabajos.length === 0 && (
          <p className="pid-empty">No hay trabajos en {area.nombre}.{area.clave === "flexografia" ? " Aquí solo aparecen los ID con impresión." : area.clave === "refilado" ? " Aquí solo aparecen los ID con «Cortar a medida» en el pedido." : ""}</p>
        )}
        <div className="reg-trabajos" role="group" aria-label={`Trabajos de ${area.nombre}`}>
          {trabajos.map(t => {
            const estado = estadoDe(t);
            const avance = Math.min(100, Math.max(0, t.fase?.avance ?? 0));
            return (
              <button key={t.etapa.id} type="button" className={`reg-trabajo${t.etapa.id === etapa ? " sel" : ""}`} aria-pressed={t.etapa.id === etapa} onClick={() => setParams({ area: area.clave, etapa: String(t.etapa.id) }, { replace: true })}>
                <span className="reg-linea"><b>{t.etapa.equipo.codigo}</b><span className={`pid-badge ${estado.tono}`}>{estado.label}</span></span>
                <strong>{t.id.orden_produccion.numero}</strong>
                <small>{[t.id.producto?.nombre, t.id.producto?.medida].filter(Boolean).join(" · ")}</small>
                <span className="reg-barra"><i style={{ width: `${avance}%` }} /></span>
                <small>{fmt(t.fase?.hecho_kg ?? null)} de {fmt(t.fase?.objetivo_kg ?? null)} kg · {fmtPct(t.fase?.avance ?? null)}</small>
              </button>
            );
          })}
        </div>
        {etapa !== null && <HojaTrabajo key={etapa} etapa={etapa} area={area.clave} />}
      </div>
    </main>
  );
}
