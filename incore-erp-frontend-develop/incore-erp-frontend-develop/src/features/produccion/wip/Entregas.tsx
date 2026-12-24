/** Lo que cada área tiene listo para entregar, lo que está fuera de la ruta y lo que está por recibir. */
import { useState } from "react";
import { Link } from "react-router-dom";

import { LoadingState } from "@/components/ui/States";
import { fechaHora } from "../ejecucion/ejecucion.model";
import { Aviso } from "../materiales/partes";
import { fmt } from "../programacion/programacion.model";
import { VentanaDevolver, VentanaEntregar, VentanaMerma, VentanaMover, VentanaRecibir } from "./Ventanas";
import { useEntregas } from "./wip.api";
import type { Entrega, Listo } from "./wip.types";

type Abierta = { tipo: "entregar" | "merma"; listo: Listo } | { tipo: "mover" } | { tipo: "recibir" | "devolver"; entrega: Entrega } | null;

export function Entregas() {
  const q = useEntregas();
  const [abierta, setAbierta] = useState<Abierta>(null);
  const [mensaje, setMensaje] = useState("");
  if (q.isLoading) return <LoadingState message="Cargando entregas…" />;
  const d = q.data;
  const abrir = (ventana: Abierta) => { setMensaje(""); setAbierta(ventana); };
  const cierre = { onCerrar: () => setAbierta(null), onHecho: setMensaje };

  return (
    <>
      <Aviso error={q.error} />
      {mensaje && <div className="pid-banner ok" role="status">{mensaje}</div>}
      <section className="pid-card prg-card pid-scroll" aria-label="Listo para entregar">
        <div className="prg-card-head">
          <h2>Listo para entregar</h2>
          {d?.puede_ejecutar && d.otros.length > 0 && <button type="button" className="pid-btn mini" onClick={() => abrir({ tipo: "mover" })}>Mover otro material</button>}
        </div>
        <table className="pid-table prg-table">
          <thead><tr><th className="left">ID</th><th className="left">Producto</th><th className="left">De → a</th><th>Kg listos</th><th /></tr></thead>
          <tbody>
            {!d?.listos.length && <tr><td colSpan={5} className="pid-empty">Ningún área tiene material por entregar.</td></tr>}
            {d?.listos.map(l => (
              <tr key={l.operacion} className="pid-row">
                <td className="left"><Link className="pid-link" to={`/produccion/ejecucion?id=${l.orden_produccion.id}`}>{l.orden_produccion.numero}</Link></td>
                <td className="prg-prod"><b>{l.producto || "Producto"}</b>{l.cliente}</td>
                <td className="left">{l.origen} → {l.destino}</td>
                <td><b>{fmt(l.kg, 2)}</b></td>
                <td><div className="prg-actions">
                  {d.puede_ejecutar && <button type="button" className="pid-btn mini blue" aria-label={`Entregar ${l.orden_produccion.numero} a ${l.destino}`} onClick={() => abrir({ tipo: "entregar", listo: l })}>Entregar</button>}
                </div></td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>

      {!!d?.de_paso.length && (
        <section className="pid-card prg-card pid-scroll mat-bloque" aria-label="Fuera de la ruta">
          <div className="prg-card-head"><h2>Fuera de la ruta</h2></div>
          <table className="pid-table prg-table">
            <thead><tr><th className="left">ID</th><th className="left">Producto</th><th className="left">Está en</th><th className="left">Sigue a</th><th>Kg</th><th /></tr></thead>
            <tbody>
              {d.de_paso.map(l => (
                <tr key={`${l.operacion}-${l.area_origen}-${l.sin_procesar}`} className="pid-row">
                  <td className="left"><Link className="pid-link" to={`/produccion/ejecucion?id=${l.orden_produccion.id}`}>{l.orden_produccion.numero}</Link></td>
                  <td className="prg-prod"><b>{l.producto || "Producto"}</b>{l.cliente}</td>
                  <td className="prg-prod"><b>{l.origen}</b>{l.motivo}</td>
                  <td className="left">{l.destino || <Link className="pid-link" to="/produccion/nepa">Almacenes, por NEPA</Link>}</td>
                  <td><b>{fmt(l.kg, 2)}</b></td>
                  <td><div className="prg-actions">
                    {d.puede_ejecutar && (
                      <>
                        <button type="button" className="pid-btn mini" aria-label={`Merma de ${l.orden_produccion.numero} en ${l.origen}`} onClick={() => abrir({ tipo: "merma", listo: l })}>Merma</button>
                        <button type="button" className="pid-btn mini blue" aria-label={`Entregar ${l.orden_produccion.numero} desde ${l.origen}`} onClick={() => abrir({ tipo: "entregar", listo: l })}>Entregar</button>
                      </>
                    )}
                  </div></td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )}

      <section className="pid-card prg-card pid-scroll mat-bloque" aria-label="En tránsito">
        <div className="prg-card-head"><h2>En tránsito, por recibir</h2></div>
        <table className="pid-table prg-table">
          <thead><tr><th className="left">Entrega</th><th className="left">ID</th><th className="left">De → a</th><th className="left">Entregó</th><th>Kg</th><th /></tr></thead>
          <tbody>
            {!d?.en_transito.length && <tr><td colSpan={6} className="pid-empty">No hay entregas por recibir.</td></tr>}
            {d?.en_transito.map(e => (
              <tr key={e.id} className="pid-row">
                <td className="left"><b>{e.numero}</b></td>
                <td className="prg-prod"><b>{e.orden_produccion.numero}</b>{e.cliente}</td>
                <td className="prg-prod"><b>{e.origen} → {e.destino}</b>{e.motivo_desvio}</td>
                <td className="prg-prod"><b>{e.entregada_por}</b>{fechaHora(e.entregada_en)}</td>
                <td><b>{fmt(e.kg, 2)}</b></td>
                <td><div className="prg-actions">
                  {d.puede_ejecutar && (
                    <>
                      <button type="button" className="pid-btn mini" aria-label={`Devolver ${e.numero}`} onClick={() => abrir({ tipo: "devolver", entrega: e })}>Devolver</button>
                      <button type="button" className="pid-btn mini blue" aria-label={`Recibir ${e.numero}`} onClick={() => abrir({ tipo: "recibir", entrega: e })}>Recibir</button>
                    </>
                  )}
                </div></td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>

      {abierta?.tipo === "entregar" && <VentanaEntregar listo={abierta.listo} {...cierre} />}
      {abierta?.tipo === "mover" && <VentanaMover otros={d?.otros ?? []} {...cierre} />}
      {abierta?.tipo === "merma" && <VentanaMerma listo={abierta.listo} {...cierre} />}
      {abierta?.tipo === "recibir" && <VentanaRecibir entrega={abierta.entrega} {...cierre} />}
      {abierta?.tipo === "devolver" && <VentanaDevolver entrega={abierta.entrega} {...cierre} />}
    </>
  );
}
