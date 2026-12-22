import { Fragment } from "react";
import { ChevronDown, ChevronRight } from "lucide-react";
import { Link } from "react-router-dom";

import { RiskSignal } from "./RiskSignal";
import {
  ESTADO_LABEL,
  clampPct,
  estadoId,
  estadoPedido,
  fechaCorta,
  filasIds,
  fmt,
  fmtKg,
  fmtPct,
  fmtUnidades,
  importeId,
  medidaProducto,
  especificacionesLegibles,
  riesgoDescripcion,
  riesgoPedido,
  textoDias,
  toNumber,
  type FilaId,
} from "./pedidos-ids.model";
import { editable } from "../registro/registro.model";
import type { PedidoIdProduccion, PedidoIdsPedido, PedidoIdsProducto } from "../pedidos-ids.types";

interface RutaProps {
  canCrearRuta: boolean;
  creandoRuta: boolean;
  onCrearRuta: (id: PedidoIdProduccion) => void;
  onCorte: (producto: PedidoIdsProducto) => void;
}

export interface PedidosIdsTablaProps extends RutaProps {
  pedidos: PedidoIdsPedido[];
  expandedPedidos: Set<number>;
  expandedAreas: Set<number>;
  onTogglePedido: (pedidoId: number) => void;
  onToggleArea: (idId: number) => void;
  onAgregarId: (pedido: PedidoIdsPedido) => void;
  onPdf: (pedido: PedidoIdsPedido, idId?: number) => void;
}

function Progress({ value }: { value: number }) {
  const pct = clampPct(value);
  return (
    <div className="pid-prog" title="Avance promedio de las áreas de la ruta">
      <div className="pid-track"><i className={pct >= 100 ? "done" : ""} style={{ width: `${pct}%` }} /></div>
      <small>{fmtPct(pct)}</small>
    </div>
  );
}

function Pair({ done, pending, decimals = 2 }: { done: string | null | undefined; pending: string | null | undefined; decimals?: number }) {
  if (toNumber(done) === null && toNumber(pending) === null) return <>—</>;
  return (
    <div className="pid-pair">
      <strong>{fmt(done, decimals)}</strong>
      <small>Pend. {fmt(pending, decimals)}</small>
    </div>
  );
}

const DATE_TONE: Record<ReturnType<typeof riesgoPedido>, string> = {
  late: "late",
  red: "red",
  yellow: "yellow",
  green: "green",
  none: "none",
  closed: "closed",
};

