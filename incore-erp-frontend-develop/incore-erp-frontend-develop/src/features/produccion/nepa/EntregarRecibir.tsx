/** Lo que producción entrega, lo que Almacenes recibe y lo que faltó. Cada paso se hace en su tarjeta. */
import { useState, type ReactNode } from "react";

import { useAbiertoALaVista } from "@/hooks/usePosicion";
import { coincide, kilos } from "../materiales/materiales.model";
import { num } from "../programacion/programacion.model";
import { AvisoHecho } from "../wip/partes";
import type { Hecho } from "../wip/traspaso";
import { conKg, cuando, diaDe, textoBultos } from "../wip/wip.model";
import type { Entrega, NepaPendientes } from "../wip/wip.types";
import { BarraNepa } from "./BarraNepa";
import { Filtros } from "./Filtros";
import { FormAclarar, FormEntregar, FormLlegoMenos, FormRechazar, FormRecibir } from "./Formularios";
import { clienteYPedido, estadoNota, plazo, type Busqueda } from "./nepa.model";

const VER = [{ id: "", label: "Todo" }, { id: "entregar", label: "Entregar" }, { id: "recibir", label: "Recibir" }, { id: "aclarar", label: "Aclarar" }];
const PASOS = { recibir: FormRecibir, menos: FormLlegoMenos, rechazar: FormRechazar, aclarar: FormAclarar };
type Paso = keyof typeof PASOS;

const total = (filas: Array<string | null>) => conKg(filas.reduce((s, n) => s + num(n), 0));

function Seccion({ titulo, suma, vacio, hay, mal, children }: { titulo: string; suma: string; vacio: string; hay: boolean; mal?: boolean; children: ReactNode }) {
  return (
    <section aria-label={titulo}>
      <div className="reg-linea"><h2>{titulo}</h2>{hay && <span className={mal ? "mat-mal" : "reg-nota"}>{suma}</span>}</div>
      {hay ? children : <p className="pid-card pid-empty">{vacio}</p>}
    </section>
  );
}

