import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";

import { fmt, mensajeError } from "../programacion/programacion.model";
import { useAccionEjecucion } from "../ejecucion/ejecucion.hooks";
import { fechaHora } from "../ejecucion/ejecucion.model";
import type { Respuesta } from "../ejecucion/ejecucion.types";
import { liberacionApi } from "./liberacion.api";
import { TONO_ORDEN } from "./liberacion.model";
import type { LiberacionListado, OrdenLiberacion } from "./liberacion.types";

/** Campo de motivo obligatorio que se abre al pulsar un botón de rechazo. */
function Rechazo({ etiqueta, ocupado, onEnviar }: { etiqueta: string; ocupado: boolean; onEnviar: (motivo: string) => void }) {
  const [abierto, setAbierto] = useState(false);
  const [motivo, setMotivo] = useState("");
  if (!abierto) {
    return <button type="button" className="pid-btn" disabled={ocupado} onClick={() => setAbierto(true)}>{etiqueta}</button>;
  }
  const enviar = (e: FormEvent) => {
    e.preventDefault();
    onEnviar(motivo.trim());
  };
  return (
    <form className="eje-form" aria-label={etiqueta} onSubmit={enviar}>
      <div className="eje-campos">
        <label className="eje-campo"><span>Motivo del rechazo</span>
          <input className="pid-input" autoFocus value={motivo} onChange={e => setMotivo(e.target.value)} />
        </label>
      </div>
      <div className="prg-row">
        <button type="submit" className="pid-btn blue" disabled={ocupado || !motivo.trim()}>Confirmar rechazo</button>
        <button type="button" className="pid-btn" disabled={ocupado} onClick={() => setAbierto(false)}>Cancelar</button>
      </div>
    </form>
  );
}

function FormHomologar({ impreso, ocupado, onEnviar }: {
  impreso: boolean;
  ocupado: boolean;
  onEnviar: (numero: string, observaciones: string) => void;
}) {
  const [numero, setNumero] = useState("");
  const [observaciones, setObservaciones] = useState("");
  const enviar = (e: FormEvent) => {
    e.preventDefault();
    onEnviar(numero.trim(), observaciones.trim());
  };
  return (
    <form className="eje-form" aria-label="Homologar producto" onSubmit={enviar}>
      <div className="eje-campos">
        <label className="eje-campo"><span>N.º de homologación</span>
          <input className="pid-input" maxLength={50} value={numero} onChange={e => setNumero(e.target.value)} />
        </label>
        <label className="eje-campo"><span>Observaciones (opcional)</span>
          <input className="pid-input" value={observaciones} onChange={e => setObservaciones(e.target.value)} />
        </label>
      </div>
      <p>
        Vale para todas las órdenes de este producto y después su ficha ya no se puede editar.
        {impreso && " Es un producto impreso: comprueba antes que el arte definitivo esté cargado."}
      </p>
      <button type="submit" className="pid-btn blue" disabled={ocupado || !numero.trim()}>Homologar</button>
    </form>
  );
}

