import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";

import { fmt, mensajeError, num } from "../../programacion/programacion.model";
import { Barra } from "../../registro/Barra";
import { mayuscula } from "../../registro/registro.model";
import { ejecucionApi } from "../ejecucion.api";
import { useAccionEjecucion, useIdEjecucion } from "../ejecucion.hooks";
import { leToca, nombreProducto, tareaDe, TONO_GRUPO } from "../ejecucion.model";
import type { IdEjecucionDetalle, OperacionDetalle, Respuesta } from "../ejecucion.types";
import { Datos } from "./Datos";
import { Etapa } from "./Etapa";
import { SelectMaquina } from "./SelectMaquina";

/** Por dónde va el ID: cada área de su ruta y, al final, Almacenes. */
function Camino({ id: d }: { id: IdEjecucionDetalle }) {
  const ultima = d.operaciones.at(-1);
  const aceptado = num(ultima?.wip.aceptado);
  const objetivo = num(d.kg_objetivo);
  const almacenes = d.paso === "completada" ? 100 : objetivo > 0 ? (aceptado / objetivo) * 100 : 0;
  const pasos = d.operaciones.length
    ? d.operaciones.map((o, i) => {
      const fase = d.fases?.[i];
      return { nombre: o.etapa, avance: fase?.avance, detalle: num(fase?.hecho_kg) > 0 ? `${fmt(fase!.hecho_kg, 0)} kg` : o.equipo.codigo, actual: o.id === d.operacion_actual };
    })
    : (d.ruta ?? []).map(nombre => ({ nombre, avance: 0, detalle: "Sin máquina", actual: false }));
  return (
    <ol className="eje-camino" aria-label="Recorrido">
      {[...pasos, { nombre: "Almacenes", avance: almacenes, detalle: aceptado > 0 ? `${fmt(aceptado, 0)} kg` : "Al final", actual: false }].map(p => (
        <li key={p.nombre} className={p.actual ? "actual" : undefined} aria-current={p.actual ? "step" : undefined}>
          <Barra avance={p.avance} /><b>{p.nombre}</b><small>{p.detalle}</small>
        </li>
      ))}
    </ol>
  );
}

/** Etapas con algo por hacer: primero la que manda el paso del ID. Dos pueden estar en marcha a la vez. */
function etapasPorHacer(d: IdEjecucionDetalle): OperacionDetalle[] {
  if (["crear_ruta", "aprobar", "completada"].includes(d.paso)) return [];
  const actual = (o: OperacionDetalle) => o.id === d.operacion_actual;
  return d.operaciones
    .filter(o => actual(o) || (o.paso !== null && o.paso !== "esperar") || o.wip.puede_entregar || (o.wip.a_almacenes && num(o.wip.en_transito) > 0))
    .sort((a, b) => Number(actual(b)) - Number(actual(a)));
}

