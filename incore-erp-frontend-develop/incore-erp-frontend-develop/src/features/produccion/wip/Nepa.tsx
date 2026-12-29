/** NEPA: la última área entrega el producto terminado y Almacenes lo recibe. */
import { useState } from "react";
import { Link } from "react-router-dom";

import { LoadingState } from "@/components/ui/States";
import { fechaHora } from "../ejecucion/ejecucion.model";
import { Aviso } from "../materiales/partes";
import { Hecho } from "../materiales/piezas";
import { fmt, num } from "../programacion/programacion.model";
import { VentanaAclarar, VentanaDevolver, VentanaEntregar, VentanaRecibir } from "./Ventanas";
import { useNepa } from "./wip.api";
import type { Entrega, ListoNepa } from "./wip.types";

type Abierta = { tipo: "entregar"; listo: ListoNepa } | { tipo: "recibir" | "rechazar" | "aclarar"; entrega: Entrega } | null;

const kg = (n: number | string | null) => `${fmt(n, 2)} kg`;
const total = (filas: Array<string | null>) => filas.reduce((s, n) => s + num(n), 0);

/** Kg que Almacenes ya aceptó del ID, sobre su objetivo. */
function Aceptado({ listo: l }: { listo: ListoNepa }) {
  const objetivo = num(l.kg_objetivo);
  const pct = objetivo ? Math.min((num(l.kg_aceptados) / objetivo) * 100, 100) : 0;
  return (
    <div className="wip-aceptado">
      {objetivo > 0 && <div className="pid-track" role="progressbar" aria-label={`Aceptado de ${l.orden_produccion.numero}`} aria-valuenow={Math.round(pct)} aria-valuemin={0} aria-valuemax={100}><i className={pct >= 100 ? "done" : ""} style={{ width: `${pct}%` }} /></div>}
      <span>{fmt(l.kg_aceptados, 2)}{objetivo > 0 && ` de ${fmt(l.kg_objetivo, 2)}`} kg</span>
      {num(l.kg_en_transito) > 0 && <small>{kg(l.kg_en_transito)} por recibir</small>}
    </div>
  );
}

