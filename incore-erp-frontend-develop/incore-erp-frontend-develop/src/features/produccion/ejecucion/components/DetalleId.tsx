import { Link } from "react-router-dom";
import { useState } from "react";

import { fmt, fmtPct, mensajeError } from "../../programacion/programacion.model";
import { ejecucionApi } from "../ejecucion.api";
import { useAccionEjecucion, useIdEjecucion } from "../ejecucion.hooks";
import { TONO_PASO } from "../ejecucion.model";
import type { Respuesta } from "../ejecucion.types";
import { Etapa } from "./Etapa";

/** Ruta de un ID: crearla, aprobarla y trabajar cada etapa. */
export function DetalleId({ id }: { id: number }) {
  const q = useIdEjecucion(id);
  const accion = useAccionEjecucion();
  const [mensaje, setMensaje] = useState<{ tipo: "ok" | "error"; texto: string } | null>(null);
  const d = q.data;

  /** Devuelve true si la acción se completó, para que el formulario se limpie. */
  const ejecutar = async (fn: () => Promise<Respuesta>) => {
    setMensaje(null);
    try {
      const r = await accion.mutateAsync(fn);
      setMensaje({ tipo: "ok", texto: r.mensaje });
      return true;
    } catch (error) {
      setMensaje({ tipo: "error", texto: mensajeError(error) });
      return false;
    }
  };

  if (!d) {
    return q.error
      ? <div className="pid-banner error" role="alert">{mensajeError(q.error)}</div>
      : <p className="pid-empty">Cargando…</p>;
  }

  const ocupado = accion.isPending;
  const unidad = d.producto?.unidad || "unid.";
  return (
    <>
      <div className="prg-panel-head">
        <small>{d.pedido?.numero} · {d.pedido?.cliente}</small>
        <h2>{d.orden_produccion.numero}</h2>
        <p>
          {[d.producto?.nombre, d.producto?.medida, d.producto?.material?.toUpperCase()].filter(Boolean).join(" · ")}
          {" "}<span className={`pid-badge ${TONO_PASO[d.paso]}`}>{d.paso_label}</span>
        </p>
      </div>
      <div className="prg-info">
        <div><small>Objetivo</small><b>{fmt(d.objetivo, 2)} {unidad}{d.kg_objetivo && unidad !== "kg" ? ` · ${fmt(d.kg_objetivo)} kg` : ""}</b></div>
        <div><small>Avance del ID</small><b>{fmtPct(d.avance_id)}</b></div>
      </div>

      {mensaje && (
        <div className={`pid-banner ${mensaje.tipo}`} role={mensaje.tipo === "error" ? "alert" : "status"}>{mensaje.texto}</div>
      )}
      {d.bloqueo && <div className="pid-banner prg-banner-edit">Todavía no se puede iniciar. {d.bloqueo} <Link className="pid-link" to={`/produccion/liberacion?id=${id}`}>Aceptar y homologar</Link></div>}
      {d.sin_kg_objetivo && (
        <div className="pid-banner">El producto no tiene peso: el avance de las etapas en kg se muestra como «—» hasta que se cargue.</div>
      )}

      {d.paso === "crear_ruta" && (
        <div className="eje-paso">
          <p>Ruta prevista: <b>{(d.ruta ?? []).join(" → ") || "sin definir"}</b>. Se asigna la máquina del cronograma publicado o, si no hay, la recomendada por viabilidad.</p>
          {d.puede_gestionar
            ? <button type="button" className="pid-btn blue" disabled={ocupado} onClick={() => void ejecutar(() => ejecucionApi.crearRuta(id))}>Crear ruta</button>
            : <p className="prg-note">La crea el Jefe de Producción.</p>}
        </div>
      )}
      {d.paso === "aprobar" && (
        <div className="eje-paso">
          <p>Revisa las máquinas de cada etapa antes de aprobar la ruta.</p>
          {d.puede_gestionar
            ? <button type="button" className="pid-btn blue" disabled={ocupado} onClick={() => void ejecutar(() => ejecucionApi.aprobarRuta(id))}>Aprobar ruta</button>
            : <p className="prg-note">La aprueba el Jefe de Producción.</p>}
        </div>
      )}

      {d.operaciones.map((o, i) => (
        <Etapa
          key={o.id}
          operacion={o}
          fase={d.fases?.[i]}
          actual={o.id === d.operacion_actual}
          activa={!["crear_ruta", "aprobar", "completada"].includes(d.paso)}
          orden={d.orden_produccion}
          bloqueada={d.bloqueo !== null}
          gestiona={d.puede_gestionar}
          ejecuta={d.puede_ejecutar}
          ocupado={ocupado}
          ejecutar={ejecutar}
          onHecho={texto => setMensaje({ tipo: "ok", texto })}
        />
      ))}
      {d.pedido && <p className="prg-note"><Link className="pid-link" to={`/produccion/pedidos-ids/${d.pedido.id}`}>Ver el pedido</Link> · <Link className="pid-link" to={`/produccion/wip?vista=kardex&id=${id}`}>Kardex del ID</Link></p>}
    </>
  );
}
