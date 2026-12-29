/** Piezas comunes de Flexografía y Almacenes: tabla de pedidos, cantidades por línea y devoluciones. */
import { Fragment, useState, type FormEvent, type ReactNode } from "react";

import { fechaHora, leerNumero } from "../materiales/materiales.model";
import { Aviso, Campo } from "../materiales/partes";
import { Ventana } from "../programacion/components/Reportes";
import { fmt, num } from "../programacion/programacion.model";
import { useAccionTintas } from "./tintas.api";
import { cantidad } from "./tintas.model";
import type { CantidadLinea, DevolucionTintas, LineaPedido, PedidoTintas } from "./tintas.types";

const TONO = {
  pendiente: "pendiente", entregado: "en_curso", recibido: "finalizado", anulado: "neutral", recibida: "finalizado", anulada: "neutral",
} as const;

const persona = (nombre: string | null, fecha: string | null) => [nombre, fecha && fechaHora(fecha)].filter(Boolean).join(" · ");
const editable = (n: number) => String(Math.round(n * 100) / 100).replace(".", ",");

function Linea({ linea: l }: { linea: LineaPedido }) {
  const menos = [
    l.entregada !== null && num(l.entregada) < num(l.pedida) && `entregado ${fmt(l.entregada, 2)}`,
    l.recibida !== null && num(l.recibida) < num(l.entregada) && `recibido ${fmt(l.recibida, 2)}`,
  ].filter(Boolean).join(", ");
  return <li>Cámara {l.camara}: <b>{l.articulo.nombre}</b> {cantidad(l.pedida, l.articulo)}{menos && <span className="mat-falta"> · {menos}</span>}</li>;
}

