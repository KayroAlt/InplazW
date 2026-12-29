/** Consultas de Mezclas de hoy: las cargas hechas, las entregas con sus devoluciones y cuánto usó cada trabajo. */
import { useState } from "react";

import { useAbiertoALaVista } from "@/hooks/usePosicion";
import { Ventana } from "../programacion/components/Reportes";
import { num } from "../programacion/programacion.model";
import { errorKg, useEnvio } from "./envio";
import { materialesApi, useAccion } from "./materiales.api";
import { CAPACIDAD_KG, ESTADO_ORDEN, fechaCorta, fechaHora, kilos, leerKilos } from "./materiales.model";
import type { ConsumoId, Devolucion, Distribucion, Entrega, OrdenPreparada, Preparada } from "./materiales.types";
import { PedirMotivo } from "./partes";
import { CampoKg, PedirPorQue } from "./piezas";
import { TablaReparto } from "./Reparto";

const kg = (n: string | number | null) => (n === null ? "—" : kilos(n));
const persona = (nombre: string | null, fecha: string | null) => [nombre, fecha && fechaHora(fecha)].filter(Boolean).join(" · ");

function Diferencia({ kg: valor, motivo }: { kg: string; motivo: string }) {
  return num(valor) === 0 ? <>0</> : <><span className="mat-falta">{kilos(valor)}</span><small className="mat-nota">{motivo}</small></>;
}

function CorregirPeso({ carga, onCerrar }: { carga: Preparada; onCerrar: () => void }) {
  const envio = useEnvio(onCerrar);
  const [texto, setTexto] = useState("");
  const guardar = (motivo: string) => {
    const valor = leerKilos(texto);
    const error = errorKg(valor, CAPACIDAD_KG, "Escribe cuánto pesó de verdad.");
    if (error) return envio.setError(error);
    envio.enviar(() => materialesApi.corregirPeso(carga.id, String(valor), motivo), "");
  };
  return (
    <PedirPorQue titulo={`Corregir el peso de ${carga.codigo}: ${kg(carga.kg_reales)} kg`} nota="Cambia también la mezcla lista." opciones={["Se escribió mal", "La balanza marcó distinto"]} boton="Corregir peso" envio={envio} onEnviar={guardar} onCerrar={onCerrar}>
      <CampoKg label="Peso correcto" foco valor={texto} onChange={v => { setTexto(v); envio.setError(""); }} />
    </PedirPorQue>
  );
}

function Cargas({ orden, gestiona, veCostos }: { orden: OrdenPreparada; gestiona: boolean; veCostos: boolean }) {
  const [corregir, setCorregir] = useState<number | null>(null);
  return (
    <div className="mat-bloque mat-cargas-abiertas">
      <TablaReparto filas={orden.materiales} cargas={orden.preparadas.map(p => ({ titulo: p.codigo, kg: num(p.kg_previstos) }))} veCostos={veCostos} />
      <ul className="mat-lista">
        {orden.preparadas.map(p => (
          <li key={p.id}>
            <b>{p.codigo}</b>{" "}
            {p.estado === "finalizada" ? `pesó ${kg(p.kg_reales)} kg (previsto ${kg(p.kg_previstos)}).` : p.estado === "anulada" ? "no se preparó." : `por preparar: ${kg(p.kg_previstos)} kg.`}{" "}
            <span className="reg-nota">{[persona(p.finalizada_por, p.finalizada_en), p.observaciones].filter(Boolean).join(" · ")}</span>
            {gestiona && p.estado === "finalizada" && corregir !== p.id && <>{" "}<button type="button" className="reg-enlace" aria-label={`Corregir el peso de ${p.codigo}`} onClick={() => setCorregir(p.id)}>Corregir peso</button></>}
            {corregir === p.id && <CorregirPeso key={p.id} carga={p} onCerrar={() => setCorregir(null)} />}
          </li>
        ))}
      </ul>
    </div>
  );
}

