/**
 * Pedidos e IDs — vista replicada del prototipo INCORE V0.52-T.1.
 *
 * Datos: `/comercial/pedidos/seguimiento-produccion/` (sin cambios en backend).
 * Se trae la cartera completa del rango de entrega elegido y el resto
 * (estado, riesgo, búsqueda, KPIs y paginación) se resuelve en el navegador.
 */
import { useMemo, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { ArrowLeft, RefreshCw } from "lucide-react";

import { useAuthStore } from "@/app/store/auth.store";
import { LoadingState } from "@/components/ui/States";
import { ejecucionApi } from "./ejecucion/ejecucion.api";
import { useAccionEjecucion } from "./ejecucion/ejecucion.hooks";
import { mensajeError } from "./programacion/programacion.model";
import { useCarteraPedidosIdsCompleta } from "./pedidos-ids.hooks";
import { AgregarIdModal } from "./pedidos-ids/AgregarIdModal";
import { NuevoPedidoModal } from "./pedidos-ids/NuevoPedidoModal";
import { CorteModal } from "./pedidos-ids/CorteModal";
import { EstadoKpis, RiesgoKpis } from "./pedidos-ids/PedidosIdsKpis";
import { PedidosIdsTabla } from "./pedidos-ids/PedidosIdsTabla";
import { RiskSignal } from "./pedidos-ids/RiskSignal";
import { generarPdfSeguimientoPedido } from "./pedidos-ids/pedidos-ids-pdf";
import {
  PERIODO_LABEL,
  TARJETAS_RIESGO,
  filtrarCartera,
  rangoEntrega,
  resumenPorEstado,
  resumenPorRiesgo,
  type EstadoFiltro,
  type PeriodoEntrega,
  type RiesgoFiltro,
} from "./pedidos-ids/pedidos-ids.model";
import type { PedidoIdsProducto } from "./pedidos-ids.types";
import "./pedidos-ids/pedidos-ids.css";

const PAGE_SIZES = [10, 25, 50] as const;

function hoyIso() {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

export default function PedidosIdsPage() {
  const navigate = useNavigate();
  const { id: routePedidoId } = useParams();
  const pedidoRuta = routePedidoId ? Number(routePedidoId) : undefined;

  const user = useAuthStore(state => state.user);
  const roles = useAuthStore(state => state.roles);
  const hasCreatePermission = useAuthStore(state => state.hasPermission("add_ordenproduccion"));
  const canCreateId = roles.some(role => role.name === "Jefe de Producción") || hasCreatePermission;
  const canChangeOrden = useAuthStore(state => state.hasPermission("change_ordenproduccion"));
  const canCrearRuta = roles.some(role => role.name === "Jefe de Producción") || canChangeOrden;
  const accionRuta = useAccionEjecucion();
  const rolPrincipal = roles[0]?.name;
  const nombreUsuario = [user?.first_name, user?.last_name].filter(Boolean).join(" ") || user?.username || "";

  // Filtros
  const [periodo, setPeriodo] = useState<PeriodoEntrega>("todos");
  const [rango, setRango] = useState<{ desde: string; hasta: string }>({ desde: "", hasta: "" });
  const [mostrarFinalizados, setMostrarFinalizados] = useState(true);
  const [estado, setEstado] = useState<EstadoFiltro>("todos");
  const [riesgo, setRiesgo] = useState<RiesgoFiltro>("");
  const [busqueda, setBusqueda] = useState("");
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState<number>(10);

  // Expansión
  const [expandedPedidos, setExpandedPedidos] = useState<Set<number>>(() => new Set(pedidoRuta ? [pedidoRuta] : []));
  const [expandedAreas, setExpandedAreas] = useState<Set<number>>(new Set());

  // Modales y mensajes
  const [agregarIdPara, setAgregarIdPara] = useState<number | null>(null);
  const [cortePara, setCortePara] = useState<PedidoIdsProducto | null>(null);
  const [nuevoPedidoOpen, setNuevoPedidoOpen] = useState(false);
  const [feedback, setFeedback] = useState("");

  const hoy = hoyIso();
  const params = useMemo(
    () => rangoEntrega(periodo, new Date(`${hoy}T00:00:00`), rango),
    [periodo, rango, hoy],
  );
  const { data, isLoading, isError, error, isFetching, refetch, dataUpdatedAt } = useCarteraPedidosIdsCompleta(params);

  const cartera = useMemo(() => {
    const all = data?.results ?? [];
    return pedidoRuta ? all.filter(p => p.id === pedidoRuta) : all;
  }, [data, pedidoRuta]);

  const kpisEstado = useMemo(() => resumenPorEstado(cartera), [cartera]);
  const kpisRiesgo = useMemo(() => resumenPorRiesgo(cartera), [cartera]);
  const visibles = useMemo(
    () => filtrarCartera(cartera, { estado, riesgo, busqueda, mostrarFinalizados }),
    [cartera, estado, riesgo, busqueda, mostrarFinalizados],
  );

  const pageCount = Math.max(1, Math.ceil(visibles.length / pageSize));
  const currentPage = Math.min(page, pageCount);
  const desde = (currentPage - 1) * pageSize;
  const pagina = visibles.slice(desde, desde + pageSize);
  const pedidoAgregarId = agregarIdPara === null ? null : cartera.find(p => p.id === agregarIdPara) ?? null;

  const resetPage = () => setPage(1);

  const togglePedido = (id: number) => {
    setExpandedPedidos(current => {
      const next = new Set(current);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  };

  const toggleArea = (id: number) => {
    setExpandedAreas(current => {
      const next = new Set(current);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  };

  const expandirTodo = (expand: boolean) => {
    setExpandedPedidos(expand ? new Set(pagina.map(p => p.id)) : new Set());
    if (!expand) setExpandedAreas(new Set());
  };

  const descargarPdf = (pedidoId: number, idId?: number) => {
    const pedido = cartera.find(p => p.id === pedidoId);
    if (!pedido) return;
    try {
      generarPdfSeguimientoPedido(pedido, { idId, generadoPor: nombreUsuario || undefined });
    } catch (cause) {
      setFeedback(cause instanceof Error ? `No se pudo generar el PDF: ${cause.message}` : "No se pudo generar el PDF.");
    }
  };

  if (isLoading) return <LoadingState message="Cargando cartera de pedidos e IDs…" />;

  const riesgoActivo = TARJETAS_RIESGO.find(t => t.riesgo === riesgo);
  const actualizado = dataUpdatedAt ? new Date(dataUpdatedAt).toLocaleTimeString("es-BO", { hour: "2-digit", minute: "2-digit" }) : "";

  return (
    <main className="pid mx-auto w-full max-w-[1600px]">
      <header className="pid-top">
        <div>
          <div className="pid-eyebrow">INCORE / Trazabilidad y control</div>
          <h1 className="pid-title">{pedidoRuta ? "Detalle de pedido e IDs" : "Pedidos e IDs"}</h1>
          <p className="pid-subtitle">Seguimiento comercial: productos, cantidades, entrega y avance por áreas</p>
        </div>
        <div className="pid-top-actions">
          {rolPrincipal && <span className="pid-chip">{rolPrincipal}</span>}
          <span className="pid-date-today">{hoy}</span>
          {pedidoRuta && (
            <button type="button" className="pid-btn" onClick={() => navigate("/produccion/pedidos-ids")}>
              <ArrowLeft /> Cartera
            </button>
          )}
          <button type="button" className="pid-btn" onClick={() => void refetch()} disabled={isFetching} title={actualizado ? `Última actualización ${actualizado}` : undefined}>
            <RefreshCw className={isFetching ? "pid-spin" : undefined} /> Actualizar
          </button>
        </div>
      </header>

      {isError && (
        <div className="pid-banner error" role="alert">
          No se pudo cargar la cartera. {(error as Error)?.message}
        </div>
      )}
      {accionRuta.error && (
        <div className="pid-banner error" role="alert">No se pudo crear la ruta. {mensajeError(accionRuta.error)}</div>
      )}
      {feedback && (
        <div className="pid-banner ok" role="status">
          {feedback}{" "}
          <button type="button" className="pid-link" onClick={() => setFeedback("")}>Cerrar</button>
        </div>
      )}

      <section className="pid-card pid-filter" aria-label="Filtros de entrega">
        <div className="pid-filter-row">
          <label className="pid-field-label" htmlFor="pid-periodo">Fecha de entrega</label>
          <select
            id="pid-periodo"
            className="pid-select"
            value={periodo}
            onChange={event => { setPeriodo(event.target.value as PeriodoEntrega); resetPage(); }}
          >
            {(Object.keys(PERIODO_LABEL) as PeriodoEntrega[]).map(key => (
              <option key={key} value={key}>{PERIODO_LABEL[key]}</option>
            ))}
          </select>
          {periodo === "rango" && (
            <span className="pid-range">
              Desde
              <input
                type="date"
                className="pid-input"
                aria-label="Entrega desde"
                value={rango.desde}
                max={rango.hasta || undefined}
                onChange={event => { setRango(r => ({ ...r, desde: event.target.value })); resetPage(); }}
              />
              Hasta
              <input
                type="date"
                className="pid-input"
                aria-label="Entrega hasta"
                value={rango.hasta}
                min={rango.desde || undefined}
                onChange={event => { setRango(r => ({ ...r, hasta: event.target.value })); resetPage(); }}
              />
            </span>
          )}
          <label className="pid-check">
            <input
              type="checkbox"
              checked={mostrarFinalizados}
              onChange={event => { setMostrarFinalizados(event.target.checked); resetPage(); }}
            />
            Mostrar finalizados
          </label>
        </div>
        <p className="pid-filter-note">
          Atrasado es una alerta de plazo; puede coexistir con Pendiente o En curso. Importes comerciales estimados.
        </p>
      </section>

      <EstadoKpis
        resumen={kpisEstado}
        seleccionado={estado}
        onSelect={value => { setEstado(value); resetPage(); }}
      />
      <RiesgoKpis
        resumen={kpisRiesgo}
        seleccionado={riesgo}
        onSelect={value => { setRiesgo(value); resetPage(); }}
      />

      <section className="pid-card pid-portfolio" aria-label="Cartera de pedidos">
        <div className="pid-toolbar">
          <h2>Cartera de pedidos</h2>
          <input
            className="pid-input"
            type="search"
            placeholder="Buscar pedido, cliente, ID o producto"
            aria-label="Buscar pedido, cliente, ID o producto"
            value={busqueda}
            onChange={event => { setBusqueda(event.target.value); resetPage(); }}
          />
          <select
            className="pid-select"
            aria-label="Filtrar por estado"
            value={estado}
            onChange={event => { setEstado(event.target.value as EstadoFiltro); resetPage(); }}
          >
            <option value="todos">Todos los estados</option>
            <option value="pendiente">Pendiente</option>
            <option value="en_curso">En curso</option>
            <option value="atrasado">Atrasado</option>
            <option value="finalizado">Finalizado</option>
          </select>
          <button type="button" className="pid-btn mini blue" onClick={() => setNuevoPedidoOpen(true)}>+ Nuevo pedido</button>
          <button type="button" className="pid-btn mini" onClick={() => expandirTodo(true)}>Expandir</button>
          <button type="button" className="pid-btn mini" onClick={() => expandirTodo(false)}>Contraer</button>
        </div>

        <div className="pid-legend">
          <span><RiskSignal riesgo="green" label="En plazo" />En plazo</span>
          <span><RiskSignal riesgo="yellow" label="Precaución" />Precaución</span>
          <span><RiskSignal riesgo="red" label="Riesgo alto" />Riesgo alto</span>
          <span><RiskSignal riesgo="late" label="Atraso crítico" />Atraso</span>
          <span><RiskSignal riesgo="none" label="Sin fecha" />Sin fecha</span>
          <span className="pid-legend-hint">Pulsa una tarjeta para filtrar. * Importe o peso parcial cuando faltan datos.</span>
          {riesgoActivo && (
            <span className="pid-risk-active">
              Filtro: <b>{riesgoActivo.titulo}</b>
              <button type="button" className="pid-btn mini" onClick={() => { setRiesgo(""); resetPage(); }}>Quitar filtro ×</button>
            </span>
          )}
        </div>

        {pagina.length === 0 ? (
          <div className="pid-scroll">
            <table className="pid-table"><tbody><tr><td className="pid-empty">
              {cartera.length === 0 ? "No hay pedidos confirmados en este rango de entrega." : "No hay pedidos para estos filtros."}
            </td></tr></tbody></table>
          </div>
        ) : (
          <PedidosIdsTabla
            pedidos={pagina}
            expandedPedidos={expandedPedidos}
            expandedAreas={expandedAreas}
            onTogglePedido={togglePedido}
            onToggleArea={toggleArea}
            onAgregarId={pedido => setAgregarIdPara(pedido.id)}
            onPdf={(pedido, idId) => descargarPdf(pedido.id, idId)}
            canCrearRuta={canCrearRuta}
            creandoRuta={accionRuta.isPending}
            onCorte={setCortePara}
            onCrearRuta={id => {
              setFeedback("");
              accionRuta.mutate(() => ejecucionApi.crearRuta(id.id), {
                onSuccess: () => setFeedback(`Ruta del ID ${id.numero} creada. Revisa las máquinas y apruébala en Ejecución.`),
              });
            }}
          />
        )}

        <div className="pid-foot">
          <span>
            {visibles.length === 0 ? "0 pedidos" : `${desde + 1}–${Math.min(desde + pageSize, visibles.length)} de ${visibles.length} pedidos`}
          </span>
          <div className="pid-pages">
            <button type="button" className="pid-btn mini" disabled={currentPage <= 1} onClick={() => setPage(currentPage - 1)}>Anterior</button>
            <b>{currentPage} / {pageCount}</b>
            <button type="button" className="pid-btn mini" disabled={currentPage >= pageCount} onClick={() => setPage(currentPage + 1)}>Siguiente</button>
            <select
              className="pid-select"
              aria-label="Pedidos por página"
              value={pageSize}
              onChange={event => { setPageSize(Number(event.target.value)); resetPage(); }}
            >
              {PAGE_SIZES.map(size => <option key={size} value={size}>{size}</option>)}
            </select>
          </div>
        </div>
        <div className="pid-footnote">
          * Unidades y kg terminados según lo aceptado por Almacenes (NEPA); las unidades se calculan con el peso producido; * junto a una cantidad indica datos
          parciales. El importe por ID se prorratea según su cantidad planificada. Alertas: días hasta la entrega y producción pendiente.
        </div>
      </section>

      <AgregarIdModal
        pedido={pedidoAgregarId}
        canCreate={canCreateId}
        onClose={() => setAgregarIdPara(null)}
        onCreated={mensaje => setFeedback(mensaje)}
      />
      {cortePara?.corte && (
        <CorteModal key={cortePara.id} producto={cortePara} corte={cortePara.corte} onClose={() => setCortePara(null)} onGuardado={setFeedback} />
      )}
      <NuevoPedidoModal open={nuevoPedidoOpen} onClose={() => setNuevoPedidoOpen(false)} />
    </main>
  );
}