/** Un ID: por dónde va, lo que toca ahora y, a pedido, el resto de los datos. */
export function DetalleId({ id, onVolver, onReporte }: { id: number; onVolver: () => void; onReporte: () => void }) {
  const q = useIdEjecucion(id);
  const accion = useAccionEjecucion();
  /** `antes`: a quién le tocaba al empezar la acción, para decir si ahora le toca a otro. */
  const [mensaje, setMensaje] = useState<{ tipo: "ok" | "error"; texto: string; antes?: string } | null>(null);
  const aviso = useRef<HTMLDivElement>(null);
  const d = q.data;

  // En el celular el botón queda más abajo que el aviso y no se vería.
  useEffect(() => { if (mensaje) aviso.current?.scrollIntoView?.({ block: "nearest" }); }, [mensaje]);

  const volver = <button type="button" className="reg-enlace reg-volver" onClick={onVolver}>‹ Todos los trabajos</button>;
  if (!d) {
    return (
      <div className="eje-detalle">
        {volver}
        {q.error
          ? <div className="pid-banner error" role="alert">{mensajeError(q.error)}</div>
          : <p className="pid-empty">Cargando…</p>}
      </div>
    );
  }

  const tarea = tareaDe(d);
  const listo = (texto: string) => setMensaje({ tipo: "ok", texto, antes: tarea.quien });
  /** Devuelve true si la acción se completó, para que el formulario se cierre. */
  const ejecutar = async (fn: () => Promise<Respuesta>) => {
    setMensaje(null);
    try {
      listo((await accion.mutateAsync(fn)).mensaje);
      return true;
    } catch (error) {
      setMensaje({ tipo: "error", texto: mensajeError(error) });
      return false;
    }
  };
  const ocupado = accion.isPending;
  const cambiarMaquina = (operacion: number, equipo: number) => void ejecutar(() => ejecucionApi.cambiarMaquina(operacion, equipo));
  const sinEmpezar = d.paso === "crear_ruta" || d.paso === "aprobar";

  return (
    <div className="eje-detalle">
      {volver}
      <section className="pid-card reg-tarjeta" aria-label="Trabajo">
        <div className="eje-reporte">
          <div>
            <p className="reg-nota">{[d.pedido?.cliente, d.pedido?.numero, d.kg_objetivo && `${fmt(d.kg_objetivo, 0)} kg`].filter(Boolean).join(" · ")}</p>
            <h2>{[d.orden_produccion.numero, nombreProducto(d.producto)].join(" · ")}</h2>
          </div>
          {d.operaciones.length > 0 && <button type="button" className="pid-btn" onClick={onReporte}>Reporte de producción</button>}
        </div>
        <Camino id={d} />
      </section>

      {mensaje && (
        <div ref={aviso} className={`pid-banner reg-aviso ${mensaje.tipo}`} role={mensaje.tipo === "error" ? "alert" : "status"}>
          {mensaje.texto}{mensaje.antes && mensaje.antes !== tarea.quien && tarea.grupo !== "terminado" && ` Ahora ${leToca(tarea)}.`}
        </div>
      )}

      {(sinEmpezar || d.paso === "completada") && (
        <section className="pid-card reg-tarjeta eje-ahora" aria-label="Lo que toca ahora">
          <div>
            <span className={`pid-badge ${TONO_GRUPO[tarea.grupo]}`}>{d.paso === "completada" ? tarea.quien : mayuscula(leToca(tarea))}</span>
            <h2>{tarea.titulo}</h2>
          </div>
          {d.paso === "completada" && <p>No queda nada por hacer.</p>}
          {d.paso === "crear_ruta" && (
            <>
              <p>Pasará por <b>{(d.ruta ?? []).join(" → ") || "una ruta sin definir"}</b>. Se pone la máquina del Plan semanal o, si no hay, la recomendada por viabilidad.</p>
              {d.puede_gestionar
                ? <button type="button" className="reg-boton verde" disabled={ocupado} onClick={() => void ejecutar(() => ejecucionApi.crearRuta(id))}>Crear ruta</button>
                : <p className="reg-nota">La crea el Jefe de Producción.</p>}
            </>
          )}
          {d.paso === "aprobar" && (d.puede_gestionar ? (
            <>
              <p>Mira si las máquinas están bien. Si una no va, cámbiala aquí.</p>
              {d.operaciones.map(o => <SelectMaquina key={o.id} operacion={o} ocupado={ocupado} onCambiar={cambiarMaquina} />)}
              <button type="button" className="reg-boton verde" disabled={ocupado} onClick={() => void ejecutar(() => ejecucionApi.aprobarRuta(id))}>Aprobar ruta</button>
            </>
          ) : <p className="reg-nota">La aprueba el Jefe de Producción.</p>)}
          {sinEmpezar && d.bloqueo && <p className="eje-atencion">Antes de iniciar también falta esto: {d.bloqueo} <Link className="pid-link" to={`/produccion/liberacion?id=${id}`}>Aceptar y homologar</Link></p>}
        </section>
      )}

      {etapasPorHacer(d).map(o => <Etapa key={o.id} id={d} operacion={o} ocupado={ocupado} ejecutar={ejecutar} onHecho={listo} />)}

      {d.operaciones.map(o => num(o.wip.por_procesar) < 0 && (
        <p key={o.id} className="eje-atencion">{o.etapa}: se registraron {fmt(-num(o.wip.por_procesar), 2)} kg más de los recibidos. Revisa los registros o las entregas.</p>
      ))}
      {d.operaciones.map(o => num(o.wip.por_aclarar) > 0 && (
        <p key={o.id} className="eje-atencion">Al recibir faltaron {fmt(o.wip.por_aclarar, 2)} kg por aclarar. <Link className="pid-link" to="/produccion/nepa">Aclarar en NEPA</Link></p>
      ))}
      {d.operaciones.flatMap(o => o.wip.de_paso.map(p => (
        <p key={`${o.id}-${p.area.id}-${p.sin_procesar}`} className="eje-atencion">
          {fmt(p.kg, 2)} kg de {o.etapa} están fuera de la ruta, en {p.area.nombre}: {p.motivo}. <Link className="pid-link" to="/produccion/wip">Ver en WIP</Link>
        </p>
      )))}
      {d.sin_kg_objetivo && <p className="eje-atencion">El producto no tiene peso: el avance de las etapas en kg se muestra como «—» hasta que se cargue.</p>}

      <Datos id={d} ocupado={ocupado} onMaquina={cambiarMaquina} />
    </div>
  );
}
