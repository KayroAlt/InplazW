/** Ejecución de preparadas: marcar materiales, pesar el total y finalizar cada carga. */
import { useState } from "react";

import { LoadingState } from "@/components/ui/States";
import { fmt } from "../programacion/programacion.model";
import { materialesApi, useAccion, useMaterias, useOrdenes } from "./materiales.api";
import { CAPACIDAD_KG, ESTADO_ORDEN, fechaCorta, leerNumero, listaParaPesar } from "./materiales.model";
import type { OrdenPreparada, Preparada } from "./materiales.types";
import { Aviso, Campo } from "./partes";

const kg = (n: number | string | null) => fmt(n, 3);

function Carga({ orden, carga, gestiona, saldos }: { orden: OrdenPreparada; carga: Preparada; gestiona: boolean; saldos: Map<number, string | null> }) {
  const accion = useAccion();
  const [peso, setPeso] = useState("");
  const [observaciones, setObservaciones] = useState("");
  const pendiente = carga.estado === "pendiente";
  const valor = leerNumero(peso);
  const excede = valor !== null && valor > CAPACIDAD_KG;
  const lista = listaParaPesar(orden, carga);
  // Las materias que nunca se contaron no avisan: todavía no hay con qué comparar.
  const cortos = pendiente ? orden.materiales.filter((m, i) => {
    const saldo = saldos.get(m.materia_prima);
    return saldo != null && Number(saldo) < Number(carga.kg_materiales[i]);
  }) : [];
  const diferencia = pendiente ? (valor === null ? null : valor - Number(carga.kg_previstos)) : carga.diferencia;

  return (
    <article className={`eje-etapa${pendiente ? " actual" : ""}`} aria-label={`Preparada ${carga.codigo}`}>
      <header>
        <h3>{carga.codigo}</h3>
        <span className={`pid-badge ${pendiente ? "pendiente" : carga.estado === "finalizada" ? "finalizado" : "neutral"}`}>
          {pendiente ? `${carga.alistados.length}/${orden.materiales.length} alistados` : carga.estado === "finalizada" ? "Finalizada" : "Anulada"}
        </span>
      </header>
      <Aviso error={accion.error} />
      <ul className="mat-alistar">
        {orden.materiales.map((m, i) => (
          <li key={m.id}>
            <label>
              <input
                type="checkbox"
                checked={carga.alistados.includes(m.id)}
                disabled={!pendiente || !gestiona || accion.isPending}
                onChange={e => { const listo = e.target.checked; accion.mutate(() => materialesApi.alistar(carga.id, m.id, listo)); }}
              />
              <span>{m.nombre}<small>{[m.codigo, m.color].filter(Boolean).join(" · ")}</small></span>
              <b>{kg(carga.kg_materiales[i])} kg</b>
            </label>
          </li>
        ))}
      </ul>
      {cortos.length > 0 && (
        <div className="pid-banner" role="note">
          Stock insuficiente: {cortos.map(m => `${m.nombre} (hay ${kg(saldos.get(m.materia_prima) ?? null)} kg)`).join(", ")}. Puedes finalizar igual; el stock quedará en negativo hasta registrar el ingreso.
        </div>
      )}
      <div className="eje-datos">
        <div><small>Previsto</small>{kg(carga.kg_previstos)} kg</div>
        <div><small>Peso real</small>{carga.kg_reales ? `${kg(carga.kg_reales)} kg` : "—"}</div>
        <div><small>Diferencia</small>{diferencia === null ? "—" : `${Number(diferencia) > 0 ? "+" : ""}${kg(diferencia)} kg`}</div>
      </div>
      {pendiente && gestiona && (
        <form className="mat-pesar" onSubmit={e => { e.preventDefault(); accion.mutate(() => materialesApi.finalizar(carga.id, String(valor), observaciones.trim())); }}>
          <Campo label="Peso real (kg)"><input className="pid-input" inputMode="decimal" value={peso} onChange={e => setPeso(e.target.value)} /></Campo>
          <Campo label="Observaciones"><input className="pid-input" maxLength={255} value={observaciones} onChange={e => setObservaciones(e.target.value)} /></Campo>
          <button type="submit" className="pid-btn blue" disabled={!lista || !valor || excede || accion.isPending}>Finalizar</button>
          {excede ? <p className="eje-error">El máximo por preparada es {CAPACIDAD_KG} kg.</p> : !lista && <p className="prg-note">Marca todos los materiales para poder finalizar.</p>}
        </form>
      )}
      {carga.estado === "finalizada" && <p className="prg-note">{[carga.finalizada_por, carga.observaciones].filter(Boolean).join(" · ")}</p>}
    </article>
  );
}

