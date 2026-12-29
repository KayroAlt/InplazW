/** Lo que producción entrega y lo que Almacenes recibe. Cada paso se hace en su tarjeta. */
import { useState, type ReactNode } from "react";

import { useAbiertoALaVista } from "@/hooks/usePosicion";
import { coincide, kilos } from "../materiales/materiales.model";
import { num } from "../programacion/programacion.model";
import { AvisoHecho } from "../wip/partes";
import type { Hecho } from "../wip/traspaso";
import { conKg, cuando, diaDe } from "../wip/wip.model";
import type { Entrega, NepaPendientes } from "../wip/wip.types";
import { EntregarArea } from "./Entregar";
import { Filtros } from "./Filtros";
import { FormAclarar, FormNoRecibir, FormRecibir } from "./Formularios";
import { clienteYPedido, estadoNota, type Busqueda } from "./nepa.model";
import { TablaNota } from "./TablaNota";

const VER = [{ id: "", label: "Todo" }, { id: "entregar", label: "Entregar" }, { id: "recibir", label: "Recibir" }];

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
  /** Un área, una nota («recibir 9», «no 9») o una diferencia («aclarar 8»). */
  const [abierta, setAbierta] = useState<string | null>(null);
  const [hecho, setHecho] = useState<Hecho | null>(null);
  useAbiertoALaVista(abierta?.includes(" ") ? abierta : null, ".mat-tarjeta.sel");

  const hoy = diaDe(new Date());
  const ver = VER.find(v => v.id === busqueda.ver)?.id ?? "";
  const buscando = Boolean(busqueda.q?.trim());
  const halla = (e: Pick<Entrega, "orden_produccion" | "cliente" | "producto" | "pedido"> & { numero?: string }) =>
    coincide(busqueda.q ?? "", e.numero, e.orden_produccion.numero, e.pedido, e.cliente, e.producto);
  const listos = d.listos.filter(halla);
  const areas = [...new Set(listos.map(l => l.origen))];
  const recibir = d.en_transito.filter(n => n.lineas.some(l => halla(l)));
  const diferencias = d.diferencias.filter(halla);
  const abrir = (clave: string) => { setHecho(null); setAbierta(clave); };
  const cierre = { onCerrar: () => setAbierta(null), onHecho: (nuevo: Hecho) => { setAbierta(null); setHecho(nuevo); } };
  const vacio = (texto: string) => (buscando ? "Nada coincide con lo que buscas." : texto);

  return (
    <>
      <AvisoHecho hecho={hecho} onVer={onVerNota} texto="Ver nota" />
      <Filtros busqueda={busqueda} onBuscar={b => { setAbierta(null); onBuscar(b); }} opciones={VER} />
      <div className={ver ? "nepa-una" : "wip-dos"}>
        {ver !== "recibir" && (
          <Seccion titulo="Producción entrega" suma={`${total(listos.map(l => l.kg))} listos`} hay={listos.length > 0} vacio={vacio("No hay producto terminado por entregar.")}>
            {d.puede_ejecutar && <p className="reg-nota">Marca los ID que salen juntos. Una nota lleva ID de una misma área. UFE es la suma de rollos, bultos y jabas que salen.</p>}
            {areas.map(area => (
              <EntregarArea
                key={area} area={area} listos={listos.filter(l => l.origen === area)} hoy={hoy} puede={d.puede_ejecutar}
                abierta={abierta === area} onAbrir={() => abrir(area)} {...cierre}
              />
            ))}
          </Seccion>
        )}
        {ver !== "entregar" && (
          <Seccion titulo="Almacenes recibe" suma={`${total(recibir.map(n => n.kg))} por recibir`} hay={recibir.length > 0} vacio={vacio("Nada viene en camino.")}>
            {recibir.map(n => {
              const estado = estadoNota(n);
              const paso = abierta === `recibir ${n.id}` ? "recibir" : abierta === `no ${n.id}` ? "no" : null;
              return (
                <article key={n.id} className={`pid-card mat-tarjeta dia-maquina${paso ? " sel" : ""}`} aria-label={n.numero}>
                  <div className="reg-linea"><b className="mat-nombre">{n.numero}</b><span className={`pid-badge ${estado.tono}`}>{estado.texto}</span></div>
                  <small className="mat-nota">Entregó {n.entregada_por}, {n.origen}, {cuando(n.entregada_en)}{n.calidad_por && `. Calidad: ${n.calidad_por}`}</small>
                  <TablaNota nota={n} />
                  {n.observaciones && <p><b>Observaciones:</b> {n.observaciones}</p>}
                  {!paso && (
                    <div className="wip-mueve">
                      {d.puede_ejecutar && <button type="button" className="reg-boton verde mat-boton" aria-label={`Recibir ${n.numero}`} onClick={() => abrir(`recibir ${n.id}`)}>Recibir</button>}
                      <div className="mat-enlaces">
                        {d.puede_ejecutar && <button type="button" className="reg-enlace" aria-label={`No recibir ${n.numero}`} onClick={() => abrir(`no ${n.id}`)}>No recibir</button>}
                        <button type="button" className="reg-enlace" aria-label={`Ver nota ${n.numero}`} onClick={() => onVerNota(n.id)}>Ver nota</button>
                      </div>
                    </div>
                  )}
                  {paso === "recibir" && <FormRecibir nota={n} {...cierre} />}
                  {paso === "no" && <FormNoRecibir nota={n} {...cierre} />}
                </article>
              );
            })}
          </Seccion>
        )}
      </div>
      {!ver && diferencias.length > 0 && (
        <div className="nepa-una">
          <Seccion titulo="Diferencias por aclarar" suma={total(diferencias.map(e => e.kg_diferencia))} mal hay vacio="">
            <p className="reg-nota">Son de notas anteriores, cuando se podía recibir menos.</p>
            {diferencias.map(e => {
              const paso = abierta === `aclarar ${e.id}`;
              return (
                <article key={e.id} className={`pid-card mat-tarjeta dia-maquina${paso ? " sel" : ""}`}>
                  <div className="nepa-diferencia">
                    <div><b className="mat-nombre">Faltan {conKg(e.kg_diferencia)}</b> en {e.numero}<small className="mat-nota"><b>{e.orden_produccion.numero}</b> · {[e.producto, clienteYPedido(e)].filter(Boolean).join(", ")}</small></div>
                    <div>Entregado <b>{conKg(e.kg)}</b>, recibido <b>{conKg(e.kg_recibidos)}</b><small className="mat-nota">{e.motivo}. Anotó {e.cerrada_por}{e.cerrada_en && `, ${cuando(e.cerrada_en)}`}</small></div>
                    <div className="mat-enlaces">
                      {e.nota && <button type="button" className="reg-enlace" aria-label={`Ver nota ${e.numero}`} onClick={() => onVerNota(e.nota!)}>Ver nota</button>}
                      {d.puede_ejecutar && !paso && <button type="button" className="reg-boton mat-boton" aria-label={`Aclarar ${kilos(e.kg_diferencia ?? 0)} kg de ${e.numero}`} onClick={() => abrir(`aclarar ${e.id}`)}>Aclarar</button>}
                    </div>
                  </div>
                  {paso && <FormAclarar entrega={e} {...cierre} />}
                </article>
              );
            })}
          </Seccion>
        </div>
      )}
    </>
  );
}
