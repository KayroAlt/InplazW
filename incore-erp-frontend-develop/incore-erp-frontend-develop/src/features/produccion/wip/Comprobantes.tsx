/** Todos los traspasos entre áreas, para buscarlos y abrir su comprobante. */
import { LoadingState } from "@/components/ui/States";
import { Aviso, Campo } from "../materiales/partes";
import type { Abrir } from "./PasarMaterial";
import { useMovimientos } from "./wip.api";
import { conKg, cuando, estadoTraspaso, textoBultos } from "./wip.model";
import type { FiltroMovimientos } from "./wip.types";

const FILTROS: Array<{ id: string; label: string; filtro: FiltroMovimientos }> = [
  { id: "", label: "Todos", filtro: {} },
  { id: "camino", label: "Falta recibir", filtro: { estado: "en_transito" } },
  { id: "diferencia", label: "Con diferencia", filtro: { con_diferencia: 1 } },
  { id: "devueltos", label: "Devueltos", filtro: { estado: "devuelta" } },
  { id: "merma", label: "Desperdicio fuera de la ruta", filtro: { estado: "baja" } },
];

/** Lo que se busca, tal como va en la dirección de la página. */
export type Busqueda = Partial<Record<"q" | "ver" | "desde" | "hasta" | "pagina", string>>;

export function Comprobantes({ busqueda, onBuscar, onVerComprobante, onVerId }: { busqueda: Busqueda; onBuscar: (busqueda: Busqueda) => void } & Abrir) {
  const pagina = Number(busqueda.pagina) || 1;
  const elegido = FILTROS.find(f => f.id === busqueda.ver) ?? FILTROS[0];
  const q = useMovimientos({
    tipo: "areas", ...elegido.filtro,
    ...(busqueda.q?.trim() && { busqueda: busqueda.q.trim() }), ...(busqueda.desde && { desde: busqueda.desde }), ...(busqueda.hasta && { hasta: busqueda.hasta }),
    ...(pagina > 1 && { pagina }),
  });
  const d = q.data;
  const paginas = Math.max(Math.ceil((d?.total ?? 0) / (d?.por_pagina ?? 1)), 1);
  const cambiar = (cambio: Busqueda) => onBuscar({ ...busqueda, pagina: undefined, ...cambio });

  return (
    <>
      <Aviso error={q.error} />
      <div className="wip-buscar">
        <Campo label="Buscar"><input className="pid-input" type="search" placeholder="ID, número, producto, cliente o área" value={busqueda.q ?? ""} onChange={e => cambiar({ q: e.target.value })} /></Campo>
        <Campo label="Desde"><input className="pid-input" type="date" max={busqueda.hasta} value={busqueda.desde ?? ""} onChange={e => cambiar({ desde: e.target.value })} /></Campo>
        <Campo label="Hasta"><input className="pid-input" type="date" min={busqueda.desde} value={busqueda.hasta ?? ""} onChange={e => cambiar({ hasta: e.target.value })} /></Campo>
      </div>
      <div className="reg-chips" role="group" aria-label="Mostrar">
        {FILTROS.map(f => <button key={f.id} type="button" className={`reg-chip${f === elegido ? " sel" : ""}`} aria-pressed={f === elegido} onClick={() => cambiar({ ver: f.id })}>{f.label}</button>)}
      </div>
      {q.isLoading && <LoadingState message="Cargando comprobantes…" />}
      {d && !d.movimientos.length && <p className="pid-card pid-empty">Ningún comprobante coincide.</p>}
      <section className="wip-dos" aria-label="Comprobantes">
        {d?.movimientos.map(e => {
          const estado = estadoTraspaso(e);
          const { id, numero } = e.orden_produccion;
          return (
            <article key={e.id} className="pid-card mat-tarjeta dia-maquina">
              <div className="reg-linea"><b className="mat-nombre">{e.numero}</b><span className={`pid-badge ${estado.tono}`}>{estado.texto}</span></div>
              <div className="mat-detalle"><b>{numero}</b> · {e.producto || "Producto"}{e.cliente && ` · ${e.cliente}`}<small className="mat-nota">{e.es_apertura ? "Saldo de apertura" : cuando(e.entregada_en)}</small></div>
              <div><b>{e.origen} → {e.destino}</b><br /><b className="wip-kg">{e.kg_diferencia ? `${conKg(e.kg)} entregados, ${conKg(e.kg_recibidos)} recibidos` : conKg(e.kg)}</b>{textoBultos(e) && ` en ${textoBultos(e)}`}</div>
              <div className="mat-enlaces">
                <button type="button" className="reg-enlace" aria-label={`Ver comprobante ${e.numero}`} onClick={() => onVerComprobante(e.id)}>Ver comprobante</button>
                <button type="button" className="reg-enlace" aria-label={`Recorrido de ${numero}, desde ${e.numero}`} onClick={() => onVerId(id)}>Recorrido de {numero}</button>
              </div>
            </article>
          );
        })}
      </section>
      {paginas > 1 && (
        <div className="dia-botones wip-paginas">
          <button type="button" className="reg-boton" disabled={pagina <= 1} onClick={() => cambiar({ pagina: String(pagina - 1) })}>Anterior</button>
          <span>{pagina} de {paginas}</span>
          <button type="button" className="reg-boton" disabled={pagina >= paginas} onClick={() => cambiar({ pagina: String(pagina + 1) })}>Siguiente</button>
        </div>
      )}
    </>
  );
}
