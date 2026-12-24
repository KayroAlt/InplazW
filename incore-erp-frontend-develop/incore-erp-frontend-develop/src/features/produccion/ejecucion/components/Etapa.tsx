import { useState } from "react";
import { Link } from "react-router-dom";

import { fmt, fmtPct, num } from "../../programacion/programacion.model";
import type { FaseKg } from "../../programacion/programacion.types";
import { ejecucionApi } from "../ejecucion.api";
import { fechaHora } from "../ejecucion.model";
import type { OperacionDetalle, Respuesta } from "../ejecucion.types";
import { VentanaEntregar } from "../../wip/Ventanas";
import { AvisoMezcla } from "./AvisoMezcla";
import { FormCalidad, FormFinalizar, FormMerma, FormProduccion, FormReabrir } from "./Formularios";

const ESTADO = { pendiente: "Pendiente", en_proceso: "En proceso", completada: "Terminada" } as const;
const TONO = { pendiente: "neutral", en_proceso: "en_curso", completada: "finalizado" } as const;
const CALIDAD = { aprobado: "aprobada", observado: "observada", rechazado: "rechazada" } as const;

export function Etapa({ operacion: o, fase, actual, activa, orden, bloqueada, gestiona, ejecuta, ocupado, ejecutar, onHecho }: {
  operacion: OperacionDetalle;
  fase?: FaseKg;
  actual: boolean;
  /** La ruta está aprobada y el ID no terminó. */
  activa: boolean;
  orden: { id: number; numero: string };
  bloqueada: boolean;
  gestiona: boolean;
  ejecuta: boolean;
  ocupado: boolean;
  ejecutar: (fn: () => Promise<Respuesta>) => Promise<boolean>;
  onHecho: (mensaje: string) => void;
}) {
  const [form, setForm] = useState<"produccion" | "merma" | "finalizar" | null>(null);
  const [entregando, setEntregando] = useState(false);
  // Dos etapas pueden estar en marcha a la vez: cada una muestra su propio paso.
  const paso = activa ? o.paso : null;
  const cerrar = () => setForm(null);
  const enviar = async (fn: () => Promise<Respuesta>) => {
    if (await ejecutar(fn)) cerrar();
  };
  const eligeMaquina = o.estado === "pendiente" && gestiona && o.alternativas.length > 1;
  const programadaViable = o.alternativas.some(a => a.id === o.maquina_programada?.id);
  const hecho = [
    o.kg_producidos !== null && `${fmt(o.kg_producidos)} kg`,
    o.unidades_producidas && `${fmt(o.unidades_producidas, 0)} unid.`,
  ].filter(Boolean).join(" · ") || "—";
  const pendienteKg = num(fase?.pendiente_kg);

  return (
    <article className={`eje-etapa${actual ? " actual" : ""}`} aria-label={`Etapa ${o.etapa}`}>
      <header>
        <h3>{o.numero}. {o.etapa}</h3>
        <span className={`pid-badge ${TONO[o.estado]}`}>{ESTADO[o.estado]}</span>
        {o.calidad_final && (
          <span className={`pid-badge ${o.calidad_final.resultado === "aprobado" ? "finalizado" : "pendiente"}`}>
            Calidad {CALIDAD[o.calidad_final.resultado]}
          </span>
        )}
      </header>

      <div className="eje-datos">
        <span className={eligeMaquina ? "eje-maquina" : undefined}><small>Máquina</small>
          {eligeMaquina ? (
            <select
              className="pid-select prg-input-sm"
              aria-label={`Máquina de ${o.etapa}`}
              value={o.equipo.id}
              disabled={ocupado}
              onChange={e => { const equipo = Number(e.target.value); void ejecutar(() => ejecucionApi.cambiarMaquina(o.id, equipo)); }}
            >
              {o.alternativas.map(a => <option key={a.id} value={a.id}>{a.codigo}{a.recomendada ? " (recomendada)" : ""}</option>)}
            </select>
          ) : <b>{o.equipo.codigo}</b>}
        </span>
        <span><small>Hecho</small><b>{hecho}</b></span>
        <span><small>Merma</small><b>{fmt(o.kg_merma)} kg</b></span>
        {o.wip.recibido !== null && <span><small>Recibido</small><b>{fmt(o.wip.recibido)} kg</b></span>}
        {o.mezcla?.disponible && <span><small>Mezcla sin usar</small><b>{fmt(o.mezcla.disponible)} kg</b></span>}
        <span><small>Entregado</small><b>{fmt(o.wip.entregado)} kg</b></span>
        <span><small>Avance</small><b>{fmtPct(fase?.avance ?? null)}</b></span>
      </div>

      {o.maquina_programada && o.estado !== "completada" && (
        <div className="pid-banner prg-banner-edit">
          El cronograma publicado lo tiene en {o.maquina_programada.codigo}. Lo que se haga en {o.equipo.codigo} también cuenta en la cola.
          {o.estado === "pendiente" && gestiona && (programadaViable
            ? ` Puedes elegir ${o.maquina_programada.codigo} en «Máquina».`
            : ` ${o.maquina_programada.codigo} no figura como viable para este producto: reprograma el ID o revisa su viabilidad.`)}
        </div>
      )}
      {o.calidad_final && o.calidad_final.resultado !== "aprobado" && (
        <div className="pid-banner error">
          Calidad {CALIDAD[o.calidad_final.resultado]} por {o.calidad_final.usuario}: {o.calidad_final.observaciones}
        </div>
      )}

      {o.reaperturas.map(r => (
        <div key={r.id} className="pid-banner prg-banner-edit">
          Reabierta por {r.usuario} el {fechaHora(r.fecha)}: {r.motivo}. Rechazo de Calidad: {r.rechazo || "sin detalle"}
        </div>
      ))}

      {o.motivo_cierre && <p className="prg-note">Motivo al finalizar: {o.motivo_cierre}</p>}
      {num(o.wip.por_procesar) < 0 && (
        <div className="pid-banner prg-banner-edit">Se registraron {fmt(-num(o.wip.por_procesar), 2)} kg más de los recibidos. Revisa los registros o las entregas.</div>
      )}
      {(paso === "recibir" || paso === "esperar") && (
        <p className="prg-note">
          {paso === "recibir" ? `Tiene ${fmt(o.wip.por_recibir, 2)} kg en tránsito. ` : "Podrá empezar cuando reciba material de la etapa anterior. "}
          {paso === "recibir" && <Link className="pid-link" to="/produccion/wip">Recibir en WIP</Link>}
        </p>
      )}
      {activa && o.wip.a_almacenes && num(o.wip.en_transito) > 0 && (
        <p className="prg-note">{fmt(o.wip.en_transito, 2)} kg esperan a Almacenes. <Link className="pid-link" to="/produccion/nepa">Recibir</Link></p>
      )}
      {o.wip.de_paso.map(p => (
        <p key={`${p.area.id}-${p.sin_procesar}`} className="prg-note">
          {fmt(p.kg, 2)} kg fuera de la ruta, en {p.area.nombre}: {p.motivo}. <Link className="pid-link" to="/produccion/wip">Ver en WIP</Link>
        </p>
      ))}
      {activa && ejecuta && o.wip.puede_entregar && (
        <div className="prg-row">
          <button type="button" className="pid-btn mini blue" disabled={ocupado} onClick={() => setEntregando(true)}>Entregar a {o.wip.destino}</button>
          <span className="prg-note">{o.wip.por_entregar === null ? "Se pesa al entregar" : `${fmt(o.wip.por_entregar, 2)} kg listos`}</span>
        </div>
      )}
      {entregando && (
        <VentanaEntregar
          listo={{ operacion: o.id, orden_produccion: orden, origen: o.etapa, destino: o.wip.destino, kg: o.wip.por_entregar, requiere_visto_bueno: o.wip.requiere_visto_bueno }}
          onCerrar={() => setEntregando(false)}
          onHecho={onHecho}
        />
      )}

      {paso === "iniciar" && <AvisoMezcla mezcla={o.mezcla} />}
      {paso === "iniciar" && (ejecuta
        ? <button type="button" className="pid-btn blue" disabled={ocupado || bloqueada || Boolean(o.mezcla?.impide_iniciar)} onClick={() => void ejecutar(() => ejecucionApi.iniciar(o.id))}>Iniciar {o.etapa}</button>
        : <p className="prg-note">La inicia un Operador de Producción.</p>)}

      {paso === "producir" && (ejecuta ? (
        <>
          <div className="prg-row">
            <button type="button" className={`pid-btn mini${form === "produccion" ? " sel" : ""}`} aria-expanded={form === "produccion"} onClick={() => setForm(form === "produccion" ? null : "produccion")}>Registrar producción</button>
            <button type="button" className={`pid-btn mini${form === "merma" ? " sel" : ""}`} aria-expanded={form === "merma"} onClick={() => setForm(form === "merma" ? null : "merma")}>Registrar merma</button>
            <button type="button" className={`pid-btn mini${form === "finalizar" ? " sel" : ""}`} aria-expanded={form === "finalizar"} disabled={!o.registros} title={o.registros ? undefined : "Registra producción antes de finalizar"} onClick={() => setForm(form === "finalizar" ? null : "finalizar")}>Finalizar etapa</button>
          </div>
          {form === "produccion" && <FormProduccion operacion={o} ocupado={ocupado} onEnviar={datos => void enviar(() => ejecucionApi.registrarProduccion(o.id, datos))} />}
          {form === "merma" && <FormMerma ocupado={ocupado} onEnviar={datos => void enviar(() => ejecucionApi.registrarMerma(o.id, datos))} />}
          {form === "finalizar" && (
            <FormFinalizar etapa={o.etapa} pendienteKg={pendienteKg} incompleta={(fase?.avance ?? 100) < 100} ocupado={ocupado} onEnviar={motivo => void enviar(() => ejecucionApi.finalizar(o.id, motivo))} />
          )}
        </>
      ) : <p className="prg-note">La registra un Operador de Producción.</p>)}

      {paso === "calidad" && (gestiona
        ? (
          <>
            {o.calidad_final?.resultado === "rechazado" && (
              <FormReabrir etapa={o.etapa} ocupado={ocupado} onEnviar={motivo => void ejecutar(() => ejecucionApi.reabrir(o.id, motivo))} />
            )}
            <FormCalidad ocupado={ocupado} onEnviar={datos => void ejecutar(() => ejecucionApi.calidadFinal(o.id, datos))} />
          </>
        )
        : <p className="prg-note">Pendiente de la calidad final del Jefe de Producción.</p>)}

      {(o.resultados.length > 0 || o.mermas.length > 0) && (
        <details className="eje-registros">
          <summary>Registros ({o.resultados.length + o.mermas.length})</summary>
          <table className="pid-table" aria-label={`Registros de ${o.etapa}`}>
            <thead><tr><th className="left">Fecha</th><th className="left">Lote / tipo</th><th>Cantidad</th><th>Peso kg</th></tr></thead>
            <tbody>
              {o.resultados.map(r => (
                <tr key={`r${r.id}`} title={r.observaciones || undefined}>
                  <td className="left">{fechaHora(r.fecha)}</td>
                  <td className="left">{r.lote}{r.bobinas ? ` · ${r.bobinas} bobina(s)` : ""}</td>
                  <td>{fmt(r.cantidad, 2)} {r.unidad}</td>
                  <td>{fmt(r.peso_kg ?? (r.unidad === "kg" ? r.cantidad : null), 2)}</td>
                </tr>
              ))}
              {o.mermas.map(m => (
                <tr key={`m${m.id}`} title={m.observaciones || undefined}>
                  <td className="left">{fechaHora(m.fecha)}</td>
                  <td className="left">Merma · {m.clasificacion}</td>
                  <td>{fmt(m.cantidad, 2)} {m.unidad}</td>
                  <td>{m.unidad === "kg" ? fmt(m.cantidad, 2) : "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </details>
      )}
    </article>
  );
}