export function EntregarRecibir({ datos: d, busqueda, onBuscar, onVerNota }: {
  datos: NepaPendientes;
  busqueda: Busqueda;
  onBuscar: (busqueda: Busqueda) => void;
  onVerNota: (id: number) => void;
}) {
  const [abierta, setAbierta] = useState<{ clave: string; paso: Paso | "entregar" } | null>(null);
  const [hecho, setHecho] = useState<Hecho | null>(null);
  useAbiertoALaVista(abierta, ".mat-tarjeta.sel");

  const hoy = diaDe(new Date());
  const ver = VER.find(v => v.id === busqueda.ver)?.id ?? "";
  const buscando = Boolean(busqueda.q?.trim());
  const halla = (e: { orden_produccion: { numero: string }; cliente: string; producto: string; pedido?: string; numero?: string }) =>
    coincide(busqueda.q ?? "", e.numero, e.orden_produccion.numero, e.pedido, e.cliente, e.producto);
  const listos = d.listos.filter(halla);
  const recibir = d.en_transito.filter(halla);
  const aclarar = d.diferencias.filter(halla);
  const abrir = (clave: string, paso: Paso | "entregar") => { setHecho(null); setAbierta({ clave, paso }); };
  const cierre = { onCerrar: () => setAbierta(null), onHecho: (nuevo: Hecho) => { setAbierta(null); setHecho(nuevo); } };
  const pasoDe = (e: Entrega) => (abierta?.clave === `n${e.id}` ? abierta.paso as Paso : null);
  const formulario = (e: Entrega) => {
    const paso = pasoDe(e);
    const Form = paso && PASOS[paso];
    return Form && <Form key={paso} entrega={e} {...cierre} />;
  };
  const vacio = (texto: string) => (buscando ? "Nada coincide con lo que buscas." : texto);

  return (
    <>
      <AvisoHecho hecho={hecho} onVer={onVerNota} texto="Ver nota" />
      <Filtros busqueda={busqueda} onBuscar={b => { setAbierta(null); onBuscar(b); }} opciones={VER} />
      {(!ver || ver === "entregar" || ver === "recibir") && (
        <div className={ver ? "nepa-una" : "wip-dos"}>
          {ver !== "recibir" && (
            <Seccion titulo="Producción entrega" suma={`${total(listos.map(l => l.kg))} listos`} hay={listos.length > 0} vacio={vacio("No hay producto terminado por entregar.")}>
              {listos.map(l => {
                const clave = `l${l.operacion}-${l.area_origen ?? ""}`;
                const abierto = abierta?.clave === clave;
                const { id, numero } = l.orden_produccion;
                const avance = d.avance.find(a => a.orden_produccion.id === id);
                const fecha = plazo(l.fecha_entrega, hoy);
                return (
                  <article key={clave} className={`pid-card mat-tarjeta dia-maquina${abierto ? " sel" : ""}`}>
                    <div className="reg-linea"><span><b className="mat-nombre">{numero}</b> · {l.producto || "Producto"}</span><span className={`pid-badge ${fecha.tono}`}>{fecha.texto}</span></div>
                    <div className="reg-nota">{clienteYPedido(l)}</div>
                    {avance && <BarraNepa avance={avance} />}
                    <div className="wip-mueve">
                      <span>
                        {l.kg === null ? <b className="wip-kg">Por pesar</b> : <><b className="wip-kg">{conKg(l.kg)}</b> listos</>}
                        <small className="mat-nota">Salen de {l.origen}{l.area_origen != null && `, fuera de la ruta: ${l.motivo.toLowerCase()}`}</small>
                      </span>
                      {d.puede_ejecutar && !abierto && <button type="button" className="reg-boton mat-boton" aria-label={`Entregar ${numero}${l.area_origen != null ? ` desde ${l.origen}` : ""}`} onClick={() => abrir(clave, "entregar")}>Entregar</button>}
                    </div>
                    {abierto && <FormEntregar listo={l} {...cierre} />}
                  </article>
                );
              })}
            </Seccion>
          )}
          {ver !== "entregar" && (
            <Seccion titulo="Almacenes recibe" suma={`${total(recibir.map(e => e.kg))} por recibir`} hay={recibir.length > 0} vacio={vacio("Nada viene en camino.")}>
              {recibir.map(e => {
                const paso = pasoDe(e);
                const estado = estadoNota(e);
                const bultos = textoBultos(e);
                return (
                  <article key={e.id} className={`pid-card mat-tarjeta dia-maquina${paso ? " sel" : ""}`}>
                    <div className="reg-linea"><b className="mat-nombre">{e.numero}</b><span className={`pid-badge ${estado.tono}`}>{estado.texto}</span></div>
                    <div><b>{e.orden_produccion.numero}</b> · {e.producto || "Producto"}<small className="mat-nota">{clienteYPedido(e)}</small></div>
                    <div className="wip-mueve">
                      <span>
                        <b className="wip-kg">{conKg(e.kg)}</b>{bultos && ` en ${bultos}`}
                        <small className="mat-nota">Entregó {e.entregada_por}, {e.origen}, {cuando(e.entregada_en)}</small>
                        {e.calidad_por && <small className="mat-nota">Calidad: {e.calidad_por}</small>}
                        {e.observaciones && <small className="mat-nota">Nota: {e.observaciones}</small>}
                      </span>
                      {d.puede_ejecutar && !paso && <button type="button" className="reg-boton verde mat-boton" aria-label={`Recibir ${e.numero}`} onClick={() => abrir(`n${e.id}`, "recibir")}>Recibir</button>}
                    </div>
                    {!paso && (
                      <div className="mat-enlaces">
                        {d.puede_ejecutar && <button type="button" className="reg-enlace" aria-label={`Llegó menos en ${e.numero}`} onClick={() => abrir(`n${e.id}`, "menos")}>Llegó menos</button>}
                        {d.puede_ejecutar && <button type="button" className="reg-enlace" aria-label={`Rechazar ${e.numero}`} onClick={() => abrir(`n${e.id}`, "rechazar")}>Rechazar</button>}
                        <button type="button" className="reg-enlace" aria-label={`Ver nota ${e.numero}`} onClick={() => onVerNota(e.id)}>Ver nota</button>
                      </div>
                    )}
                    {formulario(e)}
                  </article>
                );
              })}
            </Seccion>
          )}
        </div>
      )}
      {(ver === "aclarar" || (!ver && aclarar.length > 0)) && (
        <div className="nepa-una">
          <Seccion titulo="Diferencias por aclarar" suma={total(aclarar.map(e => e.kg_diferencia))} mal hay={aclarar.length > 0} vacio={vacio("No hay diferencias por aclarar.")}>
            {aclarar.map(e => {
              const paso = pasoDe(e);
              return (
                <article key={e.id} className={`pid-card mat-tarjeta dia-maquina${paso ? " sel" : ""}`}>
                  <div className="nepa-diferencia">
                    <div><b className="mat-nombre">Faltan {conKg(e.kg_diferencia)}</b> en {e.numero}<small className="mat-nota"><b>{e.orden_produccion.numero}</b> · {[e.producto, clienteYPedido(e)].filter(Boolean).join(", ")}</small></div>
                    <div>Entregado <b>{conKg(e.kg)}</b>, recibido <b>{conKg(e.kg_recibidos)}</b><small className="mat-nota">{e.motivo}. Anotó {e.cerrada_por}{e.cerrada_en && `, ${cuando(e.cerrada_en)}`}</small></div>
                    <div className="mat-enlaces">
                      <button type="button" className="reg-enlace" aria-label={`Ver nota ${e.numero}`} onClick={() => onVerNota(e.id)}>Ver nota</button>
                      {d.puede_ejecutar && !paso && <button type="button" className="reg-boton mat-boton" aria-label={`Aclarar ${kilos(e.kg_diferencia ?? 0)} kg de ${e.numero}`} onClick={() => abrir(`n${e.id}`, "aclarar")}>Aclarar</button>}
                    </div>
                  </div>
                  {formulario(e)}
                </article>
              );
            })}
          </Seccion>
        </div>
      )}
    </>
  );
}
