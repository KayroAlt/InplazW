/** Hoja de Flexografía: pedir tintas y solventes a Almacenes, recibirlos y devolver el sobrante. */
import { useState, type FormEvent } from "react";
import { Plus } from "lucide-react";

import { leerNumero } from "../materiales/materiales.model";
import { Aviso, Campo, PedirMotivo } from "../materiales/partes";
import { fmt, num } from "../programacion/programacion.model";
import { FormCantidad, FormCantidades, TablaDevoluciones, TablaPedidos } from "./partes";
import { tintasApi, useAccionTintas, useTintasEtapa } from "./tintas.api";
import { cantidad, escritoAMano } from "./tintas.model";
import type { Articulo, CamaraAnotada, DevolucionTintas, EnArea, LineaNueva, PedidoTintas, PropuestaCamara, TipoArticulo } from "./tintas.types";
import "../materiales/materiales.css";
import "./tintas.css";

const MAX_CAMARAS = 6;

interface Fila {
  camara: number;
  color: string;
  tinta: string;
  kgTinta: string;
  solvente: string;
  kgSolvente: string;
}

const fila = (p: PropuestaCamara): Fila => ({
  camara: p.camara, color: p.color, tinta: p.tinta ?? "", kgTinta: "", solvente: p.solvente ?? "", kgSolvente: "",
});

function Selector({ label, tipo, articulos, valor, onChange }: {
  label: string;
  tipo: TipoArticulo;
  articulos: Articulo[];
  valor: string;
  onChange: (clave: string) => void;
}) {
  return (
    <Campo label={label}>
      <select className="pid-select" value={valor} onChange={e => onChange(e.target.value)}>
        <option value="">Elegir…</option>
        {articulos.filter(a => a.tipo === tipo).map(a => <option key={a.clave} value={a.clave}>{a.nombre} · hay {cantidad(a.saldo, a)}</option>)}
      </select>
    </Campo>
  );
}

function FormPedido({ etapa, propuesta, articulos, onListo }: {
  etapa: number;
  propuesta: PropuestaCamara[];
  articulos: Articulo[];
  onListo: () => void;
}) {
  const accion = useAccionTintas();
  const [filas, setFilas] = useState<Fila[]>(() =>
    (propuesta.length ? propuesta : [{ camara: 1, color: "", tinta: null, solvente: null }]).map(fila));
  const [observaciones, setObservaciones] = useState("");
  const [error, setError] = useState("");
  const libre = Array.from({ length: MAX_CAMARAS }, (_, i) => i + 1).find(n => !filas.some(f => f.camara === n));
  const poner = (camara: number, cambio: Partial<Fila>) => setFilas(filas.map(f => (f.camara === camara ? { ...f, ...cambio } : f)));

  const enviar = (e: FormEvent) => {
    e.preventDefault();
    const lineas: LineaNueva[] = [];
    for (const f of filas) {
      for (const [articulo, texto, nombre] of [[f.tinta, f.kgTinta, "la tinta"], [f.solvente, f.kgSolvente, "el solvente"]]) {
        if (!texto.trim()) continue;
        const kg = leerNumero(texto, 2);
        if (!articulo) return setError(`Elige ${nombre} de la cámara ${f.camara}.`);
        if (!kg) return setError(`Revisa la cantidad de la cámara ${f.camara}: hasta 2 decimales.`);
        lineas.push({ camara: f.camara, articulo, cantidad: String(kg) });
      }
    }
    if (!lineas.length) return setError("Escribe cuánto necesitas.");
    setError("");
    accion.mutate(() => tintasApi.pedir(etapa, lineas, observaciones.trim()), { onSuccess: onListo });
  };

  return (
    <form className="reg-form" aria-label="Pedir tintas y solventes" onSubmit={enviar}>
      {filas.map(f => (
        <fieldset key={f.camara} className="tin-camara">
          <legend>Cámara {f.camara}{f.color && ` · ${f.color}`}</legend>
          <Selector label="Tinta" tipo="tinta" articulos={articulos} valor={f.tinta} onChange={tinta => poner(f.camara, { tinta })} />
          <Campo label="Kg de tinta"><input className="pid-input" inputMode="decimal" autoComplete="off" value={f.kgTinta} onChange={e => poner(f.camara, { kgTinta: e.target.value })} /></Campo>
          <Selector label="Solvente" tipo="solvente" articulos={articulos} valor={f.solvente} onChange={solvente => poner(f.camara, { solvente })} />
          <Campo label="Kg de solvente"><input className="pid-input" inputMode="decimal" autoComplete="off" value={f.kgSolvente} onChange={e => poner(f.camara, { kgSolvente: e.target.value })} /></Campo>
        </fieldset>
      ))}
      <Campo label="Observaciones"><input className="pid-input" maxLength={255} value={observaciones} onChange={e => setObservaciones(e.target.value)} /></Campo>
      <div className="reg-pie">
        <button type="submit" className="pid-btn blue" disabled={accion.isPending}>Enviar pedido</button>
        {libre && <button type="button" className="pid-btn" onClick={() => setFilas([...filas, fila({ camara: libre, color: "", tinta: null, solvente: null })])}><Plus /> Cámara {libre}</button>}
        <span className="prg-note">Deja vacío lo que no necesites.</span>
      </div>
      {error && <p className="eje-error" role="alert">{error}</p>}
      <Aviso error={accion.error} />
    </form>
  );
}

type Abierto =
  | { tipo: "recibir" | "anular"; pedido: PedidoTintas }
  | { tipo: "devolver"; fila: EnArea }
  | { tipo: "anular-devolucion"; devolucion: DevolucionTintas };