export function Nepa() {
  const q = useNepa();
  const [abierta, setAbierta] = useState<Abierta>(null);
  const [mensaje, setMensaje] = useState("");
  if (q.isLoading) return <LoadingState message="Cargando entregas a Almacenes…" />;
  const d = q.data;
  if (!d) return <Aviso error={q.error} />;
  const abrir = (ventana: Abierta) => { setMensaje(""); setAbierta(ventana); };
  const cierre = { onCerrar: () => setAbierta(null), onHecho: setMensaje };

  return (
    <>
      <Aviso error={q.error} />
      <Hecho mensaje={mensaje} />

      <section className="pid-card prg-card pid-scroll" aria-label="Por entregar a Almacenes">
        <div className="prg-card-head">
          <h2>1. Producción entrega</h2>
          {!!d.listos.length && <span>{kg(total(d.listos.map(l => l.kg)))} por entregar</span>}
        </div>
        <table className="pid-table prg-table nepa-tabla">
          <thead><tr><th className="left">ID</th><th className="left">Producto</th><th className="left">Sale de</th><th className="left">Aceptado por Almacenes</th><th>Por entregar</th><th /></tr></thead>
          <tbody>
            {!d.listos.length && <tr><td colSpan={6} className="pid-empty">No hay producto terminado por entregar.</td></tr>}
            {d.listos.map(l => (
              <tr key={`${l.operacion}-${l.area_origen ?? ""}`} className="pid-row">
                <td className="prg-prod"><b><Link className="pid-link" to={`/produccion/ejecucion?id=${l.orden_produccion.id}`}>{l.orden_produccion.numero}</Link></b>{l.pedido}</td>
                <td className="prg-prod"><b>{l.producto || "Producto"}</b>{l.cliente}</td>
                <td className="prg-prod" data-t="Sale de"><b>{l.origen}</b>{l.area_origen ? "Fuera de la ruta" : ""}</td>
                <td className="left" data-t="Aceptado por Almacenes"><Aceptado listo={l} /></td>
                <td data-t="Por entregar"><b>{l.kg === null ? "Pesar" : kg(l.kg)}</b></td>
                <td><div className="prg-actions">
                  {d.puede_ejecutar && <button type="button" className="pid-btn blue" aria-label={`Entregar ${l.orden_produccion.numero}${l.area_origen ? ` desde ${l.origen}` : ""}`} onClick={() => abrir({ tipo: "entregar", listo: l })}>Entregar</button>}
                </div></td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>

      <section className="pid-card prg-card pid-scroll mat-bloque" aria-label="Por recibir en Almacenes">
        <div className="prg-card-head">
          <h2>2. Almacenes recibe</h2>
          {!!d.en_transito.length && <span>{kg(total(d.en_transito.map(e => e.kg)))} por recibir</span>}
        </div>
        <table className="pid-table prg-table nepa-tabla">
          <thead><tr><th className="left">NEPA</th><th className="left">ID</th><th className="left">Entregó</th><th className="left">Calidad</th><th>Entregado</th><th /></tr></thead>
          <tbody>
            {!d.en_transito.length && <tr><td colSpan={6} className="pid-empty">No hay entregas por recibir.</td></tr>}
            {d.en_transito.map(e => (
              <tr key={e.id} className="pid-row">
                <td className="prg-prod"><b>{e.numero}</b>{e.observaciones}</td>
                <td className="prg-prod"><b>{e.orden_produccion.numero}</b>{e.cliente}</td>
                <td className="prg-prod" data-t="Entregó"><b>{e.entregada_por}</b>{e.origen} · {fechaHora(e.entregada_en)}</td>
                <td className="left" data-t="Calidad">{e.calidad_por || "—"}</td>
                <td data-t="Entregado"><b>{kg(e.kg)}</b></td>
                <td><div className="prg-actions">
                  {d.puede_ejecutar && (
                    <>
                      <button type="button" className="pid-btn" aria-label={`Rechazar ${e.numero}`} onClick={() => abrir({ tipo: "rechazar", entrega: e })}>Rechazar</button>
                      <button type="button" className="pid-btn blue" aria-label={`Recibir ${e.numero}`} onClick={() => abrir({ tipo: "recibir", entrega: e })}>Recibir</button>
                    </>
                  )}
                </div></td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>

      {!!d.diferencias.length && (
        <section className="pid-card prg-card pid-scroll mat-bloque" aria-label="Diferencias por aclarar">
          <div className="prg-card-head">
            <h2>Diferencias por aclarar</h2>
            <span className="mat-falta">{kg(total(d.diferencias.map(e => e.kg_diferencia)))}</span>
          </div>
          <table className="pid-table prg-table nepa-tabla">
            <thead><tr><th className="left">NEPA</th><th className="left">ID</th><th className="left">Motivo al recibir</th><th>Entregado</th><th>Recibido</th><th>Falta</th><th /></tr></thead>
            <tbody>
              {d.diferencias.map(e => (
                <tr key={e.id} className="pid-row">
                  <td className="left"><b>{e.numero}</b></td>
                  <td className="prg-prod"><b>{e.orden_produccion.numero}</b>{e.cliente}</td>
                  <td className="prg-prod" data-t="Motivo al recibir"><b>{e.motivo}</b>{e.cerrada_por} · {fechaHora(e.cerrada_en)}</td>
                  <td data-t="Entregado">{kg(e.kg)}</td>
                  <td data-t="Recibido">{kg(e.kg_recibidos)}</td>
                  <td data-t="Falta"><b className="mat-falta">{kg(e.kg_diferencia)}</b></td>
                  <td><div className="prg-actions">
                    {d.puede_ejecutar && <button type="button" className="pid-btn" aria-label={`Aclarar ${e.numero}`} onClick={() => abrir({ tipo: "aclarar", entrega: e })}>Aclarar</button>}
                  </div></td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )}

      {abierta?.tipo === "entregar" && <VentanaEntregar listo={abierta.listo} {...cierre} />}
      {abierta?.tipo === "recibir" && <VentanaRecibir entrega={abierta.entrega} {...cierre} />}
      {abierta?.tipo === "rechazar" && <VentanaDevolver entrega={abierta.entrega} {...cierre} />}
      {abierta?.tipo === "aclarar" && <VentanaAclarar entrega={abierta.entrega} {...cierre} />}
    </>
  );
}
