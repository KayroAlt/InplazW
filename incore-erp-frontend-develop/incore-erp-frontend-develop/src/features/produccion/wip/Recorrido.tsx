/** Todo lo que pasó con un ID: en cada área, lo que recibió, lo que produjo (lotes) y lo que entregó (traspasos). */
import { LoadingState } from "@/components/ui/States";
import { useEjecucion } from "../ejecucion/ejecucion.hooks";
import { nombreProducto } from "../ejecucion/ejecucion.model";
import { Aviso } from "../materiales/partes";
import { fmt, num } from "../programacion/programacion.model";
import { useKardexId } from "./wip.api";
import { conKg, fechaCompleta, textoBobinas } from "./wip.model";
import type { LineaKardex, Parada, Traspaso } from "./wip.types";

const kg = (n: string | null) => fmt(n, 2);

/** Lo que hay que saber de un traspaso, además de sus kg. */
function notaDe(t: Traspaso, salida: boolean) {
  if (t.estado === "en_transito") return "en camino";
  if (t.estado === "devuelta") return "devuelto";
  if (t.es_apertura) return "saldo de apertura";
  return t.kg_diferencia && !salida ? `${conKg(t.kg_diferencia)} menos` : "";
}

function Bloque({ titulo, total, children }: { titulo: string; total: string | null; children: React.ReactNode }) {
  return <div className="wip-bloque"><div className="reg-linea"><b>{titulo}</b><b>{conKg(total)}</b></div><ul>{children}</ul></div>;
}

function Traspasos({ lista, salida = false, onVer }: { lista: Traspaso[]; salida?: boolean; onVer: (entrega: number) => void }) {
  return lista.map(t => {
    const nota = notaDe(t, salida);
    return (
      <li key={t.entrega}>
        <span>{t.es_nepa ? t.numero : <button type="button" className="reg-enlace" onClick={() => onVer(t.entrega)}>{t.numero}</button>}<small>{[salida ? `a ${t.destino}` : `de ${t.origen}`, textoBobinas(t.bobinas, t.origen)].filter(Boolean).join(" · ")}</small></span>
        <span>{conKg(t.kg)}{nota && <small className="mat-falta">{nota}</small>}</span>
      </li>
    );
  });
}

function Area({ parada: p, onVer }: { parada: Parada; onVer: (entrega: number) => void }) {
  const nada = !p.recibio.length && !p.produjo.length && !p.perdio.length && !p.entrego.length;
  return (
    <section className="pid-card mat-tarjeta dia-maquina" aria-label={p.area}>
      <div className="reg-linea"><h2>{p.area}</h2><span className="pid-badge en_curso">{p.saldo === null ? "Hay registros sin peso" : `Tiene ${conKg(p.saldo)}`}</span></div>
      {p.de_paso && <p className="reg-nota">Fuera de la ruta.</p>}
      {nada && <p className="reg-nota">Todavía no tiene nada de este ID.</p>}
      {p.recibio.length > 0 && <Bloque titulo="Recibió" total={p.kg_recibio}><Traspasos lista={p.recibio} onVer={onVer} /></Bloque>}
      {p.produjo.length > 0 && <Bloque titulo="Produjo" total={p.kg_produjo}>{p.produjo.map((l, i) => <li key={i}><span>Lote {l.lote}</span><span>{conKg(l.kg)}</span></li>)}</Bloque>}
      {p.perdio.length > 0 && <Bloque titulo="Desperdicio" total={p.kg_perdio}>{p.perdio.map((l, i) => <li key={i}><span>{l.tipo}</span><span>{conKg(l.kg)}</span></li>)}</Bloque>}
      {p.entrego.length > 0 && <Bloque titulo="Entregó" total={p.kg_entrego}><Traspasos lista={p.entrego} salida onVer={onVer} /></Bloque>}
      {(p.quedan?.length ?? 0) > 0 && p.entrego.length > 0 && <p className="wip-siguen"><b>Siguen aquí:</b> {textoBobinas(p.quedan, p.area)}</p>}
    </section>
  );
}