export function DetalleOrden({ orden: o, permisos }: { orden: OrdenLiberacion; permisos: LiberacionListado }) {
  const accion = useAccionEjecucion();
  const [mensaje, setMensaje] = useState<{ tipo: "ok" | "error"; texto: string } | null>(null);
  const id = o.orden_produccion.id;
  const { revision, homologacion } = o;
  const ocupado = accion.isPending;
  const unidad = o.producto?.unidad || "unid.";

  const ejecutar = (fn: () => Promise<Respuesta>) => {
    setMensaje(null);
    accion.mutate(fn, {
      onSuccess: r => setMensaje({ tipo: "ok", texto: r.mensaje }),
      onError: error => setMensaje({ tipo: "error", texto: mensajeError(error) }),
    });
  };

  return (
    <>
      <div className="prg-panel-head">
        <small>{o.pedido?.numero} · {o.pedido?.cliente}</small>
        <h2>{o.orden_produccion.numero}</h2>
        <p>
          {[o.producto?.nombre, o.producto?.medida, o.producto?.material?.toUpperCase()].filter(Boolean).join(" · ")}
          {" "}<span className={`pid-badge ${TONO_ORDEN[o.paso]}`}>{o.paso_label}</span>
        </p>
      </div>
      <div className="prg-info">
        <div><small>Cantidad de la OT</small><b>{fmt(o.objetivo, 2)} {unidad}{o.kg_objetivo && unidad !== "kg" ? ` · ${fmt(o.kg_objetivo)} kg` : ""}</b></div>
        <div><small>Entrega</small><b>{o.pedido?.fecha_entrega?.slice(0, 10) ?? "Sin fecha"}</b></div>
        <div><small>Ruta prevista</small><b>{o.ruta.join(" → ") || "Sin definir"}</b></div>
        <div><small>Lote</small><b>{o.lote || "—"}</b></div>
      </div>

      {mensaje && (
        <div className={`pid-banner ${mensaje.tipo}`} role={mensaje.tipo === "error" ? "alert" : "status"}>{mensaje.texto}</div>
      )}

      <article className={`eje-etapa${o.paso === "aceptar" || o.paso === "rechazada" ? " actual" : ""}`} aria-label="Aceptación comercial">
        <header>
          <h3>1. Aceptación comercial</h3>
          <span className={`pid-badge ${{ pendiente: "pendiente", aceptada: "finalizado", rechazada: "rechazado" }[revision.estado]}`}>
            {{ pendiente: "Pendiente", aceptada: "Aceptada", rechazada: "Rechazada" }[revision.estado]}
          </span>
        </header>
        {revision.estado !== "pendiente" && <p className="prg-note">{revision.usuario} · {fechaHora(revision.fecha)}</p>}
        {revision.observaciones && (
          <div className="pid-banner prg-banner-edit">
            {revision.estado === "pendiente" ? "Rechazada antes por: " : revision.estado === "rechazada" ? "Motivo: " : ""}{revision.observaciones}
          </div>
        )}
        {revision.estado === "pendiente" && (permisos.puede_aceptar ? (
          <div className="prg-row">
            <button type="button" className="pid-btn blue" disabled={ocupado} onClick={() => ejecutar(() => liberacionApi.revisar(id, "aceptar"))}>Aceptar orden</button>
            <Rechazo etiqueta="Rechazar orden" ocupado={ocupado} onEnviar={motivo => ejecutar(() => liberacionApi.revisar(id, "rechazar", motivo))} />
          </div>
        ) : <p className="prg-note">La acepta o rechaza el Ejecutivo Comercial.</p>)}
        {revision.estado === "rechazada" && (permisos.puede_reenviar ? (
          <div className="prg-row">
            <Link className="pid-btn" to="/produccion/ordenes-trabajo">Corregir parámetros</Link>
            <button type="button" className="pid-btn blue" disabled={ocupado} onClick={() => ejecutar(() => liberacionApi.reenviar(id))}>Reenviar a Comercial</button>
          </div>
        ) : <p className="prg-note">El Jefe de Producción debe corregirla y reenviarla.</p>)}
      </article>

      <article className={`eje-etapa${o.paso === "homologar" || o.paso === "no_homologado" ? " actual" : ""}`} aria-label="Homologación">
        <header>
          <h3>2. Homologación</h3>
          {homologacion && (
            <span className={`pid-badge ${{ pendiente: "pendiente", homologado: "finalizado", rechazado: "rechazado" }[homologacion.estado]}`}>
              {{ pendiente: "Pendiente", homologado: "Homologado", rechazado: "Rechazada" }[homologacion.estado]}
            </span>
          )}
        </header>
        {!homologacion ? (
          <div className="pid-banner prg-banner-edit">El detalle no tiene un producto de catálogo asociado: no se puede homologar.</div>
        ) : (
          <>
            <p className="prg-note">
              {homologacion.producto.codigo} · {homologacion.producto.nombre}
              {homologacion.numero && <> · N.º <b>{homologacion.numero}</b></>}
              {homologacion.usuario && <><br />{homologacion.usuario} · {fechaHora(homologacion.fecha)}</>}
            </p>
            {homologacion.observaciones && <div className="pid-banner prg-banner-edit">{homologacion.observaciones}</div>}
            {homologacion.estado !== "homologado" && (
              revision.estado !== "aceptada" ? <p className="prg-note">Se habilita cuando Comercial acepta la orden.</p>
              : !permisos.puede_homologar ? <p className="prg-note">La registra Almacenes.</p>
              : (
                <>
                  <FormHomologar
                    impreso={homologacion.impreso}
                    ocupado={ocupado}
                    onEnviar={(numero, observaciones) => ejecutar(() => liberacionApi.homologar(id, { decision: "homologar", numero, observaciones }))}
                  />
                  {homologacion.estado === "pendiente" && (
                    <div className="prg-row lib-rechazo">
                      <Rechazo etiqueta="Rechazar homologación" ocupado={ocupado} onEnviar={observaciones => ejecutar(() => liberacionApi.homologar(id, { decision: "rechazar", observaciones }))} />
                    </div>
                  )}
                </>
              )
            )}
          </>
        )}
      </article>

      {o.paso === "lista" && <p className="prg-note"><Link className="pid-link" to={`/produccion/ejecucion?id=${id}`}>Ir a Ejecución</Link></p>}

      {(o.ficha.length > 0 || o.observaciones) && (
        <details className="eje-registros" open>
          <summary>Ficha técnica</summary>
          <dl className="lib-ficha">
            {o.ficha.map(f => <div key={f.campo}><dt>{f.campo}</dt><dd>{f.valor}</dd></div>)}
            {o.observaciones && <div><dt>Observaciones de la OT</dt><dd>{o.observaciones}</dd></div>}
          </dl>
        </details>
      )}
    </>
  );
}
