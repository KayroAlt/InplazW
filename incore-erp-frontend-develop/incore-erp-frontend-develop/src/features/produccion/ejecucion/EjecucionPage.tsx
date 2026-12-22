/**
 * Ejecución — crear la ruta de cada ID, aprobarla y registrar la producción por etapas.
 * Lo registrado aquí mueve los avances de Pedidos e IDs, Programación y Cola de producción.
 */
import { useMemo, useState } from "react";
import { RefreshCw } from "lucide-react";
import { Link, useSearchParams } from "react-router-dom";

import { LoadingState } from "@/components/ui/States";
import { fmt, fmtPct, mensajeError } from "../programacion/programacion.model";
import { DetalleId } from "./components/DetalleId";
import { useEjecucion } from "./ejecucion.hooks";
import { PASOS, TONO_PASO, etapaDe, filtrarIds } from "./ejecucion.model";
import type { PasoId } from "./ejecucion.types";
import "../pedidos-ids/pedidos-ids.css";
import "../programacion/programacion.css";
import "./ejecucion.css";

export default function EjecucionPage() {
  const [params, setParams] = useSearchParams();
  const [paso, setPaso] = useState<PasoId | null>(null);
  const [busqueda, setBusqueda] = useState("");
  const q = useEjecucion();
  const ids = useMemo(() => q.data?.ids ?? [], [q.data]);
  const visibles = useMemo(() => filtrarIds(ids, paso, busqueda), [ids, paso, busqueda]);
  const elegido = Number(params.get("id")) || null;

  if (q.isLoading) return <LoadingState message="Cargando ejecución…" />;

  const rol = q.data?.puede_gestionar ? "Jefatura de Producción" : q.data?.puede_ejecutar ? "Operación" : "Consulta";

  return (
    <main className="pid prg mx-auto w-full max-w-[1600px]">
      <header className="pid-top">
        <div>
          <div className="pid-eyebrow">INCORE / Trazabilidad y control</div>
          <h1 className="pid-title">Ejecución</h1>
          <p className="pid-subtitle">Ruta de cada ID y registro de producción por etapa</p>
        </div>
        <div className="pid-top-actions">
          <span className="pid-chip">{rol}</span>
          <Link className="pid-btn" to="/produccion/cola">Cola de producción</Link>
          <button type="button" className="pid-btn" disabled={q.isFetching} onClick={() => void q.refetch()}>
            <RefreshCw className={q.isFetching ? "pid-spin" : undefined} /> Actualizar
          </button>
        </div>
      </header>

      {q.error && <div className="pid-banner error" role="alert">{mensajeError(q.error)}</div>}

      <div className="eje-filtros" role="group" aria-label="Filtrar por paso pendiente">
        <button type="button" className={`pid-btn mini${paso === null ? " sel" : ""}`} aria-pressed={paso === null} onClick={() => setPaso(null)}>
          Pendientes ({ids.filter(i => i.paso !== "completada").length})
        </button>
        {PASOS.map(p => (
          <button key={p.paso} type="button" className={`pid-btn mini${paso === p.paso ? " sel" : ""}`} aria-pressed={paso === p.paso} onClick={() => setPaso(p.paso)}>
            {p.label} ({ids.filter(i => i.paso === p.paso).length})
          </button>
        ))}
        <input
          className="pid-input"
          type="search"
          placeholder="Buscar ID, pedido, cliente, producto o máquina"
          aria-label="Buscar ID, pedido, cliente, producto o máquina"
          value={busqueda}
          onChange={e => setBusqueda(e.target.value)}
        />
      </div>

      <div className="eje-cols">
        <section className="pid-card prg-card" aria-label="IDs">
          <div className="pid-scroll">
            <table className="pid-table prg-table eje-lista">
              <thead>
                <tr>
                  <th className="left">ID / pedido</th>
                  <th className="left">Paso</th>
                  <th className="left">Producto</th>
                  <th className="left">Etapa y máquina</th>
                  <th>Objetivo kg</th>
                  <th>Avance</th>
                </tr>
              </thead>
              <tbody>
                {visibles.length === 0 && (
                  <tr><td colSpan={6} className="pid-empty">{ids.length ? "No hay IDs con este filtro." : "No hay IDs en seguimiento. Genéralos en Pedidos e IDs."}</td></tr>
                )}
                {visibles.map(id => {
                  const orden = id.orden_produccion;
                  const etapa = etapaDe(id);
                  return (
                    <tr key={orden.id} className={`pid-row${orden.id === elegido ? " open" : ""}`}>
                      <td className="left prg-idcell">
                        <button type="button" className="pid-link" aria-pressed={orden.id === elegido} onClick={() => setParams({ id: String(orden.id) }, { replace: true })}>
                          {orden.numero}
                        </button>
                        <br />{id.pedido?.numero ?? "—"}
                      </td>
                      <td className="left"><span className={`pid-badge ${TONO_PASO[id.paso]}`}>{id.paso_label}</span></td>
                      <td className="prg-prod"><b>{id.producto?.nombre ?? "Producto"}</b>{id.pedido?.cliente}</td>
                      <td className="prg-prod">
                        <b>{etapa?.etapa ?? ((id.ruta ?? []).join(" → ") || "Sin ruta")}</b>
                        {etapa ? etapa.equipo.codigo : id.ruta_origen === "comercial" ? "Ruta prevista" : ""}
                      </td>
                      <td>{fmt(id.kg_objetivo)}</td>
                      <td>{fmtPct(id.avance_id)}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </section>

        <section className="pid-card prg-card" aria-label="Detalle del ID">
          {elegido ? <DetalleId key={elegido} id={elegido} /> : <p className="pid-empty">Elige un ID para ver su ruta y registrar producción.</p>}
        </section>
      </div>
    </main>
  );
}
