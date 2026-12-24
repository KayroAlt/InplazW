/** Entradas, salidas y saldo de un ID en cada área y en Almacenes. */
import { LoadingState } from "@/components/ui/States";
import { useEjecucion } from "../ejecucion/ejecucion.hooks";
import { fechaHora } from "../ejecucion/ejecucion.model";
import { Aviso, Campo } from "../materiales/partes";
import { fmt, num } from "../programacion/programacion.model";
import { useKardexId } from "./wip.api";
import type { AreaKardex } from "./wip.types";

const kg = (n: string | null) => fmt(n, 2);

function Lineas({ area, lineas }: { area: string; lineas: AreaKardex["lineas"] }) {
  return (
    <section className="pid-card prg-card pid-scroll mat-bloque" aria-label={`Kardex de ${area}`}>
      <div className="prg-card-head"><h2>{area}</h2></div>
      <table className="pid-table prg-table">
        <thead><tr><th className="left">Fecha</th><th className="left">Movimiento</th><th>Entrada kg</th><th>Salida kg</th><th>Saldo kg</th></tr></thead>
        <tbody>
          {!lineas.length && <tr><td colSpan={5} className="pid-empty">Sin movimientos.</td></tr>}
          {lineas.map((l, i) => (
            <tr key={i} className="pid-row">
              <td className="left">{fechaHora(l.fecha)}</td>
              <td className="prg-prod"><b>{[l.tipo, l.referencia].filter(Boolean).join(" · ")}</b>{l.sin_peso ? "Registrado en unidades sin peso" : l.nota}</td>
              <td>{kg(l.entrada)}</td><td>{kg(l.salida)}</td><td>{kg(l.saldo)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}

export function Kardex({ orden, onElegir }: { orden: number | null; onElegir: (orden: number) => void }) {
  const lista = useEjecucion();
  const q = useKardexId(orden);
  const ids = (lista.data?.ids ?? []).filter(i => i.operaciones.length > 0);
  const d = q.data;

  return (
    <>
      <Aviso error={lista.error ?? q.error} />
      <div className="eje-filtros">
        <Campo label="ID">
          <select className="pid-select mat-select" value={orden ?? ""} onChange={e => onElegir(Number(e.target.value))}>
            <option value="" disabled>Elegir ID…</option>
            {ids.map(i => <option key={i.orden_produccion.id} value={i.orden_produccion.id}>{i.orden_produccion.numero} · {i.producto?.nombre ?? "Producto"} · {i.pedido?.cliente}</option>)}
          </select>
        </Campo>
      </div>
      {orden === null && <p className="pid-empty">Elige un ID para ver sus kg en cada área.</p>}
      {q.isLoading && <LoadingState message="Cargando kardex…" />}
      {d && d.areas.length === 0 && <p className="pid-empty">Este ID todavía no tiene ruta de producción.</p>}
      {d && d.areas.length > 0 && (
        <>
          <section className="pid-card prg-card pid-scroll" aria-label="Resumen por área">
            <div className="prg-card-head"><h2>{d.orden_produccion.numero} · kg por área</h2></div>
            <table className="pid-table prg-table">
              <thead><tr><th className="left">Área</th><th>Recibido</th><th>Producido</th><th>No conforme</th><th>Merma</th><th>Entregado</th><th>En tránsito</th><th>Sin procesar</th><th>Saldo en el área</th></tr></thead>
              <tbody>
                {d.areas.map(a => (
                  <tr key={a.operacion} className="pid-row">
                    <td className="left"><b>{a.etapa}</b></td>
                    <td>{a.es_primera ? "Mezcla" : kg(a.recibido)}</td>
                    <td>{kg(a.producido)}</td><td>{kg(a.no_conforme)}</td><td>{kg(a.merma)}</td>
                    <td>{kg(a.entregado)}</td><td>{kg(a.en_transito)}</td>
                    <td>{a.por_procesar !== null && num(a.por_procesar) < 0 ? <span className="mat-falta">{kg(a.por_procesar)}</span> : kg(a.por_procesar)}</td>
                    <td><b>{kg(a.saldo)}</b></td>
                  </tr>
                ))}
                {d.de_paso.map(a => (
                  <tr key={a.area} className="pid-row">
                    <td className="left"><b>{a.area}</b></td>
                    <td colSpan={7} className="left">Fuera de la ruta</td>
                    <td><b>{kg(a.saldo)}</b></td>
                  </tr>
                ))}
                {d.almacenes && (
                  <tr className="pid-row">
                    <td className="left"><b>Almacenes</b></td>
                    <td>{kg(d.almacenes.aceptado)}</td>
                    <td colSpan={6} className="left">
                      Producto terminado
                      {num(d.almacenes.por_recibir) > 0 && ` · ${kg(d.almacenes.por_recibir)} kg por recibir`}
                      {num(d.almacenes.por_aclarar) > 0 && ` · ${kg(d.almacenes.por_aclarar)} kg por aclarar`}
                    </td>
                    <td><b>{kg(d.almacenes.aceptado)}</b></td>
                  </tr>
                )}
              </tbody>
            </table>
          </section>
          {d.areas.map(a => <Lineas key={a.operacion} area={a.etapa} lineas={a.lineas} />)}
          {d.de_paso.map(a => <Lineas key={a.area} area={`${a.area}, fuera de la ruta`} lineas={a.lineas} />)}
          {d.almacenes && <Lineas area="Almacenes" lineas={d.almacenes.lineas} />}
          <p className="prg-note">En {d.areas[0].etapa} entra lo que produce; su mezcla se controla en Materiales y mezclas. En las demás áreas entra lo que reciben, y el saldo incluye lo que falta procesar y lo ya producido que sigue ahí.</p>
        </>
      )}
    </>
  );
}
