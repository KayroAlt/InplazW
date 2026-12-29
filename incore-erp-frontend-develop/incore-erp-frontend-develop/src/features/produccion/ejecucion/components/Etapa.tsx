/** Lo que toca ahora en una etapa: qué falta, a quién le toca y el botón de ese paso. */
import { useState, type ReactNode } from "react";
import { Check, CircleAlert } from "lucide-react";
import { Link } from "react-router-dom";

import { fmt, num } from "../../programacion/programacion.model";
import { Barra } from "../../registro/Barra";
import { Motivos } from "../../registro/Motivos";
import { DESPERDICIO, mayuscula, MOTIVOS_TERMINAR } from "../../registro/registro.model";
import { FormEntregar } from "../../wip/Ventanas";
import { ejecucionApi } from "../ejecucion.api";
import { completa, faltaMaquina, fechaHora, leToca, tareaDeEtapa, TONO_GRUPO } from "../ejecucion.model";
import type { IdEjecucionDetalle, OperacionDetalle, Respuesta } from "../ejecucion.types";
import { FormCalidad, FormReabrir } from "./Formularios";
import { RecibirEnEtapa } from "./Recibir";
import { SelectMaquina } from "./SelectMaquina";

type Panel = "finalizar" | "entregar" | "recibir" | "revisar" | "maquina" | "reabrir";

interface Props {
  id: IdEjecucionDetalle;
  operacion: OperacionDetalle;
  ocupado: boolean;
  ejecutar: (fn: () => Promise<Respuesta>) => Promise<boolean>;
  onHecho: (mensaje: string) => void;
}

function Requisitos({ id: d, operacion: o }: Pick<Props, "id" | "operacion">) {
  const primera = o.wip.recibido === null;
  const lista: Array<[titulo: string, falta: string | null]> = [["Ruta aprobada", null], ["Orden aceptada y producto homologado", d.bloqueo]];
  if (o.mezcla) lista.push(["Mezcla recibida", o.mezcla.impide_iniciar]);
  if (!primera) lista.push([`Material recibido: ${fmt(o.wip.recibido, 2)} kg`, null]);
  if (o.ocupada_por) lista.push(["Máquina libre", faltaMaquina(o)]);
  return (
    <ul className="reg-pasos">
      {lista.map(([titulo, falta]) => (
        <li key={titulo} className={falta ? "falta" : undefined}>
          {falta ? <CircleAlert aria-label="Falta" /> : <Check aria-label="Listo" />}
          <span><b>{titulo}</b>{falta && <small>{falta}</small>}</span>
        </li>
      ))}
    </ul>
  );
}

