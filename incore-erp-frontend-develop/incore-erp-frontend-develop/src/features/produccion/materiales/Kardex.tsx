/** Kardex de mezclas: existencias, movimientos y salida a un ID. */
import { useState, type FormEvent } from "react";

import { LoadingState } from "@/components/ui/States";
import { Ventana } from "../programacion/components/Reportes";
import { fmt, num } from "../programacion/programacion.model";
import { materialesApi, useAccion, useKardex, useNecesidades } from "./materiales.api";
import { fechaHora, leerNumero } from "./materiales.model";
import type { Existencia, FiltroKardex, Movimiento } from "./materiales.types";
import { Aviso, Campo, PedirMotivo } from "./partes";

const kg = (n: number | string | null) => fmt(n, 3);

function FormSalida({ existencia, onCerrar }: { existencia: Existencia; onCerrar: () => void }) {
  const accion = useAccion();
  const q = useNecesidades();
  const [id, setId] = useState("");
  const [cantidad, setCantidad] = useState("");
  const [observaciones, setObservaciones] = useState("");
  const ids = (q.data?.ids ?? []).filter(i => i.mezcla === existencia.mezcla.id && num(i.kg_por_suministrar) > 0);
  const elegido = ids.find(i => String(i.orden_produccion.id) === id);
  const maximo = elegido ? Math.min(num(elegido.kg_por_suministrar), num(existencia.saldo_kg)) : 0;
  const valor = leerNumero(cantidad);
  const excede = valor !== null && elegido !== undefined && valor > maximo;

  const enviar = (e: FormEvent) => {
    e.preventDefault();
    accion.mutate(() => materialesApi.salida(Number(id), String(valor), observaciones.trim()), { onSuccess: onCerrar });
  };

  return (
    <Ventana abierta onCerrar={onCerrar} titulo={`Salida de ${existencia.mezcla.nombre}`} subtitulo={`${existencia.mezcla.codigo} · saldo ${kg(existencia.saldo_kg)} kg`}>
      <form className="mat-form" onSubmit={enviar}>
        <Aviso error={accion.error ?? q.error} />
        {q.isLoading ? <p>Cargando…</p> : ids.length === 0 ? (
          <p>Ningún ID con esta mezcla necesita material hoy según la cola de Extrusión.</p>
        ) : (
          <>
            <Campo label="ID que recibe">
              <select
                className="pid-select"
                value={id}
                onChange={e => {
                  setId(e.target.value);
                  const i = ids.find(x => String(x.orden_produccion.id) === e.target.value);
                  setCantidad(i ? String(Math.min(num(i.kg_por_suministrar), num(existencia.saldo_kg))) : "");
                }}
              >
                <option value="">Elegir ID…</option>
                {ids.map(i => <option key={i.orden_produccion.id} value={i.orden_produccion.id}>{i.orden_produccion.numero} · {i.producto?.nombre ?? "Producto"} · necesita {kg(i.kg_por_suministrar)} kg</option>)}
              </select>
            </Campo>
            <Campo label="Kg"><input className="pid-input" inputMode="decimal" value={cantidad} onChange={e => setCantidad(e.target.value)} /></Campo>
            <Campo label="Observaciones"><input className="pid-input" maxLength={255} value={observaciones} onChange={e => setObservaciones(e.target.value)} /></Campo>
            {excede && <p className="eje-error">Máximo para este ID: {kg(maximo)} kg.</p>}
            <button type="submit" className="pid-btn blue" disabled={!elegido || !valor || excede || accion.isPending}>Registrar salida</button>
          </>
        )}
      </form>
    </Ventana>
  );
}

