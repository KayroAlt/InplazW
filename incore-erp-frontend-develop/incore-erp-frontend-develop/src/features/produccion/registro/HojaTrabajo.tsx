import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";

import { FormMerma } from "../ejecucion/components/Formularios";
import { ejecucionApi } from "../ejecucion/ejecucion.api";
import { useAccionEjecucion } from "../ejecucion/ejecucion.hooks";
import { nombreProducto } from "../ejecucion/ejecucion.model";
import type { Respuesta } from "../ejecucion/ejecucion.types";
import { Ventana } from "../programacion/components/Reportes";
import { fmt, mensajeError, num } from "../programacion/programacion.model";
import { BobinasUsadas, CortesAnotados, DesperdiciosAparte, PiezasAnotadas, Totales } from "./Anotado";
import { Barra } from "./Barra";
import { borrarBorrador, useBorrador } from "./borrador";
import { FormBobina, FormCorte, FormPieza } from "./Formularios";
import { KilosDeMas } from "./KilosDeMas";
import { Motivos } from "./Motivos";
import { ParaIniciar } from "./ParaIniciar";
import { registroApi, useHoja, type TipoRenglon } from "./registro.api";
import { DESPERDICIO, fecha, hora, mayuscula, MOTIVOS_ANULAR, MOTIVOS_PARADA, MOTIVOS_TERMINAR, nombrePieza } from "./registro.model";
import type { AreaRegistro, Hoja } from "./registro.types";
import { SeccionTintas } from "./SeccionTintas";

type Panel = "scrap" | "detener" | "finalizar" | "sobrante";
interface Mensaje {
  tipo: "ok" | "error";
  texto: string;
  /** Renglón recién guardado: con la hoja al día se nombra con su número real. */
  guardado?: { tipo: TipoRenglon; id: number };
}

const ultimo = (filas: Array<{ id: number }>) => Math.max(0, ...filas.map(f => f.id));

/** Al abrirse más abajo de lo que se ve, lleva la pantalla hasta ahí. */
const mostrar = (el: HTMLElement | null) => el?.scrollIntoView?.({ block: "nearest" });

function textoDe(m: Mensaje, area: AreaRegistro, h: Hoja): string {
  const pieza = m.guardado?.tipo === "piezas" && h.piezas.find(p => p.id === m.guardado!.id);
  if (pieza) return `${nombrePieza(area, pieza)}: ${fmt(pieza.peso_neto, 2)} kg guardados.`;
  const corte = m.guardado?.tipo === "cortes" && h.cortes.find(c => c.id === m.guardado!.id);
  if (corte) return `Corte de la bobina ${corte.bobina} guardado. ${mayuscula(DESPERDICIO)}: ${fmt(corte.scrap_kg ?? 0, 2)} kg.`;
  return m.texto;
}

/** Datos del trabajo: cuánto va y cuánto falta; el resto, a pedido. */
function Datos({ hoja: h, onVolver }: { hoja: Hoja; onVolver: () => void }) {
  const o = h.operacion;
  const unidad = h.producto?.unidad || "unid.";
  const pendiente = num(h.fase?.pendiente_kg);
  const datos: Array<[string, string]> = [
    ["Pedido", h.pedido?.numero ?? ""],
    ["Objetivo", `${fmt(h.objetivo, 0)} ${unidad}${h.kg_objetivo && unidad !== "kg" ? ` · ${fmt(h.kg_objetivo)} kg` : ""}`],
    ["Material", h.instrucciones.some(i => i.label === "Material") ? "" : h.producto?.material?.toUpperCase() ?? ""],
    ["Material recibido", o.wip.recibido === null ? "" : `${fmt(o.wip.recibido, 2)} kg`],
    ["Mezcla sin usar", o.mezcla?.disponible ? `${fmt(o.mezcla.disponible, 2)} kg` : ""],
    ...h.instrucciones.map(i => [i.label, i.valor] as [string, string]),
  ];
  return (
    <section className="pid-card reg-tarjeta reg-cabecera" aria-label="Datos del trabajo">
      <div className="reg-linea">
        <button type="button" className="reg-enlace reg-volver" onClick={onVolver}>‹ Mis trabajos</button>
        <b>{o.equipo.codigo}</b>
      </div>
      <div>
        <h2>{[h.orden_produccion.numero, h.producto ? nombreProducto(h.producto) : "Producto"].join(" · ")}</h2>
        {h.pedido?.cliente && <p className="reg-nota">{h.pedido.cliente}</p>}
      </div>
      {h.fase?.objetivo_kg && (
        <>
          <div className="reg-linea">
            <span><b className="reg-hecho">{fmt(h.fase.hecho_kg, 2)}</b> de {fmt(h.fase.objetivo_kg, 0)} kg</span>
            <b>{pendiente > 0 ? `Faltan ${fmt(pendiente, 2)} kg` : "Completo"}</b>
          </div>
          <Barra avance={h.fase.avance} />
        </>
      )}
      {o.maquina_programada && o.estado !== "completada" && (
        <p className="reg-nota">En el Plan semanal está en {o.maquina_programada.codigo}. Puedes trabajarlo en {o.equipo.codigo}: también cuenta en Trabajos del día.</p>
      )}
      <details className="reg-mas">
        <summary>Ver más datos</summary>
        <dl className="reg-datos">{datos.filter(([, v]) => v).map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}</dl>
      </details>
    </section>
  );
}

