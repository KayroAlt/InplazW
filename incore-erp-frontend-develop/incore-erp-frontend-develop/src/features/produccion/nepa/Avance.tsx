/** Cuánto de cada pedido ya está en Almacenes y dónde está lo que falta. */
import { useState } from "react";

import { coincide, kilos } from "../materiales/materiales.model";
import { diaDe } from "../wip/wip.model";
import type { AvanceNepa } from "../wip/wip.types";
import { BarraNepa } from "./BarraNepa";
import { Filtros } from "./Filtros";
import { faltaEnAlmacenes, menosQueLoPedido, plazo, type Busqueda } from "./nepa.model";

const VER = [{ id: "", label: "Les falta" }, { id: "completos", label: "Terminados" }, { id: "todos", label: "Todos" }];
const TANDA = 40;

export function Avance({ avance, busqueda, onBuscar, onVerNotas }: {
  avance: AvanceNepa[];
  busqueda: Busqueda;
  onBuscar: (busqueda: Busqueda) => void;
  onVerNotas: (id: string) => void;
}) {
  const [cuantos, setCuantos] = useState(TANDA);
  const hoy = diaDe(new Date());
  const filas = avance.filter(a =>
    (busqueda.ver === "todos" || a.completo === (busqueda.ver === "completos")) && coincide(busqueda.q ?? "", a.orden_produccion.numero, a.pedido, a.cliente, a.producto));

  return (
    <>
      <Filtros busqueda={busqueda} onBuscar={b => { setCuantos(TANDA); onBuscar(b); }} opciones={VER} placeholder="Buscar ID, pedido, cliente o producto" />
      {!filas.length && <p className="pid-card pid-empty">{busqueda.q?.trim() ? "Nada coincide con lo que buscas." : busqueda.ver === "completos" ? "Ningún pedido está terminado todavía." : "No falta entregar nada."}</p>}
      {filas.length > 0 && (
        <table className="pid-card nepa-pedidos">
          <thead><tr><th>Para el</th><th>ID y producto</th><th>Cliente y pedido</th><th>Cómo va, en kg</th><th className="n">Falta en Almacenes</th></tr></thead>
          <tbody>
            {filas.slice(0, cuantos).map(a => {
              const { numero } = a.orden_produccion;
              const fecha = plazo(a.fecha_entrega, hoy, a.completo);
              const falta = faltaEnAlmacenes(a);
              const menos = menosQueLoPedido(a);
              return (
                <tr key={a.orden_produccion.id}>
                  <td><span className={`pid-badge ${fecha.tono}`}>{fecha.texto}</span></td>
                  <td>
                    <b className="mat-nombre">{numero}</b><br />{a.producto || "Producto"}
                    {a.notas > 0 && <><br /><button type="button" className="reg-enlace" aria-label={`Ver las notas de ${numero}`} onClick={() => onVerNotas(numero)}>Ver {a.notas} {a.notas === 1 ? "nota" : "notas"}</button></>}
                  </td>
                  <td>{a.cliente}<small className="mat-nota">{a.pedido}</small></td>
                  <td><BarraNepa avance={a} /></td>
                  <td className="n">
                    {a.completo ? <b className="nepa-completo">{menos > 0 ? "Terminado" : "Completo"}</b> : <b className="nepa-falta">{falta === null ? "Se pesa al entregar" : `${kilos(falta)} kg`}</b>}
                    {a.kg_objetivo !== null && <small className="mat-nota">de {kilos(a.kg_objetivo)} kg</small>}
                    {menos > 0 && <small className="mat-nota">{kilos(menos)} kg menos que lo pedido</small>}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      )}
      {filas.length > cuantos && <button type="button" className="reg-boton wip-mas" onClick={() => setCuantos(cuantos + TANDA)}>Mostrar más ({filas.length - cuantos})</button>}
    </>
  );
}