export function Ejecucion({ elegida, onElegir }: { elegida: number | null; onElegir: (id: number) => void }) {
  const q = useOrdenes();
  const materias = useMaterias();
  const [todas, setTodas] = useState(false);
  if (q.isLoading) return <LoadingState message="Cargando preparadas…" />;
  const ordenes = q.data?.ordenes ?? [];
  const abiertas = ordenes.filter(o => o.estado === "programada" || o.estado === "parcial");
  const visibles = (todas ? ordenes : abiertas).slice().sort((a, b) => a.fecha_programada.localeCompare(b.fecha_programada) || a.id - b.id);
  const saldos = new Map((materias.data?.materias_primas ?? []).map(m => [m.id, m.saldo_kg]));
  const orden = ordenes.find(o => o.id === elegida);

  return (
    <>
      <Aviso error={q.error} />
      <div className="eje-filtros" role="group" aria-label="Filtrar órdenes">
        <button type="button" className={`pid-btn mini${todas ? "" : " sel"}`} aria-pressed={!todas} onClick={() => setTodas(false)}>Pendientes ({abiertas.length})</button>
        <button type="button" className={`pid-btn mini${todas ? " sel" : ""}`} aria-pressed={todas} onClick={() => setTodas(true)}>Todas ({ordenes.length})</button>
      </div>
      <div className="eje-cols mat-cols">
        <section className="pid-card prg-card pid-scroll" aria-label="Órdenes por ejecutar">
          <table className="pid-table prg-table eje-lista">
            <thead><tr><th className="left">Orden</th><th className="left">Mezcla</th><th>Cargas</th><th>Kg previstos</th><th className="left">Estado</th></tr></thead>
            <tbody>
              {visibles.length === 0 && <tr><td colSpan={5} className="pid-empty">No hay preparadas pendientes.</td></tr>}
              {visibles.map(o => (
                <tr key={o.id} className={`pid-row${o.id === elegida ? " open" : ""}`}>
                  <td className="left prg-idcell"><button type="button" className="pid-link" aria-pressed={o.id === elegida} onClick={() => onElegir(o.id)}>{o.numero}</button><br />{fechaCorta(o.fecha_programada)}</td>
                  <td className="prg-prod"><b>{o.mezcla.nombre_completo}</b></td>
                  <td>{o.preparadas.filter(p => p.estado === "finalizada").length}/{o.preparadas.length}</td>
                  <td>{kg(o.kg_previstos)}</td>
                  <td className="left"><span className={`pid-badge ${ESTADO_ORDEN[o.estado].tono}`}>{ESTADO_ORDEN[o.estado].label}</span></td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
        <section className="pid-card prg-card" aria-label="Cargas de la orden">
          {orden ? (
            <>
              <div className="prg-card-head"><h2>{orden.numero} · {orden.mezcla.nombre_completo}</h2></div>
              {orden.preparadas.map(p => <Carga key={p.id} orden={orden} carga={p} saldos={saldos} gestiona={Boolean(q.data?.puede_gestionar)} />)}
            </>
          ) : <p className="pid-empty">Elige una orden para alistar y pesar sus cargas.</p>}
        </section>
      </div>
    </>
  );
}