export function TablaPedidos({ pedidos, vacio, conTrabajo, acciones }: {
  pedidos: PedidoTintas[];
  vacio: string;
  conTrabajo?: boolean;
  acciones: (pedido: PedidoTintas) => ReactNode;
}) {
  return (
    <div className="pid-scroll">
      <table className="pid-table prg-table" aria-label="Pedidos de tintas">
        <thead><tr><th className="left">Pedido</th>{conTrabajo && <th className="left">Trabajo</th>}<th className="left">Tintas y solventes</th><th className="left">Estado</th><th /></tr></thead>
        <tbody>
          {pedidos.length === 0 && <tr><td colSpan={5} className="pid-empty">{vacio}</td></tr>}
          {pedidos.map(p => {
            const notas = [p.observaciones, p.motivo_entrega, p.motivo_recepcion, p.motivo_anulacion].filter(Boolean).join(" · ");
            return (
              <tr key={p.id} className="pid-row">
                <td className="prg-prod"><b>{p.numero}</b>{persona(p.pedido_por, p.pedido_en)}</td>
                {conTrabajo && <td className="prg-prod"><b>{p.orden_produccion.numero}</b>{p.maquina}</td>}
                <td className="left"><ul className="tin-lineas">{p.lineas.map(l => <Linea key={l.id} linea={l} />)}</ul>{notas && <small className="mat-nota">{notas}</small>}</td>
                <td className="left"><span className={`pid-badge ${TONO[p.estado]}`}>{p.estado_label}</span></td>
                <td><div className="prg-actions">{acciones(p)}</div></td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

/** Entrega o recepción de un pedido: propone lo esperado y, si es menos, pide el motivo. */
export function FormCantidades({ pedido, titulo, boton, campo, saldos, escrito, onEnviar, onCerrar }: {
  pedido: PedidoTintas;
  titulo: string;
  boton: string;
  /** Lo máximo que se puede escribir en cada línea. */
  campo: "pedida" | "entregada";
  /** Saldo por artículo: solo al entregar. */
  saldos?: Map<string, number>;
  /** Kg que ya figuran a mano en la cámara de esa línea: solo al recibir. */
  escrito?: (linea: LineaPedido) => number;
  onEnviar: (lineas: CantidadLinea[], motivo: string, incluidas: number[]) => Promise<unknown>;
  onCerrar: () => void;
}) {
  const accion = useAccionTintas();
  const filas = pedido.lineas.map(linea => {
    const saldo = saldos ? saldos.get(linea.articulo.clave) ?? 0 : null;
    return { linea, saldo, esperado: num(linea[campo]), maximo: Math.min(num(linea[campo]), saldo ?? Infinity) };
  });
  const [textos, setTextos] = useState(() => Object.fromEntries(filas.map(f => [f.linea.id, editable(f.maximo)])));
  const [motivo, setMotivo] = useState("");
  const [incluidas, setIncluidas] = useState<number[]>([]);
  const leidas = filas.map(f => ({ ...f, valor: leerNumero(textos[f.linea.id], 2) }));
  const invalida = leidas.some(f => f.valor === null || f.valor > f.maximo);
  const menor = leidas.some(f => f.valor !== null && f.valor < f.esperado);
  const enviar = (e: FormEvent) => {
    e.preventDefault();
    accion.mutate(() => onEnviar(leidas.map(f => ({ linea: f.linea.id, cantidad: String(f.valor) })), menor ? motivo.trim() : "", incluidas), { onSuccess: onCerrar });
  };
  return (
    <Ventana abierta onCerrar={onCerrar} titulo={titulo} subtitulo={`${pedido.orden_produccion.numero} · ${pedido.maquina}`}>
      <form className="mat-form" onSubmit={enviar}>
        <Aviso error={accion.error} />
        {leidas.map(({ linea: l, saldo, esperado, maximo, valor }) => <Fragment key={l.id}>
          <Campo label={`Cámara ${l.camara} · ${l.articulo.nombre} (${l.articulo.unidad})`}>
            <input className="pid-input" inputMode="decimal" value={textos[l.id]} onChange={e => setTextos({ ...textos, [l.id]: e.target.value })} />
            <small className={valor === null || valor > maximo ? "eje-error" : "mat-nota"}>
              {campo === "pedida" ? "Pedido" : "Entregado"}: {fmt(esperado, 2)}{saldo !== null && ` · saldo: ${fmt(saldo, 2)}`}
            </small>
          </Campo>
          {escrito && escrito(l) > 0 && (
            <label className="reg-check">
              <input type="checkbox" checked={incluidas.includes(l.id)} onChange={e => setIncluidas(e.target.checked ? [...incluidas, l.id] : incluidas.filter(id => id !== l.id))} />
              {" "}La cámara {l.camara} ya tiene {fmt(escrito(l), 2)} {l.articulo.unidad} escritos a mano: son estos mismos, no los sumes otra vez
            </label>
          )}
        </Fragment>)}
        {menor && <Campo label="Motivo de la diferencia"><input className="pid-input" maxLength={255} value={motivo} onChange={e => setMotivo(e.target.value)} /></Campo>}
        <button type="submit" className="pid-btn blue" disabled={invalida || (menor && !motivo.trim()) || accion.isPending}>{boton}</button>
      </form>
    </Ventana>
  );
}

/** Una cantidad con su texto: devolución, recepción de devolución, ingreso o ajuste. */
export function FormCantidad({ titulo, subtitulo, label, inicial = "", minimo = 0.01, maximo, texto, boton, nota, onEnviar, onCerrar }: {
  titulo: string;
  subtitulo: string;
  label: string;
  inicial?: string;
  minimo?: number;
  maximo?: number;
  /** El texto es obligatorio siempre, nunca o solo si la cantidad es menor que el máximo. */
  texto: { label: string; exige: "siempre" | "nunca" | "si-falta"; inicial?: string };
  boton: string;
  nota?: string;
  onEnviar: (cantidad: string, texto: string) => Promise<unknown>;
  onCerrar: () => void;
}) {
  const accion = useAccionTintas();
  const [cifra, setCifra] = useState(num(inicial) ? editable(num(inicial)) : "");
  const [escrito, setEscrito] = useState(texto.inicial ?? "");
  const valor = leerNumero(cifra, 2);
  const excede = valor !== null && maximo !== undefined && valor > maximo;
  const falta = valor !== null && maximo !== undefined && valor < maximo;
  const pide = texto.exige !== "si-falta" || falta;
  const obligatorio = texto.exige === "siempre" || (texto.exige === "si-falta" && falta);
  const enviar = (e: FormEvent) => {
    e.preventDefault();
    accion.mutate(() => onEnviar(String(valor), pide ? escrito.trim() : ""), { onSuccess: onCerrar });
  };
  return (
    <Ventana abierta onCerrar={onCerrar} titulo={titulo} subtitulo={subtitulo}>
      <form className="mat-form" onSubmit={enviar}>
        <Aviso error={accion.error} />
        <Campo label={label}><input className="pid-input" inputMode="decimal" value={cifra} onChange={e => setCifra(e.target.value)} /></Campo>
        {pide && <Campo label={texto.label}><input className="pid-input" maxLength={255} value={escrito} onChange={e => setEscrito(e.target.value)} /></Campo>}
        {excede && <p className="eje-error">El máximo es {fmt(maximo, 2)}.</p>}
        {nota && <p className="prg-note">{nota}</p>}
        <button type="submit" className="pid-btn blue" disabled={valor === null || valor < minimo || excede || (obligatorio && !escrito.trim()) || accion.isPending}>{boton}</button>
      </form>
    </Ventana>
  );
}

export function TablaDevoluciones({ devoluciones, conTrabajo, acciones }: {
  devoluciones: DevolucionTintas[];
  conTrabajo?: boolean;
  acciones: (devolucion: DevolucionTintas) => ReactNode;
}) {
  return (
    <div className="pid-scroll">
      <table className="pid-table prg-table" aria-label="Devoluciones de tintas">
        <thead><tr><th className="left">Devolución</th>{conTrabajo && <th className="left">Trabajo</th>}<th className="left">Artículo</th><th>Devuelto</th><th>Recibido</th><th className="left">Motivo</th><th className="left">Estado</th><th /></tr></thead>
        <tbody>
          {devoluciones.length === 0 && <tr><td colSpan={8} className="pid-empty">No hay devoluciones.</td></tr>}
          {devoluciones.map(d => (
            <tr key={d.id} className="pid-row">
              <td className="prg-prod"><b>{d.numero}</b>{persona(d.emitida_por, d.emitida_en)}</td>
              {conTrabajo && <td className="prg-prod"><b>{d.orden_produccion.numero}</b>{d.maquina}</td>}
              <td className="left">{d.articulo.nombre}</td>
              <td>{cantidad(d.cantidad, d.articulo)}</td>
              <td>{d.recibida === null ? "—" : cantidad(d.recibida, d.articulo)}</td>
              <td className="left">{[d.motivo, d.nota_cierre].filter(Boolean).join(" · ")}</td>
              <td className="left"><span className={`pid-badge ${TONO[d.estado]}`}>{d.estado_label}</span></td>
              <td><div className="prg-actions">{acciones(d)}</div></td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
