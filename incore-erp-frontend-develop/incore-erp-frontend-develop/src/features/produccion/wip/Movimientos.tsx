/** Historial de entregas entre áreas y a Almacenes (NEPA). */
import { useState } from "react";

import { LoadingState } from "@/components/ui/States";
import { fechaHora } from "../ejecucion/ejecucion.model";
import { Aviso, Campo } from "../materiales/partes";
import { fmt } from "../programacion/programacion.model";
import { useMovimientos } from "./wip.api";
import type { EstadoEntrega, FiltroMovimientos } from "./wip.types";

const TONO: Record<EstadoEntrega, string> = { en_transito: "en_curso", recibida: "finalizado", devuelta: "neutral" };

export function Movimientos({ onVerId }: { onVerId: (orden: number) => void }) {
  const [filtro, setFiltro] = useState<FiltroMovimientos>({});
  const q = useMovimientos(filtro);
  if (q.isLoading) return <LoadingState message="Cargando movimientos…" />;
  const d = q.data;
  const pagina = filtro.pagina ?? 1;
  const paginas = Math.max(Math.ceil((d?.total ?? 0) / (d?.por_pagina ?? 1)), 1);
  const filtrar = (cambio: FiltroMovimientos) =>
    setFiltro(Object.fromEntries(Object.entries({ ...filtro, pagina: undefined, ...cambio }).filter(([, v]) => v)));

  return (
    <section className="pid-card prg-card" aria-label="Movimientos">
      <Aviso error={q.error} />
      <div className="eje-filtros">
        <Campo label="Tipo">
          <select className="pid-select" value={filtro.tipo ?? ""} onChange={e => filtrar({ tipo: e.target.value as FiltroMovimientos["tipo"] })}>
            <option value="">Todos</option>
            <option value="areas">Entre áreas</option>
            <option value="nepa">A Almacenes (NEPA)</option>
          </select>
        </Campo>
        <Campo label="Estado">
          <select className="pid-select" value={filtro.estado ?? ""} onChange={e => filtrar({ estado: e.target.value as EstadoEntrega })}>
            <option value="">Todos</option>
            <option value="en_transito">En tránsito</option>
            <option value="recibida">Recibidas</option>
            <option value="devuelta">Devueltas</option>
          </select>
        </Campo>
        <Campo label="Desde"><input className="pid-input" type="date" value={filtro.desde ?? ""} onChange={e => filtrar({ desde: e.target.value })} /></Campo>
        <Campo label="Hasta"><input className="pid-input" type="date" value={filtro.hasta ?? ""} onChange={e => filtrar({ hasta: e.target.value })} /></Campo>
        <Campo label="Buscar"><input className="pid-input" type="search" placeholder="ID, cliente o entrega" value={filtro.busqueda ?? ""} onChange={e => filtrar({ busqueda: e.target.value })} /></Campo>
      </div>
      <div className="pid-scroll">
        <table className="pid-table prg-table">
          <thead><tr><th className="left">Fecha</th><th className="left">Entrega</th><th className="left">ID</th><th className="left">De → a</th><th>Entregado kg</th><th>Recibido kg</th><th className="left">Personas</th><th className="left">Estado</th></tr></thead>
          <tbody>
            {!d?.movimientos.length && <tr><td colSpan={8} className="pid-empty">No hay movimientos.</td></tr>}
            {d?.movimientos.map(e => {
              const notas = [e.observaciones, e.motivo, e.diferencia_nota].filter(Boolean).join(" · ");
              return (
                <tr key={e.id} className="pid-row">
                  <td className="left">{fechaHora(e.entregada_en)}</td>
                  <td className="prg-prod"><b>{e.numero}</b>{e.es_apertura ? "Saldo de apertura" : notas}</td>
                  <td className="prg-prod"><b><button type="button" className="pid-link" aria-label={`Kardex de ${e.orden_produccion.numero}`} onClick={() => onVerId(e.orden_produccion.id)}>{e.orden_produccion.numero}</button></b>{e.cliente}</td>
                  <td className="left">{e.origen} → {e.destino}</td>
                  <td>{fmt(e.kg, 2)}</td>
                  <td>{fmt(e.kg_recibidos, 2)}{e.kg_diferencia && <small className="mat-falta"> (−{fmt(e.kg_diferencia, 2)})</small>}{e.diferencia_label && <small><br />{e.diferencia_label}</small>}</td>
                  <td className="left">
                    {e.es_apertura ? "—" : (
                      <>
                        Entregó: {e.entregada_por}
                        {e.calidad_por && <><br />Calidad: {e.calidad_por}</>}
                        {e.cerrada_por && <><br />{e.estado === "devuelta" ? (e.es_nepa ? "Rechazó" : "Devolvió") : "Recibió"}: {e.cerrada_por}</>}
                        {e.diferencia_por && <><br />Aclaró: {e.diferencia_por}</>}
                      </>
                    )}
                  </td>
                  <td className="left"><span className={`pid-badge ${TONO[e.estado]}`}>{e.estado_label}</span></td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      {paginas > 1 && (
        <div className="prg-row mat-bloque">
          <button type="button" className="pid-btn mini" disabled={pagina <= 1} onClick={() => filtrar({ pagina: pagina - 1 })}>Anterior</button>
          <span>{pagina} de {paginas}</span>
          <button type="button" className="pid-btn mini" disabled={pagina >= paginas} onClick={() => filtrar({ pagina: pagina + 1 })}>Siguiente</button>
        </div>
      )}
    </section>
  );
}