/** Hoja de una etapa: qué toca hacer ahora, lo ya anotado y lo que se usa de vez en cuando. */
export function HojaTrabajo({ etapa, area, onVolver }: { etapa: number; area: AreaRegistro; onVolver: () => void }) {
  const q = useHoja(etapa);
  const accion = useAccionEjecucion();
  const [mensaje, setMensaje] = useState<Mensaje | null>(null);
  const [panel, setPanel] = useState<Panel | null>(null);
  const [anular, setAnular] = useState<{ tipo: TipoRenglon; id: number; nombre: string } | null>(null);
  /** Confección: se anota un paquete listo o una bobina usada, nunca los dos a la vez. */
  const [usada, setUsada] = useBorrador(`${etapa}/usada`, false);
  // Cambia al guardar para dejar el formulario limpio con las sugerencias nuevas.
  const [version, setVersion] = useState(0);
  const aviso = useRef<HTMLDivElement>(null);
  const h = q.data;

  // El botón de guardar queda más abajo que el aviso: en el celular no se vería.
  useEffect(() => { if (mensaje) mostrar(aviso.current); }, [mensaje]);

  const ejecutar = async (fn: () => Promise<Respuesta>, tipo?: TipoRenglon) => {
    setMensaje(null);
    try {
      const r = await accion.mutateAsync(fn);
      setMensaje({ tipo: "ok", texto: r.mensaje, guardado: tipo && r.id ? { tipo, id: r.id } : undefined });
      return true;
    } catch (error) {
      setMensaje({ tipo: "error", texto: mensajeError(error) });
      return false;
    }
  };
  const enPanel = async (fn: () => Promise<Respuesta>) => { if (await ejecutar(fn)) setPanel(null); };
  const guardar = async (tipo: TipoRenglon, fn: () => Promise<Respuesta>) => { 
    if (!await ejecutar(fn, tipo)) return;
    borrarBorrador(`${etapa}/${tipo}`);
    setVersion(v => v + 1);
  };

  if (!h) {
    return q.error
      ? <div className="pid-banner error" role="alert">{mensajeError(q.error)}</div>
      : <p className="pid-empty">Cargando hoja…</p>;
  }

  const o = h.operacion;
  const ocupado = accion.isPending;
  const activa = o.estado === "en_proceso" && h.puede_ejecutar;
  const parada = h.paradas.find(p => !p.fin);
  const confeccion = area === "confeccion";
  const incompleta = (h.fase?.avance ?? 100) < 100;
  const pendiente = num(h.fase?.pendiente_kg);
  const desdeEjecucion = num(o.kg_producidos) - num(h.totales.kg_neto);
  const finalizar = (motivo: string) => void enPanel(() => ejecucionApi.finalizar(etapa, motivo));
  const anulable = <T extends { id: number }>(tipo: TipoRenglon, nombre: (f: T) => string) => (activa ? (f: T) => setAnular({ tipo, id: f.id, nombre: nombre(f) }) : null);

  return (
    <div className="reg-hoja">
      <Datos hoja={h} onVolver={onVolver} />

      <div className="reg-ahora">
        {mensaje && <div ref={aviso} className={`pid-banner reg-aviso ${mensaje.tipo}`} role={mensaje.tipo === "error" ? "alert" : "status"}>{textoDe(mensaje, area, h)}</div>}
        <KilosDeMas hoja={h} />

        {o.estado === "pendiente" && (
          <ParaIniciar hoja={h} ocupado={ocupado} onIniciar={() => void ejecutar(() => ejecucionApi.iniciar(etapa))} onMaquina={equipo => void ejecutar(() => ejecucionApi.cambiarMaquina(etapa, equipo))} />
        )}
        {!h.puede_ejecutar && <p className="reg-nota">Solo un Operador de Producción puede registrar.</p>}

        {o.estado === "en_proceso" && o.detenida && (
          <section className="pid-card reg-tarjeta reg-parada" aria-label="Máquina parada">
            <h2>Máquina parada</h2>
            <p>{parada?.motivo}, desde las {hora(parada?.inicio ?? null)}. Mientras está parada no se anota producción.</p>
            {activa && <button type="button" className="reg-boton verde" disabled={ocupado} onClick={() => void ejecutar(() => registroApi.reanudar(etapa))}>Volver a arrancar</button>}
          </section>
        )}

        {activa && !o.detenida && (
          <>
            {confeccion && (
              <div className="reg-pregunta" role="group" aria-label="¿Qué vas a anotar?">
                <span>¿Qué vas a anotar?</span>
                <div className="reg-dos">
                  <button type="button" className={`reg-opcion${usada ? "" : " sel"}`} aria-pressed={!usada} onClick={() => setUsada(false)}>Un paquete listo</button>
                  <button type="button" className={`reg-opcion${usada ? " sel" : ""}`} aria-pressed={usada} onClick={() => setUsada(true)}>Una bobina usada</button>
                </div>
              </div>
            )}
            <section className="pid-card reg-tarjeta" aria-label="Anotar">
              {area === "refilado"
                ? <FormCorte key={version} hoja={h} ocupado={ocupado} onEnviar={d => void guardar("cortes", () => registroApi.corte(etapa, d))} />
                : confeccion && usada
                  ? <FormBobina key={version} hoja={h} ocupado={ocupado} onEnviar={d => void guardar("bobinas", () => registroApi.bobina(etapa, { ...d, visto: ultimo(h.bobinas) }))} />
                  : <FormPieza key={version} area={area} hoja={h} ocupado={ocupado} onEnviar={d => void guardar("piezas", () => registroApi.pieza(etapa, { ...d, visto: ultimo(h.piezas) }))} />}
            </section>
          </>
        )}

        {o.estado === "completada" && (
          <section className="pid-card reg-tarjeta" aria-label="Trabajo terminado">
            <h2>Trabajo terminado</h2>
            <p>Lo que sigue es la revisión de Calidad y la entrega.</p>
            {h.puede_ejecutar && num(o.wip.por_procesar) > 0 && (panel === "sobrante" ? (
              <>
                <FormMerma area={area} hoja={h} sobrante={o.wip.por_procesar!} ocupado={ocupado} onEnviar={d => void enPanel(() => ejecucionApi.registrarMerma(etapa, d))} />
                <button type="button" className="reg-enlace" onClick={() => setPanel(null)}>Cancelar</button>
              </>
            ) : (
              <>
                <p><b>Sobraron {fmt(o.wip.por_procesar, 2)} kg</b> que recibió {o.etapa} y nadie usó. Si ya no sirven, anótalos; si sirven, pásalos a otra área en <Link className="pid-link" to="/produccion/wip">WIP</Link>.</p>
                <button type="button" className="reg-boton" onClick={() => setPanel("sobrante")}>Anotar lo que sobró como {DESPERDICIO}</button>
              </>
            ))}
            <button type="button" className="reg-boton azul" onClick={onVolver}>Ver mis otros trabajos</button>
            <Link className="reg-boton" to={`/produccion/ejecucion?id=${h.orden_produccion.id}`}>Ir a Calidad y entregas</Link>
          </section>
        )}
      </div>

      {area === "flexografia" && <SeccionTintas hoja={h} etapa={etapa} editable={activa} ocupado={ocupado} onGuardar={d => ejecutar(() => registroApi.insumo(etapa, d))} />}

      {o.estado !== "pendiente" && (
        <section className="pid-card reg-tarjeta" aria-label="Lo anotado">
          {area === "refilado" && <CortesAnotados hoja={h} onAnular={anulable("cortes", c => `Corte de la bobina ${c.bobina} · ${fmt(c.peso, 2)} kg`)} />}
          {area !== "refilado" && !(confeccion && usada) && <PiezasAnotadas area={area} hoja={h} onAnular={anulable("piezas", p => `${nombrePieza(area, p)} · ${fmt(p.peso_neto, 2)} kg`)} />}
          {confeccion && usada && <BobinasUsadas hoja={h} onAnular={anulable("bobinas", b => `Bobina ${b.bobina}`)} />}
          <DesperdiciosAparte filas={h.desperdicios} onAnular={h.puede_ejecutar ? d => setAnular({ tipo: "desperdicios", id: d.id, nombre: `${d.clasificacion} · ${fmt(d.cantidad, 2)} ${d.unidad}` }) : null} />
          <Totales area={area} totales={h.totales} />
          {desdeEjecucion > 0 && (
            <p className="reg-nota">Además hay {fmt(desdeEjecucion, 2)} kg registrados desde <Link className="pid-link" to={`/produccion/ejecucion?id=${h.orden_produccion.id}`}>Ejecución</Link>.</p>
          )}
          {h.paradas.length > 0 && (
            <details className="reg-mas">
              <summary>Paradas ({h.paradas.length})</summary>
              <ul className="reg-paradas">{h.paradas.map(p => <li key={p.id}>{fecha(p.inicio)} {hora(p.inicio)}{p.fin ? ` a ${hora(p.fin)} (${p.minutos} min)` : " · sigue parada"}: {p.motivo}</li>)}</ul>
            </details>
          )}
        </section>
      )}

      {activa && (
        <div className="reg-acciones">
          {!panel && (
            <>
              <div className="reg-dos">
                {!o.detenida && <button type="button" className="reg-boton" onClick={() => setPanel("detener")}>Parar la máquina</button>}
                {!o.detenida && <button type="button" className="reg-boton" disabled={!o.registros} onClick={() => setPanel("finalizar")}>Terminar trabajo</button>}
              </div>
              {!o.detenida && !o.registros && <p className="reg-nota">Para terminar, primero anota lo que produjiste.</p>}
              {o.detenida && <p className="reg-nota">Para terminar el trabajo, primero vuelve a arrancar la máquina.</p>}
              <button type="button" className="reg-enlace" onClick={() => setPanel("scrap")}>Anotar {DESPERDICIO} aparte</button>
            </>
          )}
          {panel && (
            <section ref={mostrar} className="pid-card reg-tarjeta" aria-label="Confirmar">
              {panel === "detener" && (
                <>
                  <h2>¿Por qué paras la máquina?</h2>
                  <Motivos opciones={MOTIVOS_PARADA} ocupado={ocupado} onEnviar={motivo => void enPanel(() => registroApi.detener(etapa, motivo))} />
                </>
              )}
              {panel === "scrap" && (
                <>
                  <h2>{mayuscula(DESPERDICIO)} que no es de una bobina</h2>
                  <FormMerma area={area} hoja={h} ocupado={ocupado} onEnviar={d => void enPanel(() => ejecucionApi.registrarMerma(etapa, d))} />
                </>
              )}
              {panel === "finalizar" && (
                <>
                  <h2>{incompleta ? `${pendiente > 0 ? `Faltan ${fmt(pendiente, 2)} kg. ` : ""}¿Por qué terminas antes?` : "¿Terminar este trabajo?"}</h2>
                  <p>Después ya no podrás anotar más en {o.etapa}.</p>
                  {incompleta
                    ? <Motivos opciones={MOTIVOS_TERMINAR} confirmar="Terminar trabajo" ocupado={ocupado} onEnviar={finalizar} />
                    : <button type="button" className="reg-boton azul" disabled={ocupado} onClick={() => finalizar("")}>Terminar trabajo</button>}
                </>
              )}
              <button type="button" className="reg-enlace" onClick={() => setPanel(null)}>Cancelar</button>
            </section>
          )}
        </div>
      )}

      {anular && (
        <Ventana abierta onCerrar={() => setAnular(null)} titulo="Anular" subtitulo={anular.nombre}>
          <div className="reg reg-ahora">
            <p className="reg-nota">{anular.tipo === "desperdicios" ? "Deja de contar" : `Deja de contar en la producción, junto con su ${DESPERDICIO}`}. Queda tachado con el motivo.</p>
            <Motivos opciones={MOTIVOS_ANULAR} confirmar="Confirmar anulación" ocupado={ocupado} onEnviar={async motivo => {
              await ejecutar(() => registroApi.anular(etapa, anular.tipo, anular.id, motivo));
              setAnular(null);
            }} />
          </div>
        </Ventana>
      )}
    </div>
  );
}
