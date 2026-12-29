/** Lo que hizo un área: sus datos, lo que produjo cada turno y lo que pasó a la siguiente. */
import { Fragment, useState } from "react";
import { Link } from "react-router-dom";

import { fmt, num } from "../../programacion/programacion.model";
import { datosComprobante } from "../../wip/comprobante.model";
import type { Entrega } from "../../wip/wip.types";
import {
  calidad, dia, estadoArea, fueraDeRuta, kg, momento, nombreBultos, parada, saldoArea, textoTipos, TITULO_DESPERDICIO, totalBultos, trabajo,
} from "./reporte.model";
import type { AreaReporte } from "./reporte.types";

function Dato({ nombre, valor, detalle }: { nombre: string; valor: string; detalle?: string | null }) {
  return <div><dt>{nombre}</dt><dd>{valor}{detalle && <small>{detalle}</small>}</dd></div>;
}

function Produccion({ area }: { area: AreaReporte }) {
  if (!area.produccion.length) return <p className="reg-nota">Todavía no anotó nada.</p>;
  return (
    <table className="rep-tabla">
      <thead><tr><th scope="col">Fecha</th><th scope="col">Operador</th><th scope="col" className="num">{nombreBultos(area)}</th><th scope="col" className="num">Kilos</th><th scope="col" className="num">{TITULO_DESPERDICIO}</th></tr></thead>
      <tbody>
        {area.produccion.map(f => (
          <tr key={`${f.fecha}-${f.turno}-${f.operadores}`}>
            <th scope="row">{dia(f.fecha)}{f.turno && <small>turno {f.turno.toLowerCase()}</small>}</th>
            <td>{f.operadores || <span className="reg-nota">Sin anotar</span>}</td>
            <td className="num">{f.bultos || "—"}</td>
            <td className="num">{kg(f.kg)}{num(f.no_conforme) > 0 && <small className="rep-alerta">{kg(f.no_conforme)} no conformes</small>}</td>
            <td className="num">{kg(f.desperdicio)}</td>
          </tr>
        ))}
      </tbody>
      <tfoot><tr><td colSpan={2}>Total</td><td className="num">{totalBultos(area)}</td><td className="num">{kg(area.kg_producido)}</td><td className="num">{kg(area.kg_desperdicio)}</td></tr></tfoot>
    </table>
  );
}

function recibido(e: Entrega) {
  if (e.estado === "en_transito") return <span className="rep-alerta">Falta recibir</span>;
  if (e.estado === "devuelta") return <span className="rep-alerta">Devuelto</span>;
  if (e.estado === "baja") return "—";
  return <>{kg(e.kg_recibidos)}{e.kg_diferencia && <small className="rep-alerta">{fmt(e.kg_diferencia, 2)} menos</small>}</>;
}

function Traspasos({ area }: { area: AreaReporte }) {
  const [abierto, setAbierto] = useState<number | null>(null);
  if (!area.traspasos.length) return <p className="reg-nota">Todavía no entregó nada.</p>;
  return (
    <table className="rep-tabla">
      <thead><tr><th scope="col">Comprobante</th><th scope="col">Entregado</th><th scope="col" className="num">{area.clave === "confeccion" ? "Paquetes" : "Rollos"}</th><th scope="col" className="num">Kilos</th><th scope="col" className="num">Recibido</th></tr></thead>
      <tbody>
        {area.traspasos.map(e => {
          const c = datosComprobante({ ...e, sigue: "" });
          return (
            <Fragment key={e.id}>
              <tr>
                <th scope="row">
                  <button type="button" className="rep-enlace" aria-expanded={abierto === e.id} onClick={() => setAbierto(abierto === e.id ? null : e.id)}>{e.numero}</button>
                  {fueraDeRuta(area, e) && <small>{e.origen} → {e.destino}</small>}
                </th>
                <td>{momento(e.entregada_en)}</td>
                <td className="num">{e.bultos ?? "—"}</td>
                <td className="num">{kg(e.kg)}</td>
                <td className="num">{recibido(e)}</td>
              </tr>
              {abierto === e.id && (
                <tr>
                  <td colSpan={5} className="rep-comprobante">
                    {c.personas.map(p => <p key={p.papel}>{p.papel}: <b>{p.nombre}</b>{p.fecha && `, ${p.fecha}`}</p>)}
                    {[c.bobinas, c.sigue, c.motivo, c.observaciones && `Nota: ${c.observaciones}`].filter(Boolean).map(t => <p key={t}>{t}</p>)}
                    <Link className="pid-link" to={`/produccion/wip?vista=comprobante&wip=${e.id}`}>Abrir el comprobante para imprimirlo</Link>
                  </td>
                </tr>
              )}
            </Fragment>
          );
        })}
      </tbody>
    </table>
  );
}

export function Area({ numero, area: a, sobrante }: { numero: number; area: AreaReporte; sobrante: number }) {
  const estado = estadoArea(a);
  const cuando = trabajo(a);
  const paradas = parada(a.paradas);
  const unidades = num(a.unidades_producidas);
  return (
    <section className="pid-card rep-area" aria-label={a.etapa}>
      <div className="rep-ficha">
        <div className="rep-titulo"><h2>{numero}. {a.etapa}</h2><span className={`pid-badge ${estado.tono}`}>{estado.texto}</span></div>
        <dl>
          <Dato nombre="Máquina" valor={a.equipo.codigo} detalle={a.maquina_programada && `programada en ${a.maquina_programada.codigo}`} />
          <Dato nombre={cuando.nombre} valor={cuando.valor} />
          <Dato nombre={numero === 1 ? "Mezcla recibida" : "Recibido"} valor={a.kg_recibido === null ? "Sin control" : `${kg(a.kg_recibido)} kg`} />
          {unidades > 0 && <Dato nombre="Unidades hechas" valor={fmt(unidades, 0)} />}
          <Dato nombre="Máquina parada" valor={paradas.total} detalle={paradas.motivos} />
          <Dato nombre="Calidad" valor={calidad(a)} detalle={a.calidad?.observaciones} />
        </dl>
      </div>
      <div className="rep-tablas">
        <div><h3>Lo que produjo</h3><Produccion area={a} />{a.desperdicio_tipos.length > 0 && <p className="rep-saldo"><b>{TITULO_DESPERDICIO}.</b> {textoTipos(a.desperdicio_tipos)}</p>}</div>
        <div><h3>{a.traspasos.some(e => fueraDeRuta(a, e)) ? "Lo que entregó" : `Lo que pasó a ${a.destino}`}</h3><Traspasos area={a} /></div>
        {a.iniciada_en && <p className="rep-saldo">{saldoArea(a, sobrante)}</p>}
        {a.notas.length > 0 && <div><h3>Notas</h3><ul className="rep-notas">{a.notas.map(n => <li key={n}>{n}</li>)}</ul></div>}
      </div>
    </section>
  );
}
