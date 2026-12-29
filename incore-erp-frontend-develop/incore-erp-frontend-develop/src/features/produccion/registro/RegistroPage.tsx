/**
 * Anotar producción: la hoja de trabajo que llena el operador en Extrusión, Flexografía, Refilado y Confección.
 * En el celular se elige primero la máquina y después se ve solo su hoja; en la computadora, las dos a la vez.
 * A Flexografía solo llegan los ID con impresión y a Refilado los que se cortan a medida: así lo decide su ruta.
 */
import { useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";

import { CATEGORIA } from "@/app/config/categorias";
import { LoadingState } from "@/components/ui/States";
import { useListaDetalle } from "@/hooks/usePosicion";
import { useEjecucion } from "../ejecucion/ejecucion.hooks";
import { mensajeError } from "../programacion/programacion.model";
import { HojaTrabajo } from "./HojaTrabajo";
import { Maquinas } from "./Maquinas";
import { AREAS, porMaquina, trabajosDe, type Trabajo } from "./registro.model";
import { guardarUltima, leerUltima } from "./ultima";
import "../pedidos-ids/pedidos-ids.css";
import "../programacion/programacion.css";
import "../ejecucion/ejecucion.css";
import "../listas.css";
import "./registro.css";

export default function RegistroPage() {
  const [params, setParams] = useSearchParams();
  const q = useEjecucion();
  /** Se lee al entrar: si cambiara al tocar otra máquina, la lista se movería bajo el dedo. */
  const [ultima] = useState(leerUltima);
  /** El que se abre solo en la computadora: se fija una vez por área para que no cambie mientras se escribe. */
  const [primeros, setPrimeros] = useState<Record<string, number>>({});
  const area = AREAS.find(a => a.clave === (params.get("area") ?? ultima.area)) ?? AREAS[0];
  const mia = ultima.maquinas?.[area.clave];
  const ids = useMemo(() => q.data?.ids ?? [], [q.data]);
  const trabajos = useMemo(() => trabajosDe(ids, area.clave), [ids, area.clave]);
  // Una etapa recién terminada sale de la lista, pero su hoja sigue abierta.
  const existe = (etapa: number | null) => ids.some(id => id.operaciones.some(o => o.id === etapa && o.clave === area.clave));
  const pedida = Number(params.get("etapa")) || null;
  const elegida = existe(pedida) ? pedida : null;

  const primero = primeros[area.clave] ?? null;
  if (!existe(primero) && trabajos.length > 0) {
    const { listas, esperan } = porMaquina(trabajos);
    const maquina = [...listas, ...esperan].find(m => m.codigo === mia) ?? listas[0] ?? esperan[0];
    setPrimeros({ ...primeros, [area.clave]: maquina.trabajos[0].etapa.id });
  }
  const etapa = elegida ?? (existe(primero) ? primero : null);
  const { lista, detalle } = useListaDetalle(elegida, !q.isLoading);

  if (q.isLoading) return <LoadingState message="Cargando trabajos…" />;

  const elegir = (t: Trabajo) => {
    guardarUltima(area.clave, t.etapa.equipo.codigo);
    setParams({ area: area.clave, etapa: String(t.etapa.id) });
  };

  return (
    <main className={`${CATEGORIA.produccion} pid prg reg pagina-larga mx-auto w-full max-w-[1600px]${elegida ? " reg-elegida" : ""}`}>
      <header className="pid-top">
        <h1 className="pid-title">Anotar producción</h1>
      </header>
      {q.error && <div className="pid-banner error" role="alert">{mensajeError(q.error)}</div>}

      <nav className="prg-tabs" aria-label="Áreas de producción">
        {AREAS.map(a => (
          <button key={a.clave} type="button" className={`prg-tab${a.clave === area.clave ? " sel" : ""}`} aria-pressed={a.clave === area.clave} onClick={() => { guardarUltima(a.clave); setParams({ area: a.clave }, { replace: true }); }}>
            {a.nombre} <span className="reg-cuenta">({trabajosDe(ids, a.clave).length})</span>
          </button>
        ))}
      </nav>
      <div className="reg-cuerpo">
        {trabajos.length === 0 && !(q.error && !ids.length) && (
          <p className="pid-empty reg-vacio">No hay trabajos en {area.nombre}.{area.clave === "flexografia" ? " Aquí solo aparecen los ID con impresión." : area.clave === "refilado" ? " Aquí solo aparecen los ID con «Cortar a medida» en el pedido." : ""}</p>
        )}
        {trabajos.length > 0 && <Maquinas key={area.clave} area={area.nombre} trabajos={trabajos} mia={mia} etapa={etapa} caja={lista} onElegir={elegir} />}
        <div ref={detalle} className="reg-lado">
          {etapa !== null && <HojaTrabajo key={etapa} etapa={etapa} area={area.clave} onVolver={() => setParams({ area: area.clave })} />}
        </div>
      </div>
    </main>
  );
}