export function TintasEtapa({ etapa, camaras = [] }: { etapa: number; camaras?: CamaraAnotada[] }) {
  const q = useTintasEtapa(etapa);
  const accion = useAccionTintas();
  const [pidiendo, setPidiendo] = useState(false);
  const [abierto, setAbierto] = useState<Abierto | null>(null);
  const d = q.data;
  if (!d) return q.error ? <Aviso error={q.error} /> : null;

  const cerrar = () => { setAbierto(null); accion.reset(); };
  const pide = d.puede_pedir && d.admite_pedidos;
  const enArea = d.en_area.filter(f => num(f.por_devolver) > 0);
  return (
    <section className="pid-card prg-card" aria-label="Tintas y solventes de Almacenes">
      <div className="prg-card-head">
        <h2>Tintas y solventes de Almacenes</h2>
        {pide && d.articulos.length > 0 && <button type="button" className={`pid-btn mini${pidiendo ? " sel" : " blue"}`} aria-expanded={pidiendo} onClick={() => setPidiendo(!pidiendo)}>Pedir a Almacenes</button>}
      </div>
      {pide && !d.articulos.length && <p className="pid-empty">Almacenes todavía no registró tintas ni solventes.</p>}
      {pide && pidiendo && <FormPedido etapa={etapa} propuesta={d.propuesta} articulos={d.articulos} onListo={() => setPidiendo(false)} />}
      {(d.articulos.length > 0 || d.pedidos.length > 0) && (
        <TablaPedidos pedidos={d.pedidos} vacio="Todavía no se pidió nada para este trabajo." acciones={p => d.puede_pedir && (
          <>
            {p.estado === "entregado" && <button type="button" className="pid-btn mini blue" aria-label={`Recibir ${p.numero}`} onClick={() => setAbierto({ tipo: "recibir", pedido: p })}>Recibir</button>}
            {p.estado === "pendiente" && <button type="button" className="pid-btn mini" aria-label={`Anular ${p.numero}`} onClick={() => setAbierto({ tipo: "anular", pedido: p })}>Anular</button>}
          </>
        )} />
      )}
      {enArea.length > 0 && (
        <>
          <h3 className="tin-titulo">Recibido en Flexografía</h3>
          <ul className="tin-sobrante">
            {enArea.map(f => (
              <li key={f.articulo.clave}>
                <span><b>{f.articulo.nombre}</b><small className="mat-nota">Recibido {fmt(f.recibida, 2)} · devuelto {fmt(f.devuelta, 2)} {f.articulo.unidad}</small></span>
                {d.puede_pedir && <button type="button" className="pid-btn mini" aria-label={`Devolver ${f.articulo.nombre}`} onClick={() => setAbierto({ tipo: "devolver", fila: f })}>Devolver</button>}
              </li>
            ))}
          </ul>
        </>
      )}
      {d.devoluciones.length > 0 && (
        <TablaDevoluciones devoluciones={d.devoluciones} acciones={x => d.puede_pedir && x.estado === "pendiente" && (
          <button type="button" className="pid-btn mini" aria-label={`Anular ${x.numero}`} onClick={() => setAbierto({ tipo: "anular-devolucion", devolucion: x })}>Anular</button>
        )} />
      )}

      {abierto?.tipo === "recibir" && (
        <FormCantidades pedido={abierto.pedido} titulo={`Recibir ${abierto.pedido.numero}`} boton="Confirmar recepción" campo="entregada"
          escrito={linea => escritoAMano(linea, d.pedidos, camaras)}
          onEnviar={(lineas, motivo, incluidas) => tintasApi.recibir(abierto.pedido.id, lineas, motivo, incluidas)} onCerrar={cerrar} />
      )}
      {abierto?.tipo === "devolver" && (
        <FormCantidad titulo={`Devolver ${abierto.fila.articulo.nombre}`} subtitulo={`Máximo ${cantidad(abierto.fila.por_devolver, abierto.fila.articulo)}`}
          label={`Cantidad (${abierto.fila.articulo.unidad})`} inicial={abierto.fila.sugerida} maximo={num(abierto.fila.por_devolver)}
          texto={{ label: "Motivo", exige: "siempre", inicial: "Sobrante del trabajo" }} boton="Enviar a Almacenes"
          nota={num(abierto.fila.sugerida) ? "Se propone el peso final anotado en la cámara." : "Si anotas el peso final en la cámara, se propone aquí."}
          onEnviar={(kg, motivo) => tintasApi.devolver(etapa, abierto.fila.articulo.clave, kg, motivo)} onCerrar={cerrar} />
      )}
      {abierto?.tipo === "anular" && (
        <PedirMotivo titulo={`Anular ${abierto.pedido.numero}`} detalle="Almacenes ya no lo verá por entregar." ocupado={accion.isPending} error={accion.error}
          onConfirmar={motivo => accion.mutate(() => tintasApi.anular(abierto.pedido.id, motivo), { onSuccess: cerrar })} onCerrar={cerrar} />
      )}
      {abierto?.tipo === "anular-devolucion" && (
        <PedirMotivo titulo={`Anular ${abierto.devolucion.numero}`} detalle={`${abierto.devolucion.articulo.nombre} se queda en Flexografía.`} ocupado={accion.isPending} error={accion.error}
          onConfirmar={motivo => accion.mutate(() => tintasApi.anularDevolucion(abierto.devolucion.id, motivo), { onSuccess: cerrar })} onCerrar={cerrar} />
      )}
    </section>
  );
}
