/**
 * Ejecución: qué le falta a cada ID, a quién le toca y el botón de ese paso, desde crear su ruta hasta que Almacenes lo recibe.
 * Lo registrado aquí mueve los avances de Pedidos e IDs, Plan semanal y Trabajos del día.
 */
import { useMemo, useState } from "react";
import { ChevronRight } from "lucide-react";
import { useSearchParams } from "react-router-dom";

import { CATEGORIA } from "@/app/config/categorias";
import { LoadingState } from "@/components/ui/States";
import { useListaDetalle } from "@/hooks/usePosicion";
import { fmt, fmtPct, mensajeError } from "../programacion/programacion.model";
import { DetalleId } from "./components/DetalleId";
import { useEjecucion } from "./ejecucion.hooks";
import { enGrupo, FILTROS, filtrarIds, nombreProducto, tareaDe, TONO_GRUPO, type Grupo } from "./ejecucion.model";
import { Reporte } from "./reporte/Reporte";
import "../pedidos-ids/pedidos-ids.css";
import "../programacion/programacion.css";
import "../registro/registro.css";
import "./ejecucion.css";
import "../listas.css";

export default function EjecucionPage() {
  const [params, setParams] = useSearchParams();
  const [grupo, setGrupo] = useState<Grupo | null>(null);
  /** Lo que se buscó desde otra pantalla o desde el buscador de arriba. */
  const buscar = params.get("buscar") ?? "";
  const [llego, setLlego] = useState(buscar);
  const [busqueda, setBusqueda] = useState(buscar);
  if (llego !== buscar) {
    setLlego(buscar);
    if (buscar) setBusqueda(buscar);
  }
  /** El que se abre solo en la computadora: se fija una vez para que no cambie al avanzar o filtrar. */
  const [primero, setPrimero] = useState<number | null>(null);
  const q = useEjecucion();
  const ids = useMemo(() => q.data?.ids ?? [], [q.data]);
  const visibles = useMemo(() => filtrarIds(ids, grupo, busqueda), [ids, grupo, busqueda]);
  const pedido = Number(params.get("id")) || null;
  if (primero === null && visibles.length) setPrimero(visibles[0].orden_produccion.id);
  const elegido = pedido ?? primero;
  const { lista, detalle } = useListaDetalle(pedido, !q.isLoading);

  if (pedido && params.get("vista") === "reporte") return <Reporte key={pedido} id={pedido} onVolver={() => setParams({ id: String(pedido) })} />;
  if (q.isLoading) return <LoadingState message="Cargando ejecución…" />;

  return (
    <main className={`${CATEGORIA.produccion} pid prg reg eje pagina-larga mx-auto w-full max-w-[1600px]${pedido ? " eje-elegida" : ""}`}>
      <header className="pid-top"><h1 className="pid-title">Ejecución</h1></header>
      {q.error && <div className="pid-banner error" role="alert">{mensajeError(q.error)}</div>}

      <div className="eje-cols">
        <section className="eje-trabajos lista-fija" aria-label="Trabajos">
          <div className="reg-chips" role="group" aria-label="¿A quién le toca?">
            {FILTROS.map(f => (
              <button key={f.label} type="button" className={`reg-chip${grupo === f.grupo ? " sel" : ""}`} aria-pressed={grupo === f.grupo} onClick={() => setGrupo(f.grupo)}>
                {f.label} ({ids.filter(id => enGrupo(id, f.grupo)).length})
              </button>
            ))}
          </div>
          <input className="pid-input" type="search" placeholder="Buscar ID, cliente, producto o máquina" aria-label="Buscar ID, pedido, cliente, producto o máquina" value={busqueda} onChange={e => setBusqueda(e.target.value)} />
          {visibles.length === 0 && !(q.error && !ids.length) && <p className="pid-empty">{ids.length ? "No hay trabajos aquí." : "No hay IDs en seguimiento. Genéralos en Pedidos e IDs."}</p>}
          <div ref={lista} className="eje-filas lista-filas">
            {visibles.map(id => {
              const orden = id.orden_produccion;
              const tarea = tareaDe(id);
              return (
                <button key={orden.id} type="button" className={`reg-trabajo eje-trabajo${orden.id === elegido ? " sel" : ""}`} data-elegida={orden.id === elegido} aria-pressed={orden.id === elegido} onClick={() => setParams({ id: String(orden.id) })}>
                  <span>
                    <small>{[orden.numero, nombreProducto(id.producto), id.pedido?.cliente].filter(Boolean).join(" · ")}</small>
                    <strong>{tarea.titulo}</strong>
                    <span className="reg-linea">
                      <span className={`pid-badge ${TONO_GRUPO[tarea.grupo]}`}>{tarea.quien}</span>
                      <small>{id.kg_objetivo ? `${fmt(id.kg_objetivo, 0)} kg · ` : ""}{fmtPct(id.avance_id)}</small>
                    </span>
                  </span>
                  <ChevronRight aria-hidden="true" />
                </button>
              );
            })}
          </div>
        </section>
        <div ref={detalle} className="eje-lado">
          {elegido !== null && <DetalleId key={elegido} id={elegido} onVolver={() => setParams({})} onReporte={() => setParams({ id: String(elegido), vista: "reporte" })} />}
        </div>
      </div>
    </main>
  );
}