export function KardexMezclas() {
  const [filtro, setFiltro] = useState<FiltroKardex>({});
  const [salida, setSalida] = useState<Existencia | null>(null);
  const [anular, setAnular] = useState<Movimiento | null>(null);
  const accion = useAccion();
  const q = useKardex(filtro);
  if (q.isLoading) return <LoadingState message="Cargando kardex…" />;
  const d = q.data;
  const veCostos = Boolean(d?.puede_ver_costos);
  const pagina = filtro.pagina ?? 1;
  const paginas = Math.max(Math.ceil((d?.total ?? 0) / (d?.por_pagina ?? 1)), 1);
  const filtrar = (cambio: FiltroKardex) => setFiltro(Object.fromEntries(Object.entries({ ...filtro, pagina: undefined, ...cambio }).filter(([, v]) => v)));

  return (
    <>
      <Aviso error={q.error} />
      <section className="pid-card prg-card pid-scroll" aria-label="Existencias">
        <div className="prg-card-head"><h2>Existencias por mezcla</h2></div>
        <table className="pid-table prg-table">
          <thead><tr><th className="left">Código</th><th className="left">Mezcla</th><th>Saldo kg</th>{veCostos && <><th>Bs/kg promedio</th><th>Saldo Bs</th></>}<th /></tr></thead>
          <tbody>
            {!d?.existencias.length && <tr><td colSpan={6} className="pid-empty">Todavía no se finalizó ninguna preparada.</td></tr>}
            {d?.existencias.map(e => (
              <tr key={e.mezcla.id} className="pid-row">
                <td className="left"><b>{e.mezcla.codigo}</b></td>
                <td className="left">{e.mezcla.nombre}</td>
                <td><b>{kg(e.saldo_kg)}</b></td>
                {veCostos && <><td>{fmt(e.costo_kg, 4)}</td><td>{fmt(e.saldo_bs, 2)}</td></>}
                <td>
                  <div className="prg-actions">
                    <button type="button" className="pid-btn mini" onClick={() => filtrar({ mezcla: e.mezcla.id })}>Ver movimientos</button>
                    {d.puede_gestionar && num(e.saldo_kg) > 0 && <button type="button" className="pid-btn mini blue" aria-label={`Registrar salida de ${e.mezcla.codigo}`} onClick={() => setSalida(e)}>Registrar salida</button>}
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>

      <section className="pid-card prg-card mat-bloque" aria-label="Movimientos">
        <div className="prg-card-head"><h2>Movimientos</h2></div>
        <div className="eje-filtros">
          <Campo label="Mezcla">
            <select className="pid-select" value={filtro.mezcla ?? ""} onChange={e => filtrar({ mezcla: Number(e.target.value) })}>
              <option value="">Todas</option>
              {d?.existencias.map(e => <option key={e.mezcla.id} value={e.mezcla.id}>{e.mezcla.codigo} · {e.mezcla.nombre}</option>)}
            </select>
          </Campo>
          <Campo label="Desde"><input className="pid-input" type="date" value={filtro.desde ?? ""} onChange={e => filtrar({ desde: e.target.value })} /></Campo>
          <Campo label="Hasta"><input className="pid-input" type="date" value={filtro.hasta ?? ""} onChange={e => filtrar({ hasta: e.target.value })} /></Campo>
          <span className="mat-resumen">Entradas <b>{kg(d?.kg_entradas ?? 0)} kg</b> · Salidas <b>{kg(d?.kg_salidas ?? 0)} kg</b></span>
        </div>
        <div className="pid-scroll">
          <table className="pid-table prg-table">
            <thead><tr><th className="left">Fecha</th><th className="left">Mezcla</th><th className="left">Movimiento</th><th>Entrada kg</th><th>Salida kg</th>{veCostos && <><th>Bs/kg</th><th>Importe Bs</th></>}<th>Saldo kg</th>{veCostos && <th>Saldo Bs</th>}<th /></tr></thead>
            <tbody>
              {!d?.movimientos.length && <tr><td colSpan={10} className="pid-empty">No hay movimientos.</td></tr>}
              {d?.movimientos.map(m => (
                <tr key={m.id} className="pid-row">
                  <td className="left">{fechaHora(m.fecha)}</td>
                  <td className="left">{m.mezcla.codigo}</td>
                  <td className="prg-prod"><b>{m.referencia} · {m.tipo_label}{m.orden_produccion && ` ${m.orden_produccion.numero}`}</b>{[m.usuario, m.observaciones].filter(Boolean).join(" · ")}</td>
                  <td>{num(m.kg) > 0 ? kg(m.kg) : "—"}</td><td>{num(m.kg) < 0 ? kg(-num(m.kg)) : "—"}</td>
                  {veCostos && <><td>{fmt(m.costo_kg, 4)}</td><td>{fmt(m.importe_bs, 2)}</td></>}
                  <td>{kg(m.saldo_kg)}</td>{veCostos && <td>{fmt(m.saldo_bs, 2)}</td>}
                  <td>
                    {m.anulada ? <span className="pid-badge neutral">Anulada</span>
                      : m.tipo === "salida" && d.puede_gestionar && <button type="button" className="pid-btn mini danger" aria-label={`Anular ${m.referencia}`} onClick={() => { accion.reset(); setAnular(m); }}>Anular</button>}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {paginas > 1 && (
          <div className="prg-row mat-bloque">
            <button type="button" className="pid-btn mini" disabled={pagina <= 1} onClick={() => filtrar({ pagina: pagina - 1 })}>Anterior</button>
            <span>{pagina} de {paginas}</span>
            <button type="button" className="pid-btn mini" disabled={pagina >= paginas} onClick={() => filtrar({ pagina: pagina + 1 })}>Siguiente</button>
          </div>
        )}
      </section>
      {salida && <FormSalida existencia={salida} onCerrar={() => setSalida(null)} />}
      {anular && (
        <PedirMotivo
          titulo={`Anular ${anular.referencia}`}
          detalle={`Los ${kg(Math.abs(num(anular.kg)))} kg vuelven al saldo de ${anular.mezcla.nombre}.`}
          ocupado={accion.isPending}
          error={accion.error}
          onCerrar={() => setAnular(null)}
          onConfirmar={motivo => accion.mutate(() => materialesApi.anularSalida(anular.id, motivo), { onSuccess: () => setAnular(null) })}
        />
      )}
    </>
  );
}
