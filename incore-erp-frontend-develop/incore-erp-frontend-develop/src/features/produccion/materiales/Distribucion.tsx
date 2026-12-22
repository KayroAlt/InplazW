/** Distribución: entrega a Extrusión con recepción, devolución a Almacenes y consumo real por ID. */
import { useState, type FormEvent } from "react";

import { LoadingState } from "@/components/ui/States";
import { Ventana } from "../programacion/components/Reportes";
import { fmt, num } from "../programacion/programacion.model";
import { FormSalida } from "./FormSalida";
import { materialesApi, useAccion, useDistribucion, useMezclas, useNecesidades } from "./materiales.api";
import { fechaHora, leerNumero } from "./materiales.model";
import type { ConsumoId, Devolucion, Distribucion as Datos, Entrega, MezclaRef } from "./materiales.types";
import { Aviso, Campo, PedirMotivo } from "./partes";

const kg = (n: number | string | null) => fmt(n, 3);
const persona = (nombre: string | null, fecha: string | null) => [nombre, fecha && fechaHora(fecha)].filter(Boolean).join(" · ");

function Diferencia({ kg: valor, motivo }: { kg: string; motivo: string }) {
  return num(valor) === 0 ? <>0,000</> : <><span className="mat-falta">{kg(valor)}</span><small className="mat-nota">{motivo}</small></>;
}

/** Recepción de una entrega o de una devolución: lo que falte exige motivo. */
function FormRecepcion({ titulo, subtitulo, enviados, onRecibir, onCerrar }: {
  titulo: string;
  subtitulo: string;
  enviados: number;
  onRecibir: (kg: string, motivo: string) => Promise<unknown>;
  onCerrar: () => void;
}) {
  const accion = useAccion();
  const [cantidad, setCantidad] = useState(String(enviados));
  const [motivo, setMotivo] = useState("");
  const valor = leerNumero(cantidad);
  const excede = valor !== null && valor > enviados;
  const falta = valor !== null && valor < enviados;
  const enviar = (e: FormEvent) => {
    e.preventDefault();
    accion.mutate(() => onRecibir(String(valor), falta ? motivo.trim() : ""), { onSuccess: onCerrar });
  };
  return (
    <Ventana abierta onCerrar={onCerrar} titulo={titulo} subtitulo={subtitulo}>
      <form className="mat-form" onSubmit={enviar}>
        <Aviso error={accion.error} />
        <Campo label="Kg recibidos">
          <input className="pid-input" inputMode="decimal" value={cantidad} onChange={e => setCantidad(e.target.value)} />
        </Campo>
        {falta && (
          <Campo label={`Motivo de la diferencia (${kg(valor - enviados)} kg)`}>
            <input className="pid-input" maxLength={255} value={motivo} onChange={e => setMotivo(e.target.value)} />
          </Campo>
        )}
        {excede && <p className="eje-error">No puede superar lo enviado: {kg(enviados)} kg.</p>}
        <button type="submit" className="pid-btn blue" disabled={valor === null || excede || (falta && !motivo.trim()) || accion.isPending}>Confirmar recepción</button>
      </form>
    </Ventana>
  );
}

