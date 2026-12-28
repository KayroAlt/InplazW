/** ID con kg sin programar, por fecha de entrega. En edición se marcan o se arrastran a una máquina. */
import { useMemo, useState } from "react";

import { fmt, kgTexto, normalizar, num, type IdPorProgramar, type LineaBorrador } from "../programacion.model";
import { cargaBorrador, detalleDe, entregaDe, kgPorProgramar, maquinaMasLibre } from "../plan-semanal.model";
import type { MaquinaArea } from "../programacion.types";
import { Entrega } from "./Entrega";
import { ARRASTRE_IDS } from "./ProgramaTrabajo";

export function IdsPendientes({ ids, cargando, borrador, seleccion, onSeleccion, maquinas, saldos, onSaldos, onAsignar, hoy, lunes }: {
  ids: IdPorProgramar[];
  cargando: boolean;
  /** Sin borrador, la lista es de consulta. */
  borrador?: LineaBorrador[];
  seleccion: Set<number>;
  onSeleccion: (seleccion: Set<number>) => void;
  maquinas: MaquinaArea[];
  /** De ellos, los que un cronograma cerrado dejó sin terminar y aún no están en el programa. */
  saldos: IdPorProgramar[];
  onSaldos: () => void;
  onAsignar: (ids: number[], equipoId: number) => void;
  hoy: string;
  lunes: string;
}) {
  const [busqueda, setBusqueda] = useState("");
  const [elegida, setElegida] = useState<number | null>(null);
  const edita = Boolean(borrador) && maquinas.length > 0;
  const filas = useMemo(() => {
    const q = normalizar(busqueda.trim());
    return [...ids]
      .sort((a, b) => (entregaDe(a) ?? "9999").localeCompare(entregaDe(b) ?? "9999"))
      .filter(p => normalizar([
        p.orden_produccion.numero, p.pedido?.numero, p.pedido?.cliente, p.producto?.nombre, p.producto?.medida, p.producto?.material,
      ].filter(Boolean).join(" ")).includes(q));
  }, [ids, busqueda]);

  const marcados = ids.filter(p => seleccion.has(p.orden_produccion.id));
  const destino = maquinas.find(m => m.id === elegida)?.id ?? maquinaMasLibre(maquinas, borrador ?? [], marcados)?.id ?? null;
  const marcar = (id: number) => {
    const n = new Set(seleccion);
    if (!n.delete(id)) n.add(id);
    onSeleccion(n);
  };
  const cargaCorta = (m: MaquinaArea) => {
    const c = cargaBorrador(m, borrador ?? []);
    return c.dias === null ? `${kgTexto(c.kg)} kg` : `${fmt(c.dias)} días`;
  };
  const semanas = [...new Set(saldos.map(p => p.arrastre!.semana_iso))];

  return (
    <section className="pid-card pse-pend" aria-label="ID pendientes">
      <div className="pse-card-head">
        <h2>ID pendientes ({ids.length})</h2>
        <small>{kgTexto(kgPorProgramar(ids))} kg sin programar</small>
        <input
          className="pid-input" type="search" placeholder="Buscar ID, pedido, cliente o producto" aria-label="Buscar ID pendiente"
          value={busqueda} onChange={e => setBusqueda(e.target.value)}
        />
      </div>
      {edita && saldos.length > 0 && (
        <div className="pse-saldos" role="note">
          <span>
            {saldos.length === 1 ? "1 saldo" : `${saldos.length} saldos`} de {semanas.length === 1 ? `la semana ${semanas[0]}` : "semanas anteriores"} ·{" "}
            {kgTexto(saldos.reduce((s, p) => s + num(p.arrastre!.kg_saldo), 0))} kg
          </span>
          <button type="button" className="pid-link" onClick={onSaldos}>Añadir a su máquina</button>
        </div>
      )}
      <div className="pse-pend-lista">
        <table className={`pse-tabla${edita ? " marca" : ""}`}>
          <thead>
            <tr>
              {edita && <th aria-label="Marcar" />}
              <th>ID / pedido</th>
              <th>Producto · cliente</th>
              <th>Entrega</th>
              <th className="n">Saldo kg</th>
            </tr>
          </thead>
          <tbody>
            {filas.length === 0 && (
              <tr><td colSpan={edita ? 5 : 4} className="pse-vacio">{cargando ? "Cargando…" : ids.length ? "Sin coincidencias." : "Sin ID pendientes."}</td></tr>
            )}
            {filas.map(p => {
              const { id, numero } = p.orden_produccion;
              const previa = p.arrastre && (maquinas.find(m => m.id === p.arrastre!.equipo)?.codigo ?? "sin máquina");
              return (
                <tr
                  key={id}
                  className={`${edita ? "prg-draggable" : ""}${seleccion.has(id) ? " sel" : ""}`}
                  draggable={edita ? true : undefined}
                  onDragStart={edita ? e => {
                    // Si el ID está marcado se arrastran todos los marcados; si no, solo ese.
                    const van = seleccion.has(id) ? marcados.map(x => x.orden_produccion.id) : [id];
                    e.dataTransfer.setData("text/plain", `${ARRASTRE_IDS}${van.join(",")}`);
                    e.dataTransfer.effectAllowed = "copy";
                  } : undefined}
                >
                  {edita && (
                    <td className="marca"><input type="checkbox" aria-label={`Marcar ${numero}`} checked={seleccion.has(id)} onChange={() => marcar(id)} /></td>
                  )}
                  <td className="id"><b>{numero}</b><small>{p.pedido?.numero ?? "—"}</small></td>
                  <td className="prod">
                    {p.producto?.nombre ?? "Producto"}
                    <small>{detalleDe(p)}</small>
                    {p.arrastre && (
                      <small
                        className="saldo"
                        title={`Se programaron ${kgTexto(p.arrastre.kg_plan)} kg en el N° ${p.arrastre.cronograma.numero} y se hicieron ${kgTexto(p.arrastre.kg_procesados)} kg${num(p.arrastre.kg_no_conformes) > 0 ? `, ${kgTexto(p.arrastre.kg_no_conformes)} kg rechazados por Calidad` : ""}`}
                      >
                        Saldo sem. {p.arrastre.semana_iso} · {previa}{num(p.arrastre.kg_saldo) !== p.kg && ` · ${kgTexto(p.arrastre.kg_saldo)} kg`}
                      </small>
                    )}
                    {p.ruta_origen === "comercial" && <small title={`Sin ruta de producción creada. Ruta prevista: ${p.ruta.join(" → ")}`}>Ruta prevista</small>}
                  </td>
                  <td className="entrega"><Entrega fecha={entregaDe(p)} hoy={hoy} lunes={lunes} /></td>
                  <td className="n kg">{p.kg === null ? <span title="Falta el peso del producto">—</span> : kgTexto(p.kg)}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      {edita && (
        <div className="pse-asignar">
          <b aria-live="polite">{marcados.length ? `${marcados.length} ID · ${kgTexto(kgPorProgramar(marcados))} kg` : "Marca uno o varios ID"}</b>
          <label>
            En
            <select className="pid-select" aria-label="Máquina para los ID marcados" value={destino ?? ""} onChange={e => setElegida(Number(e.target.value))}>
              {maquinas.map(m => <option key={m.id} value={m.id}>{m.codigo} · {cargaCorta(m)}</option>)}
            </select>
          </label>
          <button
            type="button" className="pid-btn blue prg-btn-lg" disabled={!marcados.length || destino === null}
            onClick={() => { onAsignar(marcados.map(p => p.orden_produccion.id), destino!); setElegida(null); }}
          >
            Asignar
          </button>
        </div>
      )}
    </section>
  );
}
