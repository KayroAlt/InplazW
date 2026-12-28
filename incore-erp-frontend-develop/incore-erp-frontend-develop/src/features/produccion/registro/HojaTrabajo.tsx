import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";

import { AvisoMezcla } from "../ejecucion/components/AvisoMezcla";
import { FormFinalizar, FormMerma } from "../ejecucion/components/Formularios";
import { ejecucionApi } from "../ejecucion/ejecucion.api";
import { useAccionEjecucion } from "../ejecucion/ejecucion.hooks";
import type { Respuesta } from "../ejecucion/ejecucion.types";
import { TintasEtapa } from "../tintas/TintasEtapa";
import { Ventana } from "../programacion/components/Reportes";
import { fmt, fmtPct, mensajeError, num } from "../programacion/programacion.model";
import { Campo, FormBobina, FormCorte, FormPieza, Texto } from "./Formularios";
import { Insumos } from "./Insumos";
import { registroApi, useHoja, type TipoRenglon } from "./registro.api";
import { fecha, hora } from "./registro.model";
import type { AreaRegistro } from "./registro.types";
import { TablaBobinas, TablaCortes, TablaPiezas, Totales } from "./Tablas";

function FormMotivo({ boton, ocupado, onEnviar }: { boton: string; ocupado: boolean; onEnviar: (motivo: string) => void }) {
  const [motivo, setMotivo] = useState("");
  const enviar = (e: FormEvent) => { e.preventDefault(); onEnviar(motivo.trim()); };
  return (
    <form className="reg-form" aria-label={boton} onSubmit={enviar}>
      <Texto label="Motivo" foco max={300} valor={motivo} onChange={setMotivo} />
      <div className="reg-pie"><button type="submit" className="pid-btn blue" disabled={ocupado || !motivo.trim()}>{boton}</button></div>
    </form>
  );
}

type Panel = "scrap" | "detener" | "finalizar";