export function CargasHechas({ ordenes, gestiona, veCostos }: { ordenes: OrdenPreparada[]; gestiona: boolean; veCostos: boolean }) {
  const accion = useAccion();
  const [abierta, setAbierta] = useState<number | null>(null);
  useAbiertoALaVista(abierta, ".mat-cargas-abiertas");
  const [anular, setAnular] = useState<OrdenPreparada | null>(null);
  const orden = ordenes.find(o => o.id === abierta);
  return (
    <section className="pid-card prg-card" aria-label="Todas las cargas">
      <div className="prg-card-head"><h2>Todas las cargas</h2></div>
      <div className="pid-scroll">
        <table className="pid-table prg-table">
          <thead><tr><th className="left">Número</th><th className="left">Fecha</th><th className="left">Receta</th><th>Kg previstos</th><th>Kg reales</th><th>Cargas</th><th className="left">Estado</th><th /></tr></thead>
          <tbody>
            {ordenes.length === 0 && <tr><td colSpan={8} className="pid-empty">Todavía no se preparó ninguna mezcla.</td></tr>}
            {ordenes.map(o => (
              <tr key={o.id} className={`pid-row${o.id === abierta ? " open" : ""}`}>
                <td className="left"><button type="button" className="pid-link" aria-expanded={o.id === abierta} onClick={() => setAbierta(o.id === abierta ? null : o.id)}>{o.numero}</button></td>
                <td className="left">{fechaCorta(o.fecha_programada)}</td>
                <td className="prg-prod"><b>{o.mezcla.nombre_completo}</b>{o.motivo_anulacion && `Anulada: ${o.motivo_anulacion}`}</td>
                <td>{kg(o.kg_previstos)}</td><td>{kg(o.kg_reales)}</td><td>{o.preparadas.length}</td>
                <td className="left"><span className={`pid-badge ${ESTADO_ORDEN[o.estado].tono}`}>{ESTADO_ORDEN[o.estado].label}</span></td>
                <td>{gestiona && o.preparadas.some(p => p.estado === "pendiente") && <button type="button" className="pid-btn mini danger" aria-label={`Anular ${o.numero}`} onClick={() => { accion.reset(); setAnular(o); }}>Anular</button>}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {orden && <Cargas key={orden.id} orden={orden} gestiona={gestiona} veCostos={veCostos} />}
      {anular && (
        <PedirMotivo
          titulo={`Anular ${anular.numero}`}
          detalle="Se anulan solo las cargas que faltan. Lo que ya se preparó se queda."
          ocupado={accion.isPending}
          error={accion.error}
          onCerrar={() => setAnular(null)}
          onConfirmar={motivo => accion.mutate(() => materialesApi.anularOrden(anular.id, motivo), { onSuccess: () => setAnular(null) })}
        />
      )}
    </section>
  );
}

const ESTADO_DEVOLUCION: Record<Devolucion["estado"], { label: string; tono: string }> = {
  pendiente: { label: "En camino", tono: "en_curso" },
  recibida: { label: "Recibida", tono: "finalizado" },
  anulada: { label: "Anulada", tono: "neutral" },
};

export function EntregasHechas({ datos }: { datos: Distribucion }) {
  const accion = useAccion();
  const [anular, setAnular] = useState<Entrega | null>(null);
  return (
    <>
      <section className="pid-card prg-card" aria-label="Entregas">
        <div className="prg-card-head"><h2>Entregas a Extrusión</h2></div>
        <p className="prg-note">Se corrige quitando la entrega y haciéndola otra vez. Si Extrusión ya la recibió, tiene que devolver la mezcla.</p>
        <div className="pid-scroll">
          <table className="pid-table prg-table">
            <thead><tr><th className="left">Entrega</th><th className="left">Trabajo</th><th className="left">Mezcla</th><th>Entregado kg</th><th>Recibido kg</th><th>Diferencia</th><th className="left">Recibió</th><th /></tr></thead>
            <tbody>
              {datos.entregas.length === 0 && <tr><td colSpan={8} className="pid-empty">Todavía no hay entregas.</td></tr>}
              {datos.entregas.map(e => (
                <tr key={e.id} className="pid-row">
                  <td className="prg-prod"><b>{e.referencia}</b>{persona(e.entregado_por, e.fecha)}{e.observaciones && ` · ${e.observaciones}`}</td>
                  <td className="left"><b>{e.orden_produccion.numero}</b></td>
                  <td className="left">{e.mezcla.nombre}</td>
                  <td>{kg(e.kg)}</td>
                  <td>{kg(e.recepcion?.kg_recibidos ?? null)}</td>
                  <td>{e.recepcion ? <Diferencia kg={e.recepcion.diferencia} motivo={e.recepcion.motivo_diferencia} /> : "—"}</td>
                  <td className="left">{e.recepcion ? persona(e.recepcion.recibido_por, e.recepcion.recibido_en) : <span className="pid-badge en_curso">En camino</span>}</td>
                  <td>{!e.recepcion && datos.puede_gestionar && <button type="button" className="pid-btn mini danger" aria-label={`Quitar ${e.referencia}`} onClick={() => { accion.reset(); setAnular(e); }}>Quitar</button>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
      <section className="pid-card prg-card mat-bloque" aria-label="Devoluciones">
        <div className="prg-card-head"><h2>Devoluciones a Almacenes</h2></div>
        <div className="pid-scroll">
          <table className="pid-table prg-table">
            <thead><tr><th className="left">Devolución</th><th className="left">Trabajo</th><th className="left">Mezcla</th><th className="left">Motivo</th><th>Devuelto kg</th><th>Recibido kg</th><th>Diferencia</th><th className="left">Estado</th></tr></thead>
            <tbody>
              {datos.devoluciones.length === 0 && <tr><td colSpan={8} className="pid-empty">Todavía no hay devoluciones.</td></tr>}
              {datos.devoluciones.map(d => (
                <tr key={d.id} className="pid-row">
                  <td className="prg-prod"><b>{d.numero}</b>{persona(d.emitida_por, d.emitida_en)}</td>
                  <td className="left"><b>{d.orden_produccion.numero}</b></td>
                  <td className="left">{d.mezcla.nombre}</td>
                  <td className="left">{d.motivo}</td>
                  <td>{kg(d.kg)}</td><td>{kg(d.kg_recibidos)}</td>
                  <td>{d.diferencia === null ? "—" : <Diferencia kg={d.diferencia} motivo={d.nota_cierre} />}</td>
                  <td className="left"><span className={`pid-badge ${ESTADO_DEVOLUCION[d.estado].tono}`}>{ESTADO_DEVOLUCION[d.estado].label}</span><small className="mat-nota">{d.estado === "anulada" ? d.nota_cierre : persona(d.cerrada_por, d.cerrada_en)}</small></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
      {anular && (
        <PedirMotivo
          titulo={`Quitar la entrega ${anular.referencia}`}
          detalle={`Los ${kilos(anular.kg)} kg vuelven a la mezcla lista de ${anular.mezcla.nombre}.`}
          ocupado={accion.isPending}
          error={accion.error}
          onCerrar={() => setAnular(null)}
          onConfirmar={motivo => accion.mutate(() => materialesApi.anularSalida(anular.id, motivo), { onSuccess: () => setAnular(null) })}
        />
      )}
    </>
  );
}

function VentanaDevolver({ consumo, onHecho, onCerrar }: { consumo: ConsumoId; onHecho: (mensaje: string) => void; onCerrar: () => void }) {
  const envio = useEnvio(onHecho);
  const maximo = num(consumo.kg_en_area);
  const [texto, setTexto] = useState("");
  const { id, numero } = consumo.orden_produccion;
  const guardar = (motivo: string) => {
    const valor = leerKilos(texto);
    const error = errorKg(valor, maximo);
    if (error) return envio.setError(error);
    envio.enviar(() => materialesApi.devolver(id, String(valor), motivo), `${kilos(valor ?? 0)} kg de ${numero} vuelven a Almacenes. Falta que confirmen que llegaron.`);
  };
  return (
    <Ventana abierta onCerrar={onCerrar} titulo={`Devolver mezcla de ${numero}`} subtitulo={`${consumo.mezcla.nombre} · quedan ${kilos(maximo)} kg sin usar`}>
      <div className="reg">
        <PedirPorQue titulo="¿Cuánto devuelves?" opciones={["Terminó el trabajo", "Cambió la mezcla"]} boton="Devolver" envio={envio} onEnviar={guardar} onCerrar={onCerrar}>
          <CampoKg label="Kg que devuelves" foco valor={texto} onChange={v => { setTexto(v); envio.setError(""); }} />
        </PedirPorQue>
      </div>
    </Ventana>
  );
}

export function UsoPorTrabajo({ datos, onHecho }: { datos: Distribucion; onHecho: (mensaje: string) => void }) {
  const [devolver, setDevolver] = useState<ConsumoId | null>(null);
  return (
    <section className="pid-card prg-card" aria-label="Cuánto usó cada trabajo">
      <div className="prg-card-head"><h2>Cuánto usó cada trabajo</h2></div>
      <div className="pid-scroll">
        <table className="pid-table prg-table">
          <thead><tr><th className="left">Trabajo</th><th className="left">Mezcla</th><th>Entregado</th><th>En camino</th><th>Recibido</th><th>Devuelto</th><th>Usó</th><th>Producido y merma</th><th>Sin usar</th><th /></tr></thead>
          <tbody>
            {datos.consumos.length === 0 && <tr><td colSpan={10} className="pid-empty">Todavía no hay entregas.</td></tr>}
            {datos.consumos.map(c => (
              <tr key={c.orden_produccion.id} className="pid-row">
                <td className="left"><b>{c.orden_produccion.numero}</b></td>
                <td className="left">{c.mezcla.nombre}</td>
                <td>{kg(c.kg_entregado)}</td><td>{kg(c.kg_en_transito)}</td><td>{kg(c.kg_recibido)}</td><td>{kg(c.kg_devuelto)}</td>
                <td><b>{kg(c.kg_consumo_real)}</b></td><td>{kg(c.kg_registrado)}</td><td>{kg(c.kg_en_area)}</td>
                <td>{datos.puede_devolver && num(c.kg_en_area) > 0 && <button type="button" className="pid-btn mini" aria-label={`Devolver de ${c.orden_produccion.numero}`} onClick={() => setDevolver(c)}>Devolver</button>}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="prg-note">Usó = recibido menos devuelto, en kg. Es definitivo cuando el trabajo termina en Extrusión y se devolvió lo que sobró. «Sin usar» descuenta la producción y la merma ya anotadas.</p>
      {devolver && <VentanaDevolver consumo={devolver} onCerrar={() => setDevolver(null)} onHecho={mensaje => { setDevolver(null); onHecho(mensaje); }} />}
    </section>
  );
}