export function PedidosIdsTabla(props: PedidosIdsTablaProps) {
  const { pedidos, expandedPedidos, onTogglePedido, onAgregarId, onPdf } = props;
  return (
    <div className="pid-scroll">
      <table className="pid-table">
        <thead>
          <tr>
            <th rowSpan={2} className="left">Pedido / cliente</th>
            <th rowSpan={2}>Entrega<small>Días restantes</small></th>
            <th rowSpan={2}>Estado</th>
            <th rowSpan={2}>Avance</th>
            <th rowSpan={2}>ID</th>
            <th colSpan={2} className="divider">Kilogramos</th>
            <th colSpan={2} className="divider">Unidades*</th>
            <th rowSpan={2} className="divider">Importe<br />Bs</th>
            <th rowSpan={2}>Acciones</th>
          </tr>
          <tr>
            <th className="divider">Objetivo</th>
            <th>PT / pend.</th>
            <th className="divider">Objetivo</th>
            <th>PT / pend.</th>
          </tr>
        </thead>
        <tbody>
          {pedidos.map(pedido => {
            const open = expandedPedidos.has(pedido.id);
            const riesgo = riesgoPedido(pedido);
            const estado = estadoPedido(pedido);
            const dias = textoDias(pedido);
            const kgParcial = pedido.kg_objetivo_completo === false;
            return (
              <Fragment key={pedido.id}>
                <tr className={`pid-row${open ? " open" : ""}`}>
                  <td className="left">
                    <div className="pid-name">
                      <button
                        type="button"
                        className="pid-toggle"
                        aria-label={`${open ? "Contraer" : "Expandir"} pedido ${pedido.numero}`}
                        aria-expanded={open}
                        onClick={() => onTogglePedido(pedido.id)}
                      >
                        {open ? <ChevronDown /> : <ChevronRight />}
                      </button>
                      <div>
                        <span className="pid-number">
                          <button type="button" className="pid-link" onClick={() => onTogglePedido(pedido.id)}>{pedido.numero}</button>
                          {riesgo !== "closed" && <RiskSignal riesgo={riesgo} label={`Entrega: ${riesgoDescripcion(pedido)}`} size="sm" />}
                        </span>
                        <small>{pedido.cliente || "Sin cliente"}</small>
                      </div>
                    </div>
                  </td>
                  <td>
                    <span className={`pid-date ${DATE_TONE[riesgo]}`}>{fechaCorta(pedido.fecha_entrega)}</span>
                    {dias && pedido.fecha_entrega && <small className={`pid-days ${DATE_TONE[riesgo]}`}>{dias}</small>}
                  </td>
                  <td><span className={`pid-badge ${estado}`}>{ESTADO_LABEL[estado]}</span></td>
                  <td><Progress value={pedido.avance} /></td>
                  <td className="num">{pedido.cantidad_ids}</td>
                  <td className="num divider" title={kgParcial ? `Parcial: ${pedido.detalles_sin_kg} detalle(s) sin kg` : undefined}>
                    {fmtKg(pedido.kg_objetivo ?? pedido.kg_objetivo_parcial ?? null)}{kgParcial ? "*" : ""}
                  </td>
                  <td className="num"><Pair done={pedido.kg_terminado} pending={pedido.kg_pendiente} /></td>
                  <td className="num divider">{fmtUnidades(pedido.unidades_objetivo)}</td>
                  <td className="num"><Pair done={pedido.unidades_terminadas} pending={pedido.unidades_pendientes} decimals={0} /></td>
                  <td className="num divider">{fmt(pedido.importe_bs)}</td>
                  <td>
                    <div className="pid-actions">
                      <button type="button" className="pid-btn mini" onClick={() => onAgregarId(pedido)}>+ ID</button>
                      <button type="button" className="pid-btn mini" onClick={() => onPdf(pedido)}>PDF</button>
                    </div>
                  </td>
                </tr>
                {open && (
                  <tr>
                    <td colSpan={11} className="pid-panel-cell">
                      <PanelIds {...props} pedido={pedido} />
                    </td>
                  </tr>
                )}
              </Fragment>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

function PanelIds({ pedido, expandedAreas, onToggleArea, onAgregarId, onPdf, canCrearRuta, creandoRuta, onCrearRuta, onCorte }: PedidosIdsTablaProps & { pedido: PedidoIdsPedido }) {
  const filas = filasIds(pedido);
  const riesgo = riesgoPedido(pedido);
  return (
    <div className="pid-panel">
      <div className="pid-panel-head">
        <strong>{pedido.cantidad_ids} ID · detalle del pedido</strong>
        <span>Seguimiento comercial · pulsa un ID para ver sus áreas</span>
      </div>
      <div className="pid-scroll">
        <table className="pid-table pid-subtable">
          <thead>
            <tr>
              <th rowSpan={2} className="left">ID</th>
              <th rowSpan={2} className="left">Producto / medida</th>
              <th rowSpan={2}>Estado</th>
              <th colSpan={2} className="divider">Kilogramos</th>
              <th colSpan={2} className="divider">Unidades*</th>
              <th rowSpan={2} className="divider">Avance</th>
              <th rowSpan={2}>Importe<br />Bs</th>
              <th rowSpan={2}>Detalle</th>
            </tr>
            <tr>
              <th className="divider">Objetivo</th>
              <th>PT / pend.</th>
              <th className="divider">Objetivo</th>
              <th>PT / pend.</th>
            </tr>
          </thead>
          <tbody>
            {filas.length === 0 && (
              <tr><td colSpan={10} className="pid-empty">Este pedido no tiene productos registrados.</td></tr>
            )}
            {filas.map(fila => (
              <FilaIdRow
                key={`${fila.producto.id}-${fila.id?.id ?? "sin-id"}`}
                fila={fila}
                pedido={pedido}
                riesgoPedido={riesgo}
                abierta={fila.id ? expandedAreas.has(fila.id.id) : false}
                onToggleArea={onToggleArea}
                onAgregarId={onAgregarId}
                onPdf={onPdf}
                ruta={{ canCrearRuta, creandoRuta, onCrearRuta, onCorte }}
              />
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

function Corte({ producto, puedeEditar, onCorte }: { producto: PedidoIdsProducto; puedeEditar: boolean; onCorte: RutaProps["onCorte"] }) {
  const { corte } = producto;
  if (!corte) return null;
  const texto = corte.ancho ? `Corte a medida: ${editable(corte.ancho)} cm` : "Cortar a medida";
  if (corte.editable && puedeEditar) {
    return <button type="button" className="pid-link pid-corte" onClick={() => onCorte(producto)}>{texto}</button>;
  }
  return corte.ancho ? <small>{texto}</small> : null;
}

function FilaIdRow({ fila, pedido, riesgoPedido: riesgo, abierta, onToggleArea, onAgregarId, onPdf, ruta }: {
  fila: FilaId;
  pedido: PedidoIdsPedido;
  riesgoPedido: ReturnType<typeof riesgoPedido>;
  abierta: boolean;
  onToggleArea: (idId: number) => void;
  onAgregarId: (pedido: PedidoIdsPedido) => void;
  onPdf: (pedido: PedidoIdsPedido, idId?: number) => void;
  ruta: RutaProps;
}) {
  const { producto, id } = fila;
  const specs = especificacionesLegibles(producto);
  const productoCell = (
    <td className="pid-product" title={specs.join(" · ") || undefined}>
      <b>{producto.nombre}</b>
      <small>{medidaProducto(producto)}</small>
      <Corte producto={producto} puedeEditar={ruta.canCrearRuta} onCorte={ruta.onCorte} />
    </td>
  );

  if (!id) {
    const pendiente = toNumber(producto.cantidad_ids_pendientes) ?? 0;
    return (
      <tr className="pid-row">
        <td className="left"><span className="pid-sin-id">Sin ID</span></td>
        {productoCell}
        <td><span className="pid-badge neutral">Sin ID generado</span></td>
        <td className="num divider">{fmtKg(producto.kg_objetivo)}</td>
        <td className="num">—</td>
        <td className="num divider">{fmtUnidades(producto.unidades_objetivo)}</td>
        <td className="num">—</td>
        <td className="divider">—</td>
        <td className="num">{fmt(producto.importe_bs)}</td>
        <td>
          {pendiente > 0 && <button type="button" className="pid-btn mini" onClick={() => onAgregarId(pedido)}>+ ID</button>}
        </td>
      </tr>
    );
  }

  const estado = estadoId(id);
  const terminado = estado.tone === "finalizado";
  const mostrarRiesgo = !terminado && (riesgo === "late" || riesgo === "red" || riesgo === "yellow");
  return (
    <>
      <tr className={`pid-row${abierta ? " open" : ""}`}>
        <td className="left">
          <div className="pid-name">
            <button
              type="button"
              className="pid-toggle"
              aria-label={`${abierta ? "Ocultar" : "Ver"} áreas del ID ${id.numero}`}
              aria-expanded={abierta}
              onClick={() => onToggleArea(id.id)}
            >
              {abierta ? <ChevronDown /> : <ChevronRight />}
            </button>
            <span className="pid-number">
              <button type="button" className="pid-link" onClick={() => onToggleArea(id.id)}>{id.numero}</button>
              {mostrarRiesgo && <RiskSignal riesgo={riesgo} label={`Pedido: ${riesgoDescripcion(pedido)}`} size="sm" />}
            </span>
          </div>
        </td>
        {productoCell}
        <td><span className={`pid-badge ${estado.tone === "neutral" ? "neutral" : estado.tone}`}>{estado.label}</span></td>
        <td className="num divider">{fmtKg(id.kg_objetivo)}</td>
        <td className="num"><Pair done={id.kg_terminado} pending={id.kg_pendiente} /></td>
        <td className="num divider">{fmtUnidades(id.unidades_objetivo)}</td>
        <td className="num"><Pair done={id.unidades_terminadas} pending={id.unidades_pendientes} decimals={0} /></td>
        <td className="divider"><Progress value={id.avance} /></td>
        <td className="num">{fmt(importeId(producto, id))}</td>
        <td>
          <button type="button" className="pid-btn mini" aria-expanded={abierta} onClick={() => onToggleArea(id.id)}>
            {abierta ? "Ocultar" : "Áreas"}
          </button>
        </td>
      </tr>
      {abierta && (
        <tr>
          <td colSpan={10} className="pid-areas-cell">
            <AvanceAreas id={id} producto={producto} onPdf={() => onPdf(pedido, id.id)} {...ruta} />
          </td>
        </tr>
      )}
    </>
  );
}

export function AvanceAreas({ id, producto, onPdf, canCrearRuta, creandoRuta, onCrearRuta }: Omit<RutaProps, "onCorte"> & {
  id: PedidoIdProduccion;
  producto: PedidoIdsProducto;
  onPdf: () => void;
}) {
  const unidad = producto.unidad || "unid.";
  const material = producto.especificaciones?.material;
  return (
    <section className="pid-areas" aria-label={`Avance por áreas del ID ${id.numero}`}>
      <div className="pid-areas-head">
        <h3>Avance por áreas · ID {id.numero}</h3>
        <span>Según registros de producción y entregas a Almacenes{material ? ` · ${material.toUpperCase()}` : ""}</span>
      </div>
      {id.fases.length === 0 ? (
        <p className="pid-filter-note">Ruta productiva aún sin definir. No hay avance por área para mostrar.</p>
      ) : (
        <table className="pid-areas-table">
          <thead>
            <tr>
              <th>Área</th>
              <th>Objetivo ({unidad})</th>
              <th>Hecho ({unidad})</th>
              <th>Restante ({unidad})</th>
              <th className="prog">Avance</th>
              <th className="state">Estado</th>
            </tr>
          </thead>
          <tbody>
            {id.fases.map(fase => (
              <tr key={fase.clave}>
                <td>{fase.nombre}</td>
                <td>{fmt(fase.objetivo)}</td>
                <td>{fmt(fase.producido)}</td>
                <td>{fmt(fase.pendiente)}</td>
                <td className="prog">{fase.avance === null ? <span title="Falta el peso del producto">—</span> : <Progress value={fase.avance} />}</td>
                <td className="state">
                  <span className={`pid-area-state ${fase.estado}`}>
                    {fase.estado === "completada" ? "Completada" : fase.estado === "en_proceso" ? "En proceso" : "Pendiente"}
                  </span>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      <div className="pid-areas-foot">
        <span>Cantidades en la unidad comercial de la línea. Las etapas no se suman entre sí.</span>
        <span className="pid-actions">
          {id.fases.length === 0 && canCrearRuta && (
            <button type="button" className="pid-btn mini blue" disabled={creandoRuta} onClick={() => onCrearRuta(id)}>Crear ruta</button>
          )}
          <Link className="pid-btn mini" to={`/produccion/ejecucion?id=${id.id}`}>Ejecución</Link>
          <button type="button" className="pid-btn mini" onClick={onPdf}>PDF seguimiento</button>
        </span>
      </div>
    </section>
  );
}