/** Hoja de trabajo de una etapa: qué hay que hacer, los renglones registrados y el pie con los totales. */
export function HojaTrabajo({ etapa, area }: { etapa: number; area: AreaRegistro }) {
  const q = useHoja(etapa);
  const accion = useAccionEjecucion();
  const [mensaje, setMensaje] = useState<{ tipo: "ok" | "error"; texto: string } | null>(null);
  const [panel, setPanel] = useState<Panel | null>(null);
  const [anular, setAnular] = useState<{ tipo: TipoRenglon; id: number; nombre: string } | null>(null);
  // Cambia al guardar para dejar el formulario limpio con las sugerencias nuevas.
  const [version, setVersion] = useState({ pieza: 0, bobina: 0, corte: 0 });
  const h = q.data;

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
  const enPanel = async (fn: () => Promise<Respuesta>) => { if (await ejecutar(fn)) setPanel(null); };
  const guardar = async (tipo: keyof typeof version, fn: () => Promise<Respuesta>) => {
    if (await ejecutar(fn)) setVersion(v => ({ ...v, [tipo]: v[tipo] + 1 }));
  };

  if (!h) {
    return q.error
      ? <div className="pid-banner error" role="alert">{mensajeError(q.error)}</div>
      : <p className="pid-empty">Cargando hoja…</p>;
  }

  const o = h.operacion;
  const ocupado = accion.isPending;
  const enProceso = o.estado === "en_proceso";
  const registra = enProceso && h.puede_ejecutar && !o.detenida;
  const unidad = h.producto?.unidad || "unid.";
  const datos: Array<[string, string]> = [
    ["Máquina", o.equipo.codigo],
    ["Material", h.instrucciones.some(i => i.label === "Material") ? "" : h.producto?.material?.toUpperCase() ?? ""],
    ["Medida", h.producto?.medida ?? ""],
    ["Objetivo", `${fmt(h.objetivo, 0)} ${unidad}${h.kg_objetivo && unidad !== "kg" ? ` · ${fmt(h.kg_objetivo)} kg` : ""}`],
    ["Ingreso", o.wip.recibido === null ? "" : `${fmt(o.wip.recibido, 2)} kg`],
    ["Mezcla sin usar", o.mezcla?.disponible ? `${fmt(o.mezcla.disponible, 2)} kg` : ""],
    ["Avance", fmtPct(h.fase?.avance ?? null)],
    ...h.instrucciones.map(i => [i.label, i.valor] as [string, string]),
  ];
  const alternar = (p: Panel) => setPanel(panel === p ? null : p);

  return (
    <div className="reg-hoja">
      <section className="pid-card prg-card" aria-label="Datos del trabajo">
        <div className="prg-card-head">
          <div>
            <h2>{h.orden_produccion.numero} · {h.producto?.nombre ?? "Producto"}</h2>
            <p className="prg-note">{[h.pedido?.numero, h.pedido?.cliente].filter(Boolean).join(" · ")}</p>
          </div>
          {enProceso && h.puede_ejecutar && (
            <div className="prg-row">
              {o.detenida
                ? <button type="button" className="pid-btn mini blue" disabled={ocupado} onClick={() => void ejecutar(() => registroApi.reanudar(etapa))}>Reanudar máquina</button>
                : <button type="button" className={`pid-btn mini${panel === "detener" ? " sel" : ""}`} aria-expanded={panel === "detener"} onClick={() => alternar("detener")}>Detener máquina</button>}
              <button type="button" className={`pid-btn mini${panel === "scrap" ? " sel" : ""}`} aria-expanded={panel === "scrap"} onClick={() => alternar("scrap")}>Scrap aparte</button>
              <button type="button" className={`pid-btn mini${panel === "finalizar" ? " sel" : ""}`} aria-expanded={panel === "finalizar"} disabled={!o.registros || o.detenida} onClick={() => alternar("finalizar")}>Finalizar</button>
            </div>
          )}
        </div>
        <dl className="reg-datos">{datos.filter(([, v]) => v).map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}</dl>

        {mensaje && <div className={`pid-banner ${mensaje.tipo}`} role={mensaje.tipo === "error" ? "alert" : "status"}>{mensaje.texto}</div>}
        {!h.ruta_aprobada && <div className="pid-banner prg-banner-edit">El Jefe de Producción todavía no aprobó la ruta.</div>}
        {h.bloqueo && <div className="pid-banner prg-banner-edit">Todavía no se puede iniciar. {h.bloqueo} <Link className="pid-link" to={`/produccion/liberacion?id=${h.orden_produccion.id}`}>Aceptar y homologar</Link></div>}
        {(o.paso === "recibir" || o.paso === "esperar") && (
          <div className="pid-banner prg-banner-edit">
            {o.paso === "recibir" ? `Hay ${fmt(o.wip.por_recibir, 2)} kg en tránsito: confírmalos para empezar. ` : "Todavía no llegó material del área anterior. "}
            <Link className="pid-link" to="/produccion/wip">Ir a WIP</Link>
          </div>
        )}
        {o.detenida && <div className="pid-banner prg-banner-edit">Máquina detenida desde las {hora(h.paradas.find(p => !p.fin)?.inicio ?? null)}: {h.paradas.find(p => !p.fin)?.motivo}</div>}
        {o.estado === "completada" && <div className="pid-banner">Etapa terminada. <Link className="pid-link" to={`/produccion/ejecucion?id=${h.orden_produccion.id}`}>Calidad y entregas</Link></div>}
        {o.maquina_programada && o.estado !== "completada" && (
          <div className="pid-banner prg-banner-edit">El cronograma lo tiene en {o.maquina_programada.codigo}. Puedes trabajarlo en {o.equipo.codigo}, y lo que hagas también cuenta en Trabajos del día.</div>
        )}
        {o.estado === "pendiente" && h.ruta_aprobada && h.puede_gestionar && o.alternativas.length > 1 && (
          <Campo label="Máquina en la que se trabajará">
            <select className="pid-select reg-maquina" value={o.equipo.id} disabled={ocupado} onChange={e => { const equipo = Number(e.target.value); void ejecutar(() => ejecucionApi.cambiarMaquina(etapa, equipo)); }}>
              {o.alternativas.map(a => <option key={a.id} value={a.id}>{a.codigo}{a.recomendada ? " (recomendada)" : ""}</option>)}
            </select>
          </Campo>
        )}
        {o.paso === "iniciar" && h.ruta_aprobada && <AvisoMezcla mezcla={o.mezcla} />}
        {o.paso === "iniciar" && h.ruta_aprobada && h.puede_ejecutar && (
          <button type="button" className="pid-btn blue" disabled={ocupado || h.bloqueo !== null || Boolean(o.mezcla?.impide_iniciar)} onClick={() => void ejecutar(() => ejecucionApi.iniciar(etapa))}>Iniciar {o.etapa}</button>
        )}
        {!h.puede_ejecutar && <p className="prg-note">Solo un Operador de Producción puede registrar.</p>}

        {enProceso && panel === "detener" && !o.detenida && <FormMotivo boton="Confirmar parada" ocupado={ocupado} onEnviar={motivo => void enPanel(() => registroApi.detener(etapa, motivo))} />}
        {enProceso && panel === "scrap" && <FormMerma ocupado={ocupado} onEnviar={d => void enPanel(() => ejecucionApi.registrarMerma(etapa, d))} />}
        {enProceso && panel === "finalizar" && (
          <FormFinalizar etapa={o.etapa} pendienteKg={num(h.fase?.pendiente_kg)} incompleta={(h.fase?.avance ?? 100) < 100} ocupado={ocupado} onEnviar={motivo => void enPanel(() => ejecucionApi.finalizar(etapa, motivo))} />
        )}
      </section>

      {area === "flexografia" && <TintasEtapa key={etapa} etapa={etapa} />}
      {area === "flexografia" && (
        <Insumos insumos={h.insumos} editable={enProceso && h.puede_ejecutar} ocupado={ocupado} onGuardar={d => ejecutar(() => registroApi.insumo(etapa, d))} />
      )}

      {area === "confeccion" && (
        <section className="pid-card prg-card" aria-label="Bobinas que entran">
          <div className="prg-card-head"><h2>Bobinas que entran</h2></div>
          {registra && <FormBobina key={version.bobina} hoja={h} ocupado={ocupado} onEnviar={d => void guardar("bobina", () => registroApi.bobina(etapa, d))} />}
          <TablaBobinas hoja={h} onAnular={enProceso && h.puede_ejecutar ? b => setAnular({ tipo: "bobinas", id: b.id, nombre: `Bobina ${b.bobina}` }) : null} />
        </section>
      )}

      <section className="pid-card prg-card" aria-label="Producción">
        <div className="prg-card-head"><h2>{area === "confeccion" ? "Paquetes que salen" : area === "flexografia" ? "Bobinas impresas" : area === "refilado" ? "Cortes a medida" : "Bobinas"}</h2></div>
        {area === "refilado" ? (
          <>
            {registra && <FormCorte key={version.corte} hoja={h} ocupado={ocupado} onEnviar={d => void guardar("corte", () => registroApi.corte(etapa, d))} />}
            <TablaCortes hoja={h} onAnular={enProceso && h.puede_ejecutar ? c => setAnular({ tipo: "cortes", id: c.id, nombre: `Corte de la bobina ${c.bobina} · ${fmt(c.peso, 2)} kg` }) : null} />
          </>
        ) : (
          <>
            {registra && <FormPieza key={version.pieza} area={area} hoja={h} ocupado={ocupado} onEnviar={d => void guardar("pieza", () => registroApi.pieza(etapa, d))} />}
            <TablaPiezas area={area} hoja={h} onAnular={enProceso && h.puede_ejecutar ? p => setAnular({ tipo: "piezas", id: p.id, nombre: `${area === "confeccion" ? "Paquete" : "Bobina"} ${p.numero} · ${fmt(p.peso_neto, 2)} kg` }) : null} />
          </>
        )}
        <Totales area={area} totales={h.totales} />
        {num(h.totales.kg_neto) < num(o.kg_producidos) && (
          <p className="prg-note">Además hay {fmt(num(o.kg_producidos) - num(h.totales.kg_neto), 2)} kg registrados desde <Link className="pid-link" to={`/produccion/ejecucion?id=${h.orden_produccion.id}`}>Ejecución</Link>.</p>
        )}
        {h.paradas.length > 0 && (
          <details className="eje-registros">
            <summary>Paradas ({h.paradas.length})</summary>
            <ul className="reg-paradas">{h.paradas.map(p => <li key={p.id}>{fecha(p.inicio)} {hora(p.inicio)}{p.fin ? ` a ${hora(p.fin)} (${p.minutos} min)` : " · sigue detenida"}: {p.motivo}</li>)}</ul>
          </details>
        )}
      </section>

      {anular && (
        <Ventana abierta onCerrar={() => setAnular(null)} titulo="Anular registro" subtitulo={anular.nombre}>
          <p className="prg-note">Deja de contar en la producción, junto con su scrap. El renglón queda tachado con el motivo.</p>
          <FormMotivo boton="Confirmar anulación" ocupado={ocupado} onEnviar={async motivo => {
            await ejecutar(() => registroApi.anular(etapa, anular.tipo, anular.id, motivo));
            setAnular(null);
          }} />
        </Ventana>
      )}
    </div>
  );
}