function Lineas({ area, lineas }: { area: string; lineas: LineaKardex[] }) {
  return (
    <section className="pid-scroll" aria-label={`Movimientos de ${area}`}>
      <h3>{area}</h3>
      <table className="pid-table prg-table">
        <thead><tr><th className="left">Fecha</th><th className="left">Movimiento</th><th>Entrada kg</th><th>Salida kg</th><th>Saldo kg</th></tr></thead>
        <tbody>
          {!lineas.length && <tr><td colSpan={5} className="pid-empty">Sin movimientos.</td></tr>}
          {lineas.map((l, i) => (
            <tr key={i} className="pid-row">
              <td className="left">{fechaCompleta(l.fecha)}</td>
              <td className="prg-prod"><b>{[l.tipo, l.referencia].filter(Boolean).join(" · ")}</b>{l.sin_peso ? "Registrado en unidades sin peso" : l.nota}</td>
              <td>{kg(l.entrada)}</td><td>{kg(l.salida)}</td><td>{kg(l.saldo)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}

export function Recorrido({ orden, onElegir, onVolver, onVerComprobante }: {
  orden: number | null;
  onElegir: (orden: number) => void;
  onVolver: () => void;
  onVerComprobante: (entrega: number) => void;
}) {
  const lista = useEjecucion();
  const q = useKardexId(orden);
  const ids = (lista.data?.ids ?? []).filter(i => i.operaciones.length > 0);
  const d = q.data;
  const almacenes = d?.almacenes;

  return (
    <>
      <div className="reg-linea">
        <button type="button" className="pid-btn" onClick={onVolver}>Volver</button>
        <label className="wip-elegir"><span>Ver otro ID</span>
          <select className="pid-select" value={orden ?? ""} onChange={e => onElegir(Number(e.target.value))}>
            <option value="" disabled>Elegir ID…</option>
            {ids.map(i => <option key={i.orden_produccion.id} value={i.orden_produccion.id}>{i.orden_produccion.numero} · {i.producto?.nombre ?? "Producto"} · {i.pedido?.cliente}</option>)}
          </select>
        </label>
      </div>
      <Aviso error={lista.error ?? q.error} />
      {orden === null && <p className="pid-card pid-empty">Elige un ID para ver por dónde pasó.</p>}
      {q.isLoading && <LoadingState message="Cargando recorrido…" />}
      {d && (
        <div>
          <h2 className="wip-titulo">{d.orden_produccion.numero}</h2>
          <p>{[nombreProducto(d.producto), d.pedido?.cliente, d.kg_objetivo && `objetivo ${conKg(d.kg_objetivo)}`].filter(Boolean).join(" · ")}</p>
        </div>
      )}
      {d && !d.recorrido.length && <p className="pid-card pid-empty">Este ID todavía no tiene ruta de producción.</p>}
      {d && d.recorrido.length > 0 && (
        <>
          <div className="wip-recorrido">
            {d.recorrido.map(p => <Area key={`${p.area}-${p.de_paso}`} parada={p} onVer={onVerComprobante} />)}
            {almacenes && (
              <section className="pid-card mat-tarjeta dia-maquina" aria-label="Almacenes">
                <div className="reg-linea"><h2>Almacenes</h2><span className="pid-badge en_curso">Tiene {conKg(almacenes.aceptado)}</span></div>
                {!almacenes.lineas.length && <p className="reg-nota">Todavía no recibió producto terminado.</p>}
                {almacenes.lineas.length > 0 && <Bloque titulo="Recibió" total={almacenes.aceptado}>{almacenes.lineas.map((l, i) => <li key={i}><span>{l.referencia}</span><span>{conKg(l.entrada)}</span></li>)}</Bloque>}
                {num(almacenes.por_recibir) > 0 && <p className="mat-corto">{conKg(almacenes.por_recibir)} por recibir.</p>}
                {num(almacenes.por_aclarar) > 0 && <p className="mat-corto">{conKg(almacenes.por_aclarar)} por aclarar.</p>}
              </section>
            )}
          </div>
          <details className="pid-card reg-plegado wip-detalle">
            <summary><span>Cada movimiento con su saldo</span></summary>
            {d.areas.map(a => <Lineas key={a.operacion} area={a.etapa} lineas={a.lineas} />)}
            {d.de_paso.map(a => <Lineas key={a.area} area={`${a.area}, fuera de la ruta`} lineas={a.lineas} />)}
            {almacenes && <Lineas area="Almacenes" lineas={almacenes.lineas} />}
          </details>
        </>
      )}
    </>
  );
}