function FormDevolucion({ consumo, onCerrar }: { consumo: ConsumoId; onCerrar: () => void }) {
  const accion = useAccion();
  const [cantidad, setCantidad] = useState("");
  const [motivo, setMotivo] = useState("");
  const maximo = num(consumo.kg_en_area);
  const valor = leerNumero(cantidad);
  const excede = valor !== null && valor > maximo;
  const enviar = (e: FormEvent) => {
    e.preventDefault();
    accion.mutate(() => materialesApi.devolver(consumo.orden_produccion.id, String(valor), motivo.trim()), { onSuccess: onCerrar });
  };
  return (
    <Ventana abierta onCerrar={onCerrar} titulo={`Devolver mezcla de ${consumo.orden_produccion.numero}`} subtitulo={`${consumo.mezcla.nombre} · ${kg(maximo)} kg en Extrusión sin consumir`}>
      <form className="mat-form" onSubmit={enviar}>
        <Aviso error={accion.error} />
        <Campo label="Kg por devolver"><input className="pid-input" inputMode="decimal" value={cantidad} onChange={e => setCantidad(e.target.value)} /></Campo>
        <Campo label="Motivo"><input className="pid-input" maxLength={255} value={motivo} onChange={e => setMotivo(e.target.value)} /></Campo>
        {excede && <p className="eje-error">Máximo para devolver: {kg(maximo)} kg.</p>}
        <p className="prg-note">Vuelve al saldo de la mezcla cuando Almacenes confirme la recepción.</p>
        <button type="submit" className="pid-btn blue" disabled={!valor || excede || !motivo.trim() || accion.isPending}>Emitir devolución</button>
      </form>
    </Ventana>
  );
}

