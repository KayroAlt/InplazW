/**
 * Aceptar y homologar — lo que cada OT necesita antes de producir:
 * Comercial la acepta y Almacenes homologa su producto.
 */
import { useMemo, useState } from "react";
import { RefreshCw } from "lucide-react";
import { Link, useSearchParams } from "react-router-dom";

import { LoadingState } from "@/components/ui/States";
import { useListaDetalle } from "@/hooks/usePosicion";
import { fmt, mensajeError } from "../programacion/programacion.model";
import { DetalleOrden } from "./DetalleOrden";
import { useLiberacion } from "./liberacion.api";
import { PASOS_ORDEN, TONO_ORDEN, filtrarOrdenes, rolLiberacion } from "./liberacion.model";
import type { PasoOrden } from "./liberacion.types";
import "../pedidos-ids/pedidos-ids.css";
import "../programacion/programacion.css";
import "../ejecucion/ejecucion.css";
import "../listas.css";
import "./liberacion.css";

export default function LiberacionPage() {
  const [params, setParams] = useSearchParams();
  const [paso, setPaso] = useState<PasoOrden | null>(null);
  const [busqueda, setBusqueda] = useState("");
  const q = useLiberacion();
  const ordenes = useMemo(() => q.data?.ordenes ?? [], [q.data]);
  const visibles = useMemo(() => filtrarOrdenes(ordenes, paso, busqueda), [ordenes, paso, busqueda]);
  const elegido = Number(params.get("id")) || null;
  const orden = ordenes.find(o => o.orden_produccion.id === elegido);

  const { lista, detalle } = useListaDetalle(elegido, !q.isLoading);

  if (q.isLoading) return <LoadingState message="Cargando órdenes de trabajo…" />;

  return (
    <main className={`pid prg lib pagina-larga mx-auto w-full max-w-[1600px]${elegido ? " lib-elegida" : ""}`}>
      <header className="pid-top">
        <div>
          <div className="pid-eyebrow">INCORE / Trazabilidad y control</div>
          <h1 className="pid-title">Aceptar y homologar</h1>
          <p className="pid-subtitle">Comercial acepta cada orden de trabajo y Almacenes homologa su producto antes de producir</p>
        </div>
        <div className="pid-top-actions">
          <span className="pid-chip">{rolLiberacion(q.data)}</span>
          <Link className="pid-btn" to="/produccion/ejecucion">Ejecución</Link>
          <button type="button" className="pid-btn" disabled={q.isFetching} onClick={() => void q.refetch()}>
            <RefreshCw className={q.isFetching ? "pid-spin" : undefined} /> Actualizar
          </button>
        </div>
      </header>

      {q.error && <div className="pid-banner error" role="alert">{mensajeError(q.error)}</div>}

      <div className="eje-filtros" role="group" aria-label="Filtrar por paso pendiente">
        <button type="button" className={`pid-btn mini${paso === null ? " sel" : ""}`} aria-pressed={paso === null} onClick={() => setPaso(null)}>
          Pendientes ({ordenes.filter(o => o.paso !== "lista").length})
        </button>
        {PASOS_ORDEN.map(p => (
          <button key={p.paso} type="button" className={`pid-btn mini${paso === p.paso ? " sel" : ""}`} aria-pressed={paso === p.paso} onClick={() => setPaso(p.paso)}>
            {p.label} ({ordenes.filter(o => o.paso === p.paso).length})
          </button>
        ))}
        <input
          className="pid-input"
          type="search"
          placeholder="Buscar OT, pedido, cliente, producto o lote"
          aria-label="Buscar OT, pedido, cliente, producto o lote"
          value={busqueda}
          onChange={e => setBusqueda(e.target.value)}
        />
      </div>

      <div className="eje-cols">
        <section className="pid-card prg-card lista-fija" aria-label="Órdenes de trabajo">
          <div ref={lista} className="pid-scroll lista-filas">
            <table className="pid-table prg-table eje-lista lib-tabla">
              <thead>
                <tr>
                  <th className="left">OT / pedido</th>
                  <th className="left">Paso</th>
                  <th className="left">Producto</th>
                  <th>Cantidad</th>
                  <th>Entrega</th>
                </tr>
              </thead>
              <tbody>
                {visibles.length === 0 && (
                  <tr><td colSpan={5} className="pid-empty">{ordenes.length ? "No hay órdenes con este filtro." : "No hay órdenes de trabajo en seguimiento."}</td></tr>
                )}
                {visibles.map(o => (
                  <tr key={o.orden_produccion.id} data-elegida={o.orden_produccion.id === elegido} className={`pid-row${o.orden_produccion.id === elegido ? " open" : ""}`}>
                    <td className="left prg-idcell">
                      <button type="button" className="pid-link" aria-pressed={o.orden_produccion.id === elegido} onClick={() => setParams({ id: String(o.orden_produccion.id) })}>
                        {o.orden_produccion.numero}
                      </button>
                      <br />{o.pedido?.numero ?? "—"}
                    </td>
                    <td className="left"><span className={`pid-badge ${TONO_ORDEN[o.paso]}`}>{o.paso_label}</span></td>
                    <td className="prg-prod"><b>{o.producto?.nombre ?? "Producto"}</b>{o.pedido?.cliente}</td>
                    <td>{fmt(o.objetivo, 2)} {o.producto?.unidad}</td>
                    <td>{o.pedido?.fecha_entrega?.slice(0, 10) ?? "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>

        <section ref={detalle} className="pid-card prg-card" aria-label="Detalle de la orden">
          <button type="button" className="pid-btn lib-volver" onClick={() => setParams({})}>‹ Todas las órdenes</button>
          {orden && q.data ? <DetalleOrden key={elegido} orden={orden} permisos={q.data} />
            : <p className="pid-empty">{elegido ? "La orden no está en seguimiento o ya terminó." : "Elige una orden para aceptarla u homologar su producto."}</p>}
        </section>
      </div>
    </main>
  );
}
