/** Un área vista como un almacén: lo que tenía, lo que ingresó, lo que salió y su saldo. */
import { useState } from "react";

import { LoadingState } from "@/components/ui/States";
import { fechaHora } from "../ejecucion/ejecucion.model";
import { Aviso, Campo } from "../materiales/partes";
import { fmt } from "../programacion/programacion.model";
import "./wip.css";
import { useKardexArea } from "./wip.api";
import type { FiltroKardexArea } from "./wip.types";

const kg = (n: string | null) => fmt(n, 2);

export function KardexArea({ onVerId }: { onVerId: (orden: number) => void }) {
  const [filtro, setFiltro] = useState<FiltroKardexArea>({});
  const q = useKardexArea(filtro);
  const d = q.data;
  const filtrar = (cambio: FiltroKardexArea) => setFiltro({ ...filtro, ...cambio });
  const verId = (orden: { id: number; numero: string }) => (
    <button type="button" className="pid-link" aria-label={`Kardex de ${orden.numero}`} onClick={() => onVerId(orden.id)}>{orden.numero}</button>
  );

  if (q.isLoading) return <LoadingState message="Cargando kardex…" />;
  return (
    <>
      <Aviso error={q.error} />
      <div className="eje-filtros">
        <Campo label="Área">
          <select className="pid-select" value={filtro.area ?? d?.area?.id ?? ""} onChange={e => filtrar({ area: Number(e.target.value) })}>
            {d?.areas.map(a => <option key={a.id} value={a.id}>{a.nombre}</option>)}
          </select>
        </Campo>
        <Campo label="Desde"><input className="pid-input" type="date" max={filtro.hasta ?? d?.hasta} value={filtro.desde ?? d?.desde ?? ""} onChange={e => e.target.value && filtrar({ desde: e.target.value })} /></Campo>
        <Campo label="Hasta"><input className="pid-input" type="date" min={filtro.desde ?? d?.desde} value={filtro.hasta ?? d?.hasta ?? ""} onChange={e => e.target.value && filtrar({ hasta: e.target.value })} /></Campo>
      </div>
      {d && !d.area && <p className="pid-empty">No hay áreas de producción registradas.</p>}
      {d?.area && (
        <>
          <dl className="wip-totales" aria-label={`Totales de ${d.area.nombre}`}>
            {([["Saldo inicial", d.inicial], ["Ingresó", d.entradas], ["Salió", d.salidas], ["Saldo", d.saldo]] as const).map(([nombre, valor]) => (
              <div key={nombre}><dt>{nombre}</dt><dd>{kg(valor)} kg</dd></div>
            ))}
          </dl>
          {d.sin_peso && <div className="pid-banner prg-banner-edit">Hay registros en unidades sin peso: no suman kg en estos totales.</div>}

          <section className="pid-card prg-card pid-scroll" aria-label="Saldo por ID">
            <div className="prg-card-head"><h2>{d.area.nombre} · saldo por ID</h2></div>
            <table className="pid-table prg-table">
              <thead><tr><th className="left">ID</th><th className="left">Producto</th><th>Inicial kg</th><th>Ingresó kg</th><th>Salió kg</th><th>Saldo kg</th></tr></thead>
              <tbody>
                {!d.ids.length && <tr><td colSpan={6} className="pid-empty">El área no tuvo material en estas fechas.</td></tr>}
                {d.ids.map(f => (
                  <tr key={f.orden_produccion.id} className="pid-row">
                    <td className="left">{verId(f.orden_produccion)}</td>
                    <td className="prg-prod"><b>{f.producto || "Producto"}</b>{f.cliente}</td>
                    <td>{kg(f.inicial)}</td><td>{kg(f.entradas)}</td><td>{kg(f.salidas)}</td>
                    <td><b>{kg(f.saldo)}</b>{f.sin_peso && <small className="mat-falta"> (hay registros sin peso)</small>}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </section>

          <section className="pid-card prg-card pid-scroll mat-bloque" aria-label="Movimientos del área">
            <div className="prg-card-head"><h2>Movimientos</h2></div>
            <table className="pid-table prg-table">
              <thead><tr><th className="left">Fecha</th><th className="left">ID</th><th className="left">Movimiento</th><th>Entrada kg</th><th>Salida kg</th><th>Saldo del área kg</th></tr></thead>
              <tbody>
                {!d.lineas.length && <tr><td colSpan={6} className="pid-empty">Sin movimientos en estas fechas.</td></tr>}
                {d.lineas.map((l, i) => (
                  <tr key={i} className="pid-row">
                    <td className="left">{fechaHora(l.fecha)}</td>
                    <td className="left">{verId(l.orden_produccion)}</td>
                    <td className="prg-prod"><b>{[l.tipo, l.referencia].filter(Boolean).join(" · ")}</b>{l.sin_peso ? "Registrado en unidades sin peso" : l.nota}</td>
                    <td>{kg(l.entrada)}</td><td>{kg(l.salida)}</td><td>{kg(l.saldo)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </section>
          <p className="prg-note">En la primera área de la ruta ingresa lo que produce; su mezcla se controla en Materiales y mezclas. En las demás ingresa lo que reciben por WIP. Lo que está en tránsito ya salió de un área y todavía no ingresó a la otra.</p>
        </>
      )}
    </>
  );
}
