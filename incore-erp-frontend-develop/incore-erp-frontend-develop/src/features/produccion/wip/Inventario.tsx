/** Cada área como un pequeño almacén: lo que había, lo que entró, lo que salió y lo que hay ahora. */
import { useState } from "react";

import { LoadingState } from "@/components/ui/States";
import { Aviso, Campo } from "../materiales/partes";
import { addDays, num } from "../programacion/programacion.model";
import type { Abrir } from "./PasarMaterial";
import { useEntregas, useKardexArea } from "./wip.api";
import { conKg, cuando, diaDe, textoMovimiento } from "./wip.model";
import type { FiltroKardexArea, KardexArea } from "./wip.types";

/** Movimientos a la vista; el resto se pide. */
const A_LA_VISTA = 15;

/** «248 kg por trabajar, 150 kg listos para entregar». */
function detalle(f: KardexArea["ids"][number]) {
  return [num(f.por_trabajar) > 0 && `${conKg(f.por_trabajar)} por trabajar`, num(f.listo) > 0 && `${conKg(f.listo)} listos para entregar`].filter(Boolean).join(", ");
}

export function Inventario({ filtro, onFiltrar, onVerComprobante, onVerId }: { filtro: FiltroKardexArea; onFiltrar: (filtro: FiltroKardexArea) => void } & Abrir) {
  const hoy = diaDe(new Date());
  const desde = filtro.desde ?? hoy;
  const hasta = filtro.hasta ?? hoy;
  const semana = addDays(hoy, -6);
  const [otras, setOtras] = useState(hasta !== hoy || (desde !== hoy && desde !== semana));
  const q = useKardexArea({ ...filtro, desde, hasta });
  const [todos, setTodos] = useState(false);
  const enCamino = (useEntregas().data?.en_transito ?? []).reduce((s, e) => s + num(e.kg), 0);
  if (q.isLoading) return <LoadingState message="Cargando lo que hay en cada área…" />;
  const d = q.data;
  if (!d) return <Aviso error={q.error} />;
  if (!d.area) return <p className="pid-card pid-empty">No hay áreas de producción registradas.</p>;

  const ahora = hasta >= hoy;
  const hay = d.ids.filter(f => num(f.saldo) !== 0 || f.sin_peso);
  const movimientos = [...d.lineas].reverse();
  const elegida = filtro.area ?? d.area.id;
  const periodo = (nombre: string, sel: boolean, elegir: () => void) => <button type="button" className={`reg-chip${sel ? " sel" : ""}`} aria-pressed={sel} onClick={elegir}>{nombre}</button>;
  const dias = (nuevoDesde?: string, nuevoHasta?: string) => { setOtras(false); onFiltrar({ area: filtro.area, desde: nuevoDesde, hasta: nuevoHasta }); };

  return (
    <>
      <Aviso error={q.error} />
      <div className="wip-areas" role="group" aria-label="Área">
        {d.areas.map(a => (
          <button key={a.id} type="button" className={`wip-area${a.id === elegida ? " sel" : ""}`} aria-pressed={a.id === elegida} onClick={() => onFiltrar({ ...filtro, area: a.id })}>
            <b>{a.nombre}</b><strong>{conKg(a.kg)}</strong><small>{a.ids ? `${a.ids} ID` : "Vacía"}</small>
          </button>
        ))}
      </div>
      {enCamino > 0 && <p className="mat-corto">Además hay {conKg(enCamino)} en camino: ya salieron de un área y falta que la otra los reciba.</p>}

      <div className="reg-linea wip-periodo">
        <h2>{d.area.nombre}</h2>
        <div className="reg-chips" role="group" aria-label="Días">
          {periodo("Hoy", !otras && desde === hoy, () => dias())}
          {periodo("Últimos 7 días", !otras && desde === semana, () => dias(semana, hoy))}
          {periodo("Otras fechas", otras, () => setOtras(true))}
        </div>
      </div>
      {otras && (
        <div className="eje-filtros wip-fechas">
          <Campo label="Desde"><input className="pid-input" type="date" max={hasta} value={desde} onChange={e => e.target.value && onFiltrar({ ...filtro, desde: e.target.value, hasta })} /></Campo>
          <Campo label="Hasta"><input className="pid-input" type="date" min={desde} value={hasta} onChange={e => e.target.value && onFiltrar({ ...filtro, desde, hasta: e.target.value })} /></Campo>
        </div>
      )}
      <dl className="pid-card wip-cuenta" aria-label={`Totales de ${d.area.nombre}`}>
        {([["Había", d.inicial], ["Entró", d.entradas], ["Salió", d.salidas], [ahora ? "Hay ahora" : "Quedó", d.saldo]] as const).map(([nombre, valor]) => (
          <div key={nombre}><dt>{nombre}</dt><dd>{conKg(valor)}</dd></div>
        ))}
      </dl>
      {d.sin_peso && <p className="mat-corto">Hay registros en unidades sin peso: no suman kg en estos totales.</p>}

      <div className="wip-dos">
        <section aria-label="Lo que hay">
          <h2>{ahora ? "Lo que hay ahora" : "Lo que quedó"}</h2>
          {!hay.length && <p className="pid-card pid-empty">El área está vacía.</p>}
          {hay.map(f => (
            <article key={f.orden_produccion.id} className="pid-card mat-tarjeta dia-maquina">
              <div className="reg-linea"><b className="mat-nombre">{f.orden_produccion.numero}</b><b className="wip-kg">{conKg(f.saldo)}</b></div>
              <div className="mat-detalle">
                {f.producto || "Producto"}{f.cliente && ` · ${f.cliente}`}
                {ahora && detalle(f) && <div><b>{detalle(f)}</b></div>}
                <small className="mat-nota">Había {conKg(f.inicial)} · Entró {conKg(f.entradas)} · Salió {conKg(f.salidas)}</small>
                {f.sin_peso && <small className="mat-falta">Hay registros en unidades sin peso.</small>}
              </div>
              <div className="mat-enlaces"><button type="button" className="reg-enlace" aria-label={`Recorrido de ${f.orden_produccion.numero}`} onClick={() => onVerId(f.orden_produccion.id)}>Ver recorrido</button></div>
            </article>
          ))}
        </section>
        <section aria-label="Entradas y salidas">
          <h2>Entradas y salidas</h2>
          <div className="pid-card wip-movimientos">
            <table>
              <thead><tr><th scope="col">Movimiento</th><th scope="col">Kg</th><th scope="col">Queda</th></tr></thead>
              <tbody>
                {!d.lineas.length && <tr><td colSpan={3} className="pid-empty">Sin movimientos en estas fechas.</td></tr>}
                {(todos ? movimientos : movimientos.slice(0, A_LA_VISTA)).map((l, i) => (
                  <tr key={i}>
                    <td>
                      <b>{textoMovimiento(l)}</b>
                      <small>{cuando(l.fecha)} · {l.orden_produccion.numero}{l.nota && ` · ${l.nota}`}{l.sin_peso && " · En unidades, sin peso"}</small>
                      {l.entrega && !l.referencia.startsWith("NEPA")
                        ? <button type="button" className="reg-enlace" onClick={() => onVerComprobante(l.entrega!)}>{l.referencia}</button>
                        : l.referencia && <small>{l.entrega ? l.referencia : `Lote ${l.referencia}`}</small>}
                    </td>
                    <td>{l.sin_peso ? "—" : l.entrada !== null ? <b className="wip-entra">+{conKg(l.entrada).replace(" kg", "")}</b> : <b>−{conKg(l.salida).replace(" kg", "")}</b>}</td>
                    <td>{conKg(l.saldo).replace(" kg", "")}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            {!todos && movimientos.length > A_LA_VISTA && <button type="button" className="reg-enlace wip-mas" onClick={() => setTodos(true)}>Ver los {movimientos.length} movimientos</button>}
          </div>
        </section>
      </div>
      <p className="reg-nota">En la primera área de la ruta entra lo que produce; su mezcla se controla en Materiales y mezclas. En las demás entra lo que reciben.</p>
    </>
  );
}