export function Etapa({ id: d, operacion: o, ocupado, ejecutar, onHecho }: Props) {
  const [panel, setPanel] = useState<Panel | null>(null);
  const fase = d.fases?.[d.operaciones.findIndex(x => x.id === o.id)];
  const tarea = tareaDeEtapa(o, d);
  const ejecuta = d.puede_ejecutar;
  const gestiona = d.puede_gestionar;
  const lista = completa(o, d);
  const incompleta = (fase?.avance ?? 100) < 100;
  const pendiente = num(fase?.pendiente_kg);
  const porRecibir = num(o.wip.por_recibir) > 0;
  const enAlmacenes = o.wip.a_almacenes && num(o.wip.en_transito) > 0;
  const rechazada = o.calidad_final?.resultado === "rechazado";
  const reabierta = o.reaperturas[0];
  const rechazo = o.rechazo_almacenes;
  const cambia = gestiona && o.alternativas.length > 1;
  // Lo único que le falta es la máquina: cambiarla pasa a ser el botón principal.
  const soloMaquina = Boolean(o.ocupada_por) && !d.bloqueo && !o.mezcla?.impide_iniciar;

  const enviar = async (fn: () => Promise<Respuesta>) => { if (await ejecutar(fn)) setPanel(null); };
  const hecho = (mensaje: string) => { setPanel(null); onHecho(mensaje); };
  const entregar = o.wip.a_almacenes ? (
    <>
      <p>{o.wip.por_entregar === null ? "Hay producto" : <b>{fmt(o.wip.por_entregar, 2)} kg</b>} para entregar a Almacenes. Sale con una nota NEPA, solo o con otros ID de {o.etapa}.</p>
      <Link className="reg-boton verde" to={`/produccion/nepa?q=${encodeURIComponent(d.orden_produccion.numero)}`}>Entregar en NEPA</Link>
    </>
  ) : (
    <FormEntregar
      key={o.wip.por_entregar ?? "sin-peso"}
      listo={{ operacion: o.id, orden_produccion: d.orden_produccion, origen: o.etapa, destino: o.wip.destino, kg: o.wip.por_entregar, requiere_visto_bueno: o.wip.requiere_visto_bueno }}
      onCerrar={() => undefined}
      onHecho={hecho}
    />
  );
  const recibir = <RecibirEnEtapa orden={d.orden_produccion.id} destino={o.etapa} onHecho={hecho} />;
  const revisar = <FormCalidad ocupado={ocupado} onEnviar={datos => void enviar(() => ejecucionApi.calidadFinal(o.id, datos))} />;

  // Lo principal cuando la etapa ya no tiene un paso propio: entregar o, si todo está en camino, que Almacenes confirme.
  const entrega = o.paso === null && o.wip.puede_entregar && (o.wip.falta_entregar || !enAlmacenes);
  const soloAlmacenes = o.paso === null && !entrega && enAlmacenes;

  const PANELES: Record<Panel, { titulo: string; contenido: ReactNode }> = {
    finalizar: {
      titulo: incompleta ? `${pendiente > 0 ? `Faltan ${fmt(pendiente, 2)} kg. ` : ""}¿Por qué terminas antes?` : `¿Terminar ${o.etapa}?`,
      contenido: (
        <>
          <p>Después ya no podrás anotar más en {o.etapa}.</p>
          {incompleta
            ? <Motivos opciones={MOTIVOS_TERMINAR} confirmar={`Terminar ${o.etapa}`} ocupado={ocupado} onEnviar={motivo => void enviar(() => ejecucionApi.finalizar(o.id, motivo))} />
            : <button type="button" className="reg-boton verde" disabled={ocupado} onClick={() => void enviar(() => ejecucionApi.finalizar(o.id, ""))}>Terminar {o.etapa}</button>}
        </>
      ),
    },
    entregar: { titulo: `Entregar a ${o.wip.destino}`, contenido: entregar },
    recibir: { titulo: `Recibir en ${o.etapa}`, contenido: recibir },
    revisar: { titulo: `Revisar otra vez ${o.etapa}`, contenido: revisar },
    reabrir: { titulo: `Volver a producir ${o.etapa}`, contenido: <FormReabrir etapa={o.etapa} ocupado={ocupado} onEnviar={motivo => void enviar(() => ejecucionApi.reabrir(o.id, motivo))} /> },
    maquina: { titulo: "Usar otra máquina", contenido: <SelectMaquina operacion={o} ocupado={ocupado} onCambiar={(op, equipo) => void enviar(() => ejecucionApi.cambiarMaquina(op, equipo))} /> },
  };
  const abierto = panel && PANELES[panel];

  const secundarios: Array<[Panel, string]> = [];
  if (ejecuta && o.paso === "producir" && !lista && !o.detenida && o.registros > 0) secundarios.push(["finalizar", "Terminar antes"]);
  if (ejecuta && o.wip.puede_entregar && !entrega) {
    secundarios.push(["entregar", o.wip.por_entregar === null ? `Entregar a ${o.wip.destino}` : `Entregar ${fmt(o.wip.por_entregar, 2)} kg a ${o.wip.destino}`]);
  }
  if (gestiona && (rechazo || o.wip.puede_corregir)) secundarios.push(["reabrir", `Volver a producir ${o.etapa}`]);
  if (ejecuta && porRecibir && o.paso !== "recibir") secundarios.push(["recibir", `Recibir ${fmt(o.wip.por_recibir, 2)} kg`]);
  // Se hace en otra pantalla: la producción solo se anota con su bobina o paquete, y el producto terminado solo se recibe en NEPA.
  const registro = `/produccion/registro?area=${o.clave}&etapa=${o.id}`;
  const enlaces: Array<[ruta: string, texto: string]> = [];
  if (ejecuta && o.paso === "producir" && lista && !o.detenida) enlaces.push([registro, "Anotar más"]);
  if (ejecuta && o.estado === "completada" && num(o.wip.por_procesar) > 0) enlaces.push([registro, `Sobraron ${fmt(o.wip.por_procesar, 2)} kg sin usar`]);
  if (enAlmacenes && !soloAlmacenes) enlaces.push(["/produccion/nepa", `Ir a NEPA: ${fmt(o.wip.en_transito, 2)} kg por recibir`]);

  return (
    <section className="pid-card reg-tarjeta eje-ahora" aria-label={`Etapa ${o.etapa}`}>
      <div>
        <span className={`pid-badge ${TONO_GRUPO[tarea.grupo]}`}>{mayuscula(leToca(tarea))}</span>
        <h2>{abierto ? abierto.titulo : tarea.titulo}</h2>
      </div>

      {reabierta && (o.paso === "producir" || o.paso === "calidad") && (
        <p className="eje-atencion">
          Reabierta por {reabierta.usuario} el {fechaHora(reabierta.fecha)}: {reabierta.motivo}. Motivo del rechazo: {reabierta.rechazo || "sin detalle"}
        </p>
      )}

      {rechazo && (
        <div className="pid-banner error eje-motivo"><b>Almacenes rechazó {rechazo.numero}, {fmt(rechazo.kg, 2)} kg:</b> {rechazo.motivo}. Entrégalos otra vez si ya están bien; si hay que corregirlos, el Jefe de Producción puede volver a producir {o.etapa}.</div>
      )}

      {abierto && (
        <>
          {abierto.contenido}
          <button type="button" className="reg-enlace" onClick={() => setPanel(null)}>Volver</button>
        </>
      )}

      {!abierto && (
        <>
          {o.paso === "iniciar" && (
            <>
              <Requisitos id={d} operacion={o} />
              {d.bloqueo
                ? <Link className="reg-boton azul" to={`/produccion/liberacion?id=${d.orden_produccion.id}`}>{d.revision_comercial === "aceptada" ? "Ir a homologar" : "Ir a aceptar la orden"}</Link>
                : o.mezcla?.impide_iniciar
                  ? <Link className="reg-boton azul" to="/produccion/materiales?vista=distribucion">{num(o.mezcla.en_transito) > 0 ? "Ir a recibir la mezcla" : "Ir a Materiales y mezclas"}</Link>
                  : soloMaquina
                    ? cambia && <button type="button" className="reg-boton azul" onClick={() => setPanel("maquina")}>Usar otra máquina</button>
                    : ejecuta
                      ? <button type="button" className="reg-boton verde" disabled={ocupado} onClick={() => void ejecutar(() => ejecucionApi.iniciar(o.id))}>Iniciar {o.etapa} en {o.equipo.codigo}</button>
                      : <p className="reg-nota">La inicia un Operador de Producción.</p>}
              {o.maquina_programada && <p className="reg-nota">En el Plan semanal está en {o.maquina_programada.codigo}. Lo que se haga en {o.equipo.codigo} también cuenta en Trabajos del día.</p>}
              {cambia && !soloMaquina && <button type="button" className="reg-enlace" onClick={() => setPanel("maquina")}>Usar otra máquina</button>}
            </>
          )}

          {o.paso === "producir" && (
            <>
              {fase?.objetivo_kg && (
                <div className="eje-avance">
                  <div className="reg-linea">
                    <span><b className="reg-hecho">{fmt(fase.hecho_kg, 2)}</b> de {fmt(fase.objetivo_kg, 0)} kg</span>
                    <b>{pendiente > 0 ? `Faltan ${fmt(pendiente, 2)} kg` : "Completo"}</b>
                  </div>
                  <Barra avance={fase.avance} />
                </div>
              )}
              {!ejecuta && <p className="reg-nota">La registra un Operador de Producción.</p>}
              {o.detenida && <p>Para seguir hay que volver a arrancar {o.equipo.codigo}.</p>}
              {ejecuta && (o.detenida
                ? <Link className="reg-boton azul" to={registro}>Ir a arrancarla</Link>
                : lista
                  ? <button type="button" className="reg-boton verde" onClick={() => setPanel("finalizar")}>Terminar {o.etapa}</button>
                  : <Link className="reg-boton verde" to={registro}>Anotar producción</Link>)}
            </>
          )}

          {o.paso === "calidad" && (
            <>
              <p>Salieron <b>{o.kg_producidos === null ? `${fmt(o.unidades_producidas, 0)} unidades` : `${fmt(o.kg_producidos, 2)} kg`}</b>, con {fmt(o.kg_merma, 2)} kg de {DESPERDICIO}.</p>
              {o.calidad_final && (
                <div className={`pid-banner${rechazada ? " error" : ""} eje-motivo`}><b>{rechazada ? "Rechazada" : "Observada"} por {o.calidad_final.usuario}:</b> {o.calidad_final.observaciones}</div>
              )}
              {!gestiona && <p className="reg-nota">Pendiente de la calidad final del Jefe de Producción.</p>}
              {gestiona && !rechazada && revisar}
              {gestiona && rechazada && (
                <>
                  <FormReabrir etapa={o.etapa} ocupado={ocupado} onEnviar={motivo => void ejecutar(() => ejecucionApi.reabrir(o.id, motivo))} />
                  <button type="button" className="reg-enlace" onClick={() => setPanel("revisar")}>Revisar otra vez</button>
                </>
              )}
            </>
          )}

          {o.paso === "recibir" && (ejecuta ? recibir : <p className="reg-nota">Vienen {fmt(o.wip.por_recibir, 2)} kg. Los recibe un Operador de Producción.</p>)}
          {entrega && (ejecuta ? entregar : <p className="reg-nota">Lo entrega un Operador de Producción.</p>)}
          {soloAlmacenes && (
            <>
              <p><b>{fmt(o.wip.en_transito, 2)} kg</b> esperan a Almacenes. Se reciben en NEPA.</p>
              <Link className="reg-boton azul" to="/produccion/nepa">Ir a NEPA</Link>
            </>
          )}
          {o.paso === null && !entrega && !soloAlmacenes && (
            <p>No queda material listo para entregar en {o.etapa}. <Link className="pid-link" to={o.wip.a_almacenes ? "/produccion/nepa" : "/produccion/wip"}>Ver las entregas</Link></p>
          )}

          {secundarios.length + enlaces.length > 0 && (
            <div className="reg-dos">
              {enlaces.map(([ruta, texto]) => <Link key={ruta} className="reg-boton" to={ruta}>{texto}</Link>)}
              {secundarios.map(([clave, texto]) => <button key={clave} type="button" className="reg-boton" onClick={() => setPanel(clave)}>{texto}</button>)}
            </div>
          )}
        </>
      )}
    </section>
  );
}