function PorEntregar({ gestiona }: { gestiona: boolean }) {
  const necesidades = useNecesidades();
  const mezclas = useMezclas();
  const [entrega, setEntrega] = useState<{ mezcla: MezclaRef; saldo: number; id: number } | null>(null);
  const saldos = new Map(necesidades.data?.mezclas.map(m => [m.mezcla, num(m.kg_disponibles)]));
  const ids = (necesidades.data?.ids ?? []).filter(i => num(i.kg_por_suministrar) > 0);
  return (
    <section className="pid-card prg-card" aria-label="Por entregar">
      <div className="prg-card-head"><h2>Por entregar hoy a Extrusión</h2></div>
      <Aviso error={necesidades.error ?? mezclas.error} />
      <div className="pid-scroll">
        <table className="pid-table prg-table">
          <thead><tr><th className="left">ID / pedido</th><th className="left">Mezcla</th><th>Kg por entregar</th><th>Saldo de la mezcla</th><th /></tr></thead>
          <tbody>
            {ids.length === 0 && <tr><td colSpan={5} className="pid-empty">{necesidades.isLoading ? "Cargando…" : "La cola de Extrusión de hoy está abastecida."}</td></tr>}
            {ids.map(i => {
              const mezcla = mezclas.data?.mezclas.find(m => m.id === i.mezcla);
              const saldo = saldos.get(i.mezcla ?? 0) ?? 0;
              return (
                <tr key={i.orden_produccion.id} className="pid-row">
                  <td className="left prg-idcell"><b>{i.orden_produccion.numero}</b>{i.pedido?.numero}</td>
                  <td className="left">{mezcla ? mezcla.nombre_completo : <span className="mat-falta">Elígela en Órdenes de preparada</span>}</td>
                  <td><b>{kg(i.kg_por_suministrar)}</b></td>
                  <td>{mezcla ? kg(saldo) : "—"}</td>
                  <td>{gestiona && mezcla && <button type="button" className="pid-btn mini blue" aria-label={`Entregar a ${i.orden_produccion.numero}`} disabled={saldo <= 0} onClick={() => setEntrega({ mezcla, saldo, id: i.orden_produccion.id })}>Entregar</button>}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      {entrega && <FormSalida mezcla={entrega.mezcla} saldo={entrega.saldo} idInicial={entrega.id} onCerrar={() => setEntrega(null)} />}
    </section>
  );
}

function Entregas({ datos }: { datos: Datos }) {
  const [recibir, setRecibir] = useState<Entrega | null>(null);
  return (
    <section className="pid-card prg-card mat-bloque" aria-label="Entregas">
      <div className="prg-card-head"><h2>Entregas</h2></div>
      <div className="pid-scroll">
        <table className="pid-table prg-table">
          <thead><tr><th className="left">Salida</th><th className="left">ID</th><th className="left">Mezcla</th><th>Entregado kg</th><th>Recibido kg</th><th>Diferencia</th><th className="left">Recibió</th><th className="left">Estado</th><th /></tr></thead>
          <tbody>
            {datos.entregas.length === 0 && <tr><td colSpan={9} className="pid-empty">Todavía no hay entregas.</td></tr>}
            {datos.entregas.map(e => (
              <tr key={e.id} className="pid-row">
                <td className="prg-prod"><b>{e.referencia}</b>{persona(e.entregado_por, e.fecha)}</td>
                <td className="left"><b>{e.orden_produccion.numero}</b></td>
                <td className="left">{e.mezcla.codigo} · {e.mezcla.nombre}</td>
                <td>{kg(e.kg)}</td>
                <td>{kg(e.recepcion?.kg_recibidos ?? null)}</td>
                <td>{e.recepcion ? <Diferencia kg={e.recepcion.diferencia} motivo={e.recepcion.motivo_diferencia} /> : "—"}</td>
                <td className="left">{e.recepcion ? persona(e.recepcion.recibido_por, e.recepcion.recibido_en) : "—"}</td>
                <td className="left"><span className={`pid-badge ${e.recepcion ? "finalizado" : "pendiente"}`}>{e.recepcion ? "Recibida" : "En tránsito"}</span></td>
                <td>{!e.recepcion && datos.puede_recibir && <button type="button" className="pid-btn mini blue" aria-label={`Recibir ${e.referencia}`} onClick={() => setRecibir(e)}>Recibir</button>}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {recibir && (
        <FormRecepcion
          titulo={`Recibir ${recibir.referencia}`}
          subtitulo={`${recibir.orden_produccion.numero} · ${recibir.mezcla.nombre} · enviados ${kg(recibir.kg)} kg`}
          enviados={num(recibir.kg)}
          onRecibir={(cantidad, motivo) => materialesApi.recibirEntrega(recibir.id, cantidad, motivo)}
          onCerrar={() => setRecibir(null)}
        />
      )}
    </section>
  );
}

function Consumo({ datos }: { datos: Datos }) {
  const [devolver, setDevolver] = useState<ConsumoId | null>(null);
  return (
    <section className="pid-card prg-card mat-bloque" aria-label="Consumo por ID">
      <div className="prg-card-head"><h2>Consumo por ID</h2></div>
      <div className="pid-scroll">
        <table className="pid-table prg-table">
          <thead><tr><th className="left">ID</th><th className="left">Mezcla</th><th>Entregado</th><th>En tránsito</th><th>Recibido</th><th>Devuelto</th><th>Consumo real</th><th>Producido + merma</th><th>Sin consumir</th><th /></tr></thead>
          <tbody>
            {datos.consumos.length === 0 && <tr><td colSpan={10} className="pid-empty">Todavía no hay entregas.</td></tr>}
            {datos.consumos.map(c => (
              <tr key={c.orden_produccion.id} className="pid-row">
                <td className="left"><b>{c.orden_produccion.numero}</b></td>
                <td className="left">{c.mezcla.codigo} · {c.mezcla.nombre}</td>
                <td>{kg(c.kg_entregado)}</td><td>{kg(c.kg_en_transito)}</td><td>{kg(c.kg_recibido)}</td><td>{kg(c.kg_devuelto)}</td>
                <td><b>{kg(c.kg_consumo_real)}</b></td><td>{kg(c.kg_registrado)}</td><td>{kg(c.kg_en_area)}</td>
                <td>{datos.puede_devolver && num(c.kg_en_area) > 0 && <button type="button" className="pid-btn mini" aria-label={`Devolver de ${c.orden_produccion.numero}`} onClick={() => setDevolver(c)}>Devolver</button>}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="prg-note">Consumo real = recibido − devuelto, en kg. Es definitivo cuando el ID termina en Extrusión y se devolvió el sobrante. «Sin consumir» descuenta la producción y la merma registradas en Ejecución.</p>
      {devolver && <FormDevolucion consumo={devolver} onCerrar={() => setDevolver(null)} />}
    </section>
  );
}

const ESTADO_DEVOLUCION: Record<Devolucion["estado"], { label: string; tono: string }> = {
  pendiente: { label: "Por recibir", tono: "pendiente" },
  recibida: { label: "Recibida", tono: "finalizado" },
  anulada: { label: "Anulada", tono: "neutral" },
};

function Devoluciones({ datos }: { datos: Datos }) {
  const accion = useAccion();
  const [recibir, setRecibir] = useState<Devolucion | null>(null);
  const [anular, setAnular] = useState<Devolucion | null>(null);
  return (
    <section className="pid-card prg-card mat-bloque" aria-label="Devoluciones a Almacenes">
      <div className="prg-card-head"><h2>Devoluciones a Almacenes</h2></div>
      <div className="pid-scroll">
        <table className="pid-table prg-table">
          <thead><tr><th className="left">Devolución</th><th className="left">ID</th><th className="left">Mezcla</th><th className="left">Motivo</th><th>Devuelto kg</th><th>Recibido kg</th><th>Diferencia</th><th className="left">Estado</th><th /></tr></thead>
          <tbody>
            {datos.devoluciones.length === 0 && <tr><td colSpan={9} className="pid-empty">Todavía no hay devoluciones.</td></tr>}
            {datos.devoluciones.map(d => (
              <tr key={d.id} className="pid-row">
                <td className="prg-prod"><b>{d.numero}</b>{persona(d.emitida_por, d.emitida_en)}</td>
                <td className="left"><b>{d.orden_produccion.numero}</b></td>
                <td className="left">{d.mezcla.codigo} · {d.mezcla.nombre}</td>
                <td className="left">{d.motivo}</td>
                <td>{kg(d.kg)}</td><td>{kg(d.kg_recibidos)}</td>
                <td>{d.diferencia === null ? "—" : <Diferencia kg={d.diferencia} motivo={d.nota_cierre} />}</td>
                <td className="left"><span className={`pid-badge ${ESTADO_DEVOLUCION[d.estado].tono}`}>{ESTADO_DEVOLUCION[d.estado].label}</span><small className="mat-nota">{d.estado === "anulada" ? d.nota_cierre : persona(d.cerrada_por, d.cerrada_en)}</small></td>
                <td>
                  {d.estado === "pendiente" && (
                    <div className="prg-actions">
                      {datos.puede_recibir_devolucion && <button type="button" className="pid-btn mini blue" aria-label={`Recibir ${d.numero}`} onClick={() => setRecibir(d)}>Recibir</button>}
                      {datos.puede_devolver && <button type="button" className="pid-btn mini danger" aria-label={`Anular ${d.numero}`} onClick={() => { accion.reset(); setAnular(d); }}>Anular</button>}
                    </div>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {recibir && (
        <FormRecepcion
          titulo={`Recibir ${recibir.numero}`}
          subtitulo={`${recibir.orden_produccion.numero} · ${recibir.mezcla.nombre} · enviados ${kg(recibir.kg)} kg`}
          enviados={num(recibir.kg)}
          onRecibir={(cantidad, motivo) => materialesApi.recibirDevolucion(recibir.id, cantidad, motivo)}
          onCerrar={() => setRecibir(null)}
        />
      )}
      {anular && (
        <PedirMotivo
          titulo={`Anular ${anular.numero}`}
          detalle={`Los ${kg(anular.kg)} kg se quedan en Extrusión para el ID ${anular.orden_produccion.numero}.`}
          ocupado={accion.isPending}
          error={accion.error}
          onCerrar={() => setAnular(null)}
          onConfirmar={motivo => accion.mutate(() => materialesApi.anularDevolucion(anular.id, motivo), { onSuccess: () => setAnular(null) })}
        />
      )}
    </section>
  );
}

export function Distribucion() {
  const q = useDistribucion();
  if (q.isLoading) return <LoadingState message="Cargando distribución…" />;
  return (
    <>
      <Aviso error={q.error} />
      <PorEntregar gestiona={Boolean(q.data?.puede_gestionar)} />
      {q.data && <><Entregas datos={q.data} /><Consumo datos={q.data} /><Devoluciones datos={q.data} /></>}
    </>
  );
}
