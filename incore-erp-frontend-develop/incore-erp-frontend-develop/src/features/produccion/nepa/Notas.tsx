/** Todas las NEPA, para buscarlas y abrir su hoja. */
import { LoadingState } from "@/components/ui/States";
import { kilos } from "../materiales/materiales.model";
import { Aviso, Campo } from "../materiales/partes";
import { useMovimientos } from "../wip/wip.api";
import { conKg, cuando, textoBultos } from "../wip/wip.model";
import type { FiltroMovimientos } from "../wip/wip.types";
import { Filtros } from "./Filtros";
import { clienteYPedido, estadoNota, type Busqueda } from "./nepa.model";

const VER: Array<{ id: string; label: string; filtro: FiltroMovimientos }> = [
  { id: "", label: "Todas", filtro: {} },
  { id: "camino", label: "Falta recibir", filtro: { estado: "en_transito" } },
  { id: "diferencia", label: "Con diferencia", filtro: { con_diferencia: 1 } },
  { id: "rechazadas", label: "Rechazadas", filtro: { estado: "devuelta" } },
];

export function Notas({ busqueda, onBuscar, onVerNota }: { busqueda: Busqueda; onBuscar: (busqueda: Busqueda) => void; onVerNota: (id: number) => void }) {
  const pagina = Number(busqueda.pagina) || 1;
  const elegido = VER.find(v => v.id === busqueda.ver) ?? VER[0];
  const q = useMovimientos({
    tipo: "nepa", ...elegido.filtro,
    ...(busqueda.q?.trim() && { busqueda: busqueda.q.trim() }), ...(busqueda.desde && { desde: busqueda.desde }), ...(busqueda.hasta && { hasta: busqueda.hasta }),
    ...(pagina > 1 && { pagina }),
  });
  const d = q.data;
  const paginas = Math.max(Math.ceil((d?.total ?? 0) / (d?.por_pagina ?? 1)), 1);
  const cambiar = (cambio: Busqueda) => onBuscar({ ...busqueda, pagina: undefined, ...cambio });

  return (
    <>
      <Aviso error={q.error} />
      <Filtros busqueda={busqueda} onBuscar={onBuscar} opciones={VER}>
        <div className="nepa-fechas">
          <Campo label="Desde"><input className="pid-input" type="date" max={busqueda.hasta} value={busqueda.desde ?? ""} onChange={e => cambiar({ desde: e.target.value })} /></Campo>
          <Campo label="Hasta"><input className="pid-input" type="date" min={busqueda.desde} value={busqueda.hasta ?? ""} onChange={e => cambiar({ hasta: e.target.value })} /></Campo>
        </div>
      </Filtros>
      {q.isLoading && <LoadingState message="Cargando notas…" />}
      {d && !d.movimientos.length && <p className="pid-card pid-empty">Ninguna nota coincide.</p>}
      <section className="wip-dos" aria-label="Notas NEPA">
        {d?.movimientos.map(e => {
          const estado = estadoNota(e);
          const bultos = textoBultos(e);
          return (
            <article key={e.id} className="pid-card mat-tarjeta dia-maquina">
              <div className="reg-linea"><b className="mat-nombre">{e.numero}</b><span className={`pid-badge ${estado.tono}`}>{estado.texto}</span></div>
              <div><b>{e.orden_produccion.numero}</b> · {e.producto || "Producto"}<small className="mat-nota">{clienteYPedido(e)}</small></div>
              <div className="wip-mueve">
                <span>
                  <b className="wip-kg">{e.kg_diferencia ? `${kilos(e.kg_recibidos!)} de ${conKg(e.kg)}` : conKg(e.kg)}</b>{bultos && ` en ${bultos}`}
                  <small className="mat-nota">{e.es_apertura ? "Saldo de apertura" : `Salió de ${e.origen}, ${cuando(e.entregada_en)}`}</small>
                </span>
                <button type="button" className="reg-enlace" aria-label={`Ver nota ${e.numero}`} onClick={() => onVerNota(e.id)}>Ver nota</button>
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
