/**
 * Panel aeropuerto — qué hace cada máquina de un área, para un monitor en la planta.
 * El tablero es solo para mirar: se actualiza solo, puede rotar las áreas y avisa si deja de recibir datos.
 */
import { useEffect, useMemo, useRef } from "react";
import { Factory, Maximize, RefreshCw } from "lucide-react";
import { Link, useSearchParams } from "react-router-dom";

import { CATEGORIA } from "@/app/config/categorias";
import { LoadingState } from "@/components/ui/States";
import PanelTablero from "./PanelTablero";
import { useAreasProgramacion, usePanel } from "./programacion.hooks";
import { mensajeError, normalizar, ordenarAreas } from "./programacion.model";
import "../pedidos-ids/pedidos-ids.css";
import "./programacion.css";
import "./panel-aeropuerto.css";

const SEGUNDOS_POR_AREA = 15;
const hora = (ms: number) => new Date(ms).toLocaleTimeString("es-BO", { hour: "2-digit", minute: "2-digit", hour12: false });

export default function PanelAeropuertoPage() {
  const [params, setParams] = useSearchParams();
  const tablero = useRef<HTMLElement>(null);
  const areasQ = useAreasProgramacion();
  const areas = useMemo(() => ordenarAreas(areasQ.data?.areas ?? []), [areasQ.data]);
  const area = areas.find(a => a.id === Number(params.get("area")))
    ?? areas.find(a => normalizar(a.nombre).includes("extrus"))
    ?? areas[0]
    ?? null;
  const rotar = params.get("rotar") === "1";
  const q = usePanel(area?.id ?? null);

  // Las áreas sin máquinas no entran en la rotación.
  const conMaquinas = areas.filter(a => a.maquinas.length > 0);
  const proxima = conMaquinas[(conMaquinas.findIndex(a => a.id === area?.id) + 1) % conMaquinas.length]?.id;
  const rotando = rotar && proxima !== undefined && proxima !== area?.id;
  const ver = (id: number, conRotacion: boolean) =>
    setParams({ area: String(id), ...(conRotacion && { rotar: "1" }) }, { replace: true });

  useEffect(() => {
    if (!rotando) return;
    const id = setTimeout(
      () => setParams({ area: String(proxima), rotar: "1" }, { replace: true }),
      SEGUNDOS_POR_AREA * 1000,
    );
    return () => clearTimeout(id);
  }, [rotando, proxima, setParams]);

  if (areasQ.isLoading) return <LoadingState message="Cargando pantalla de planta…" />;

  const alerta = !q.error ? null
    : q.data ? `Sin conexión con el sistema. Datos de las ${hora(q.dataUpdatedAt)}.` : mensajeError(q.error);

  return (
    <main className={`${CATEGORIA.produccion} pid prg mx-auto w-full max-w-[1920px]`}>
      <header className="pid-top">
        <div>
          <div className="pid-eyebrow">INCORE / Trazabilidad y control</div>
          <h1 className="pid-title">Pantalla de planta</h1>
          <p className="pid-subtitle">Qué hace cada máquina ahora, para el monitor de la planta</p>
        </div>
        <div className="pid-top-actions">
          <Link className="pid-btn" to={area ? `/produccion/cola?area=${area.id}` : "/produccion/cola"}>Volver a Trabajos del día</Link>
          <button type="button" className="pid-btn" aria-pressed={rotar} disabled={!area || conMaquinas.length < 2} onClick={() => area && ver(area.id, !rotar)}>
            <RefreshCw /> {rotar ? "Dejar de rotar" : "Rotar áreas"}
          </button>
          <button type="button" className="pid-btn blue" disabled={!q.data} onClick={() => void tablero.current?.requestFullscreen?.()}>
            <Maximize /> Pantalla completa
          </button>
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
              <button key={a.id} type="button" className={`prg-tab${a.id === area.id ? " sel" : ""}`} aria-pressed={a.id === area.id} onClick={() => ver(a.id, rotar)}>
                <Factory /> {a.nombre}
              </button>
            ))}
          </nav>
          <section ref={tablero} className="aero" aria-label={`Panel de ${area.nombre}`}>
            {rotando && <i key={area.id} className="aero-rotacion" style={{ animationDuration: `${SEGUNDOS_POR_AREA}s` }} aria-hidden="true" />}
            {q.data ? <PanelTablero panel={q.data} alerta={alerta} />
              : alerta ? <p className="aero-alerta" role="alert">{alerta}</p>
              : <p className="aero-vacio">Cargando…</p>}
          </section>
        </>
      )}
    </main>
  );
}
