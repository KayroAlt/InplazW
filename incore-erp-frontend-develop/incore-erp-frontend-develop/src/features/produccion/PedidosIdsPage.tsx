import { Fragment, useMemo, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, ArrowLeft, ChevronDown, ChevronRight, CircleCheck, Clock3, Factory, Package, RefreshCw, Search, Tag } from "lucide-react";

import { Card } from "@/components/ui/Card";
import { useAuthStore } from "@/app/store/auth.store";
import Button from "@/components/ui/Button";
import Badge from "@/components/ui/Badge";
import { PageHeader } from "@/components/ui/PageHeader";
import { LoadingState } from "@/components/ui/States";
import { ordenesTrabajoApi } from "@/features/produccion/ordenes-trabajo-api";
import { useCarteraPedidosIds } from "./pedidos-ids.hooks";
import type { PedidoIdProduccion, PedidoIdsFiltro, PedidoIdsFase, PedidoIdsParams, PedidoIdsPedido, PedidoIdsProducto, PedidoIdsResponse } from "./pedidos-ids.types";

const PAGE_SIZE = 20;
const PRIMARY_CARDS: Array<{ id: PedidoIdsFiltro; label: string; summaryKey: keyof PedidoIdsResponse["resumen"]; icon: typeof Package }> = [
  { id: "", label: "Pedidos", summaryKey: "pedidos", icon: Package },
  { id: "en_curso", label: "En curso", summaryKey: "en_curso", icon: Factory },
  { id: "atrasados", label: "Atrasados", summaryKey: "atrasados", icon: AlertTriangle },
  { id: "finalizados", label: "Finalizados", summaryKey: "finalizados", icon: CircleCheck },
];
const ALERT_CARDS: Array<{ id: PedidoIdsFiltro; label: string; summaryKey: keyof PedidoIdsResponse["resumen"]; icon: typeof Package }> = [
  { id: "en_plazo", label: "En plazo", summaryKey: "en_plazo", icon: Clock3 },
  { id: "riesgo_atraso", label: "En riesgo de atraso", summaryKey: "riesgo_atraso", icon: AlertTriangle },
  { id: "riesgo_critico", label: "Riesgo crítico", summaryKey: "riesgo_critico", icon: AlertTriangle },
];

function formatDate(value?: string | null) {
  if (!value) return "Sin fecha";
  const parsed = new Date(value);
  return Number.isNaN(parsed.getTime()) ? "Sin fecha" : parsed.toLocaleDateString("es-BO", { day: "2-digit", month: "short", year: "numeric" });
}

function amount(value: string | number) {
  return Number(value || 0).toLocaleString("es-BO", { maximumFractionDigits: 2 });
}

function metric(value: string | number | null | undefined, suffix = "") {
  return value === null || value === undefined ? "—" : `${amount(value)}${suffix}`;
}

function productionLabel(pedido: PedidoIdsPedido) {
  if (pedido.indicadores.finalizado) return "Finalizado";
  return pedido.indicadores.en_curso ? "En curso" : "Pendiente";
}

function seguimientoLabel(pedido: PedidoIdsPedido) {
  if (pedido.indicadores.finalizado) return "Finalizado";
  if (pedido.indicadores.atrasado) return "Atrasado";
  if (pedido.indicadores.riesgo_critico) return "Riesgo crítico";
  if (pedido.indicadores.riesgo_atraso) return "En riesgo";
  if (pedido.indicadores.sin_fecha) return "Sin fecha";
  if (pedido.indicadores.preventivo) return "En plazo · preventivo";
  if (pedido.indicadores.en_curso) return "En curso";
  return "En plazo";
}

function deliverySignal(pedido: PedidoIdsPedido) {
  if (pedido.indicadores.finalizado) return null;
  if (pedido.indicadores.atrasado || pedido.indicadores.riesgo_critico) {
    return { color: "text-destructive", label: seguimientoLabel(pedido) };
  }
  if (pedido.indicadores.riesgo_atraso || pedido.indicadores.preventivo) {
    return { color: "text-amber-600 dark:text-amber-400", label: seguimientoLabel(pedido) };
  }
  if (pedido.indicadores.sin_fecha) {
    return { color: "text-muted-foreground", label: "Sin fecha" };
  }
  return { color: "text-emerald-600 dark:text-emerald-400", label: "En plazo" };
}

function DeliverySignalIcon({ pedido }: { pedido: PedidoIdsPedido }) {
  const signal = deliverySignal(pedido);
  if (!signal) return null;
  return <AlertTriangle className={`h-3.5 w-3.5 shrink-0 ${signal.color}`} role="img" aria-label={`Estado de entrega: ${signal.label}`} title={`Estado de entrega: ${signal.label}`} />;
}

function DeliverySignalText({ pedido }: { pedido: PedidoIdsPedido }) {
  const signal = deliverySignal(pedido);
  if (!signal) return null;
  return <div className="text-[14px] leading-3"><span className="text-muted-foreground">Entrega · </span><span className={signal.color}>{signal.label}</span></div>;
}

function Progress({ value, compact = false }: { value: number; compact?: boolean }) {
  return <div className={compact ? "min-w-20" : "min-w-24"}>
    <div className="mb-1 flex items-center justify-between gap-2 text-xs"><span>{compact ? "" : "Avance"}</span><span>{value.toFixed(1)}%</span></div>
    <div className="h-2 overflow-hidden rounded-full bg-secondary"><div className="h-full rounded-full bg-primary transition-all" style={{ width: `${Math.max(0, Math.min(value, 100))}%` }} /></div>
  </div>;
}

function PhaseTable({ id }: { id: PedidoIdProduccion }) {
  const phases = id.fases;
  if (!phases.length) return <p className="p-3 text-sm text-muted-foreground">Ruta productiva aún sin definir. No hay avance por área para mostrar.</p>;
  return <div className="overflow-x-auto">
    <table className="w-full min-w-[650px] text-left text-xs">
      <thead className="bg-secondary/40 text-muted-foreground"><tr><th className="px-3 py-2">Área</th><th className="px-3 py-2 text-right">Objetivo kg*</th><th className="px-3 py-2 text-right">Hecho kg*</th><th className="px-3 py-2 text-right">Restante kg*</th><th className="px-3 py-2">Avance</th><th className="px-3 py-2">Estado</th></tr></thead>
      <tbody className="divide-y divide-border">{phases.map(phase => {
        const hasRealRecord = id.operaciones.some(operation => operation.fase === phase.nombre && (
          Number(operation.cantidad_producida) > 0 || operation.fecha_inicio_real || operation.fecha_fin_real || operation.resultados.length > 0
        ));
        return <tr key={phase.clave}>
          <td className="px-3 py-2 font-medium">{phase.nombre}</td><td className="px-3 py-2 text-right tabular-nums">{metric(phase.objetivo)}</td><td className="px-3 py-2 text-right tabular-nums">{hasRealRecord ? metric(phase.producido) : "Sin registro"}</td><td className="px-3 py-2 text-right tabular-nums">{hasRealRecord ? metric(phase.pendiente) : "Sin registro"}</td>
          <td className="px-3 py-2">{hasRealRecord ? <Progress value={phase.avance} compact /> : <span className="text-muted-foreground">Sin registro</span>}</td><td className="px-3 py-2"><Badge variant={!hasRealRecord ? "outline" : phase.estado === "completada" ? "success" : phase.estado === "en_proceso" ? "info" : "outline"}>{hasRealRecord ? phase.estado.replaceAll("_", " ") : "Sin registro"}</Badge></td>
        </tr>;
      })}</tbody>
    </table>
    <p className="px-3 py-2 text-[11px] text-muted-foreground">* Se muestran los valores de fase recibidos por la pantalla; la API no entrega una unidad de medida específica para cada fase.</p>
  </div>;
}

function MetricCard({ item, data, selected, onSelect, tone = "default" }: {
  item: (typeof PRIMARY_CARDS)[number];
  data?: PedidoIdsResponse;
  selected: boolean;
  onSelect: () => void;
  tone?: "default" | "green" | "amber" | "red";
}) {
  const Icon = item.icon;
  const values = data?.resumen[item.summaryKey];
  const toneClass = tone === "green" ? "text-emerald-700 dark:text-emerald-400" : tone === "amber" ? "text-amber-700 dark:text-amber-400" : tone === "red" ? "text-destructive" : "text-foreground";
  return <button type="button" onClick={onSelect} aria-pressed={selected} className={`rounded-xl text-left transition ${selected ? "ring-2 ring-primary" : ""}`}>
    <Card className="h-full p-3 hover:border-primary/50 sm:p-4"><div className="flex items-center justify-between gap-2 text-muted-foreground"><span className="text-xs font-medium sm:text-sm">{item.label}</span><Icon className="h-4 w-4 shrink-0" /></div>
      <div className={`mt-1 text-2xl font-semibold sm:text-3xl ${toneClass}`}>{values?.pedidos ?? 0}</div>
      <div className="mt-1 space-y-0.5 text-[11px] leading-4 text-muted-foreground"><div>{values?.ids ?? 0} IDs · {metric(values?.kg_objetivo, " kg")}{values?.kg_objetivo_completo === false ? " · parcial" : ""}</div>{(values?.detalles_sin_kg ?? 0) > 0 && <div></div>}<div>{metric(values?.importe_bs, " Bs")}</div></div>
    </Card>
  </button>;
}

export default function PedidosIdsPage() {
  const navigate = useNavigate();
  const { id: routePedidoId } = useParams();
  const pedidoId = routePedidoId ? Number(routePedidoId) : undefined;
  const roles = useAuthStore(state => state.roles);
  const hasCreatePermission = useAuthStore(state => state.hasPermission("add_ordenproduccion"));
  const canCreateId = roles.some(role => role.name === "Jefe de Producción") || hasCreatePermission;
  const queryClient = useQueryClient();
  const [search, setSearch] = useState("");
  const [desde, setDesde] = useState("");
  const [hasta, setHasta] = useState("");
  const [estadoPedido, setEstadoPedido] = useState("");
  const [filtro, setFiltro] = useState<PedidoIdsFiltro>("");
  const [page, setPage] = useState(1);
  const [expanded, setExpanded] = useState<number | null>(null);
  const [expandedAreas, setExpandedAreas] = useState<Set<number>>(new Set());
  const [cantidadPorDetalle, setCantidadPorDetalle] = useState<Record<number, string>>({});
  const [feedback, setFeedback] = useState("");

  const expandedPedidoId = pedidoId ?? expanded;
  const params: PedidoIdsParams = useMemo(() => ({
    search: search.trim() || undefined,
    desde: desde || undefined,
    hasta: hasta || undefined,
    estado_pedido: estadoPedido || undefined,
    filtro: filtro || undefined,
    pedido_id: pedidoId,
    page,
  }), [search, desde, hasta, estadoPedido, filtro, pedidoId, page]);
  const { data, isLoading, isError, error, isFetching, refetch } = useCarteraPedidosIds(params);
  const createId = useMutation({
    mutationFn: ({ producto, cantidad }: { producto: PedidoIdsProducto; cantidad: number }) =>
      ordenesTrabajoApi.crearDesdePedido(producto.id, "ID creado desde Pedidos e IDs", cantidad),
    onSuccess: async response => {
      setFeedback(response.mensaje || `Se generó el ID ${response.numero_orden}.`);
      await queryClient.invalidateQueries({ queryKey: ["produccion", "pedidos-ids"] });
      await queryClient.invalidateQueries({ queryKey: ["ordenes-trabajo"] });
    },
    onError: (cause: unknown) => setFeedback(cause instanceof Error ? cause.message : "No se pudo generar el ID."),
  });
  const orders = data?.results ?? [];
  const pageCount = Math.max(1, Math.ceil((data?.count ?? 0) / PAGE_SIZE));

  function toggleArea(id: number) {
    setExpandedAreas(current => {
      const next = new Set(current);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  }

  function togglePedido(id: number) {
    if (expandedPedidoId === id) {
      if (pedidoId) navigate("/produccion/pedidos-ids");
      setExpanded(null);
      setExpandedAreas(new Set());
      return;
    }
    setExpanded(id);
    setExpandedAreas(new Set());
  }

  if (isLoading) return <LoadingState message="Cargando cartera de pedidos e IDs…" />;

  return <main className="mx-auto w-full max-w-[1600px] space-y-5 text-foreground">
    <PageHeader
      title={pedidoId ? "Detalle de pedido e IDs" : "Pedidos e IDs"}
      subtitle="Seguimiento comercial: productos, cantidades, entrega y avance por áreas."
      breadcrumb={[{ label: "Producción" }, { label: "Pedidos e IDs", onClick: () => navigate("/produccion/pedidos-ids") }]}
      actions={<div className="flex gap-2">{pedidoId && <Button variant="outline" onClick={() => navigate("/produccion/pedidos-ids")}><ArrowLeft className="h-4 w-4" />Cartera</Button>}<Button variant="outline" onClick={() => void refetch()} disabled={isFetching}><RefreshCw className={`h-4 w-4 ${isFetching ? "animate-spin" : ""}`} />Actualizar</Button></div>}
    />

    {isError && <div role="alert" className="rounded-lg border border-destructive/30 bg-destructive/5 p-4 text-sm text-destructive">No se pudo cargar la cartera. {(error as Error)?.message}</div>}
    {feedback && <div role="status" className="rounded-lg border border-border bg-card p-3 text-sm">{feedback}</div>}

    <section aria-label="Pedidos de la cartera" className="grid grid-cols-2 gap-3 lg:grid-cols-4">
      {PRIMARY_CARDS.map((item, index) => <MetricCard key={item.label} item={item} data={data} selected={filtro === item.id} onSelect={() => { setFiltro(item.id); setPage(1); }} tone={index === 1 ? "green" : index === 2 ? "amber" : index === 3 ? "default" : "default"} />)}
    </section>
    <section aria-label="Alertas de entrega" className="grid grid-cols-1 gap-3 sm:grid-cols-3">
      {ALERT_CARDS.map((item, index) => <MetricCard key={item.label} item={item} data={data} selected={filtro === item.id} onSelect={() => { setFiltro(item.id); setPage(1); }} tone={index === 0 ? "green" : index === 1 ? "amber" : "red"} />)}
    </section>

    <Card className="overflow-hidden">
      <div className="flex flex-col gap-3 border-b border-border p-4 xl:flex-row xl:items-end xl:justify-between">
        <div><h2 className="font-semibold">Cartera de pedidos</h2><p className="mt-1 text-xs text-muted-foreground">Los pedidos provienen de Comercial. El seguimiento productivo usa los registros reales disponibles.</p></div>
        <div className="grid gap-2 sm:grid-cols-2 xl:grid-cols-5">
          <label className="flex h-10 items-center gap-2 rounded-md border border-border px-3"><Search className="h-4 w-4 text-muted-foreground" /><input value={search} onChange={event => { setSearch(event.target.value); setPage(1); }} placeholder="Pedido, cliente, producto o ID" className="w-full bg-transparent text-sm outline-none" /></label>
          <select value={estadoPedido} onChange={event => { setEstadoPedido(event.target.value); setPage(1); }} className="h-10 rounded-md border border-border bg-background px-3 text-sm"><option value="">Todos los estados de pedido</option><option value="confirmado">Confirmado</option><option value="habilitado_produccion">Habilitado producción</option><option value="en_produccion">En producción</option><option value="finalizado">Finalizado</option></select>
          <select value={filtro} onChange={event => { setFiltro(event.target.value as PedidoIdsFiltro); setPage(1); }} className="h-10 rounded-md border border-border bg-background px-3 text-sm"><option value="">Todos los seguimientos</option><option value="en_curso">En curso</option><option value="atrasados">Atrasados</option><option value="finalizados">Finalizados</option><option value="en_plazo">En plazo</option><option value="riesgo_atraso">En riesgo de atraso</option><option value="riesgo_critico">Riesgo crítico</option><option value="sin_fecha">Sin fecha</option></select>
          <label className="flex h-10 items-center gap-2 rounded-md border border-border px-3 text-xs text-muted-foreground">Entrega desde<input type="date" value={desde} onChange={event => { setDesde(event.target.value); setPage(1); }} className="min-w-0 bg-transparent text-sm text-foreground" /></label>
          <label className="flex h-10 items-center gap-2 rounded-md border border-border px-3 text-xs text-muted-foreground">Hasta<input type="date" value={hasta} onChange={event => { setHasta(event.target.value); setPage(1); }} className="min-w-0 bg-transparent text-sm text-foreground" /></label>
        </div>
      </div>
      <div className="flex flex-wrap gap-x-4 gap-y-1 border-b border-border bg-secondary/20 px-4 py-2 text-[11px] text-muted-foreground"><span><i className="mr-1 inline-block h-2 w-2 rounded-full bg-destructive" />Atrasado / crítico</span><span><i className="mr-1 inline-block h-2 w-2 rounded-full bg-amber-500" />Riesgo preventivo</span><span>Producción y cumplimiento son estados independientes.</span></div>

      <div className="overflow-x-auto">
        <table className="w-full min-w-[1120px] text-left text-sm">
          <thead className="bg-secondary/50 text-xs uppercase text-muted-foreground">
            <tr><th rowSpan={2} className="px-3 py-2">Pedido / cliente</th><th rowSpan={2} className="px-3 py-2 text-center">Entrega<br />Días restantes</th><th rowSpan={2} className="px-3 py-2">Estado</th><th rowSpan={2} className="px-3 py-2">Avance</th><th rowSpan={2} className="px-3 py-2 text-center">ID</th><th colSpan={2} className="border-x border-border px-3 py-2 text-center">Kilogramos</th><th colSpan={2} className="border-r border-border px-3 py-2 text-center">Unidades*</th><th rowSpan={2} className="px-3 py-2 text-right">Importe Bs</th><th rowSpan={2} className="px-3 py-2 text-right">Acciones</th></tr>
            <tr><th className="px-3 py-2 text-right">Objetivo</th><th className="px-3 py-2 text-right">PT / pend.</th><th className="px-3 py-2 text-right">Objetivo</th><th className="px-3 py-2 text-right">PT / pend.</th></tr>
          </thead>
          <tbody className="divide-y divide-border">
            {orders.map(pedido => <Fragment key={pedido.id}>
              <tr className="hover:bg-secondary/20">
                <td className="px-3 py-3"><div className="flex items-center gap-2"><Button size="sm" variant="ghost" aria-label={`${expandedPedidoId === pedido.id ? "Contraer" : "Expandir"} pedido ${pedido.numero}`} aria-expanded={expandedPedidoId === pedido.id} onClick={() => togglePedido(pedido.id)}>{expandedPedidoId === pedido.id ? <ChevronDown className="h-4 w-4" /> : <ChevronRight className="h-4 w-4" />}</Button><div><div className="font-semibold">{pedido.numero}</div><div className="flex items-center gap-1 text-xs text-muted-foreground"><span>{pedido.cliente}</span><DeliverySignalIcon pedido={pedido} /></div><DeliverySignalText pedido={pedido} /></div></div></td>
                <td className="px-3 py-3 text-center"><div>{formatDate(pedido.fecha_entrega)}</div><div className="text-xs text-muted-foreground">{pedido.dias_para_entrega === null ? "Sin fecha" : pedido.dias_para_entrega < 0 ? `${Math.abs(pedido.dias_para_entrega)} días de atraso` : `${pedido.dias_para_entrega} días`}</div></td>
                <td className="px-3 py-3"><div className="flex flex-col items-start gap-1"><div className="flex flex-wrap items-center gap-1"><span className="text-[9px] uppercase tracking-wide text-muted-foreground">Producción</span><Badge variant={pedido.indicadores.en_curso ? "info" : pedido.indicadores.finalizado ? "success" : "outline"}>{productionLabel(pedido)}</Badge></div></div></td>
                <td className="px-3 py-3"><Progress value={pedido.avance} /></td><td className="px-3 py-3 text-center font-medium">{pedido.cantidad_ids}</td>
                <td className="px-3 py-3 text-right tabular-nums"><div>{metric(pedido.kg_objetivo)}</div>{pedido.kg_objetivo_completo === false && <div className="text-[10px] text-amber-700 dark:text-amber-400">Parcial · {pedido.detalles_sin_kg} detalle(s) sin kg</div>}</td><td className="px-3 py-3 text-right tabular-nums"><div className="font-medium">{metric(pedido.kg_terminado)}</div><div className="text-xs text-muted-foreground">Pend. {metric(pedido.kg_pendiente)}</div></td>
                <td className="px-3 py-3 text-right tabular-nums">{metric(pedido.unidades_objetivo)}</td><td className="px-3 py-3 text-right tabular-nums"><div className="font-medium">{metric(pedido.unidades_terminadas)}</div><div className="text-xs text-muted-foreground">Pend. {metric(pedido.unidades_pendientes)}</div></td><td className="px-3 py-3 text-right tabular-nums">{metric(pedido.importe_bs)}</td>
                <td className="px-3 py-3 text-right"><div className="flex flex-wrap justify-end gap-1"><Button size="sm" variant="outline" onClick={() => togglePedido(pedido.id)}>{expandedPedidoId === pedido.id ? "Contraer" : "Productos e IDs"}</Button><Button size="sm" variant="ghost" onClick={() => navigate(`/produccion/pedidos-ids/${pedido.id}`)}>Ver detalle</Button></div></td>
              </tr>
              {expandedPedidoId === pedido.id && <tr><td colSpan={11} className="bg-secondary/10 p-3 sm:p-4">
                <div className="overflow-hidden rounded-xl border border-border bg-card">
                  <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border px-3 py-2 text-xs"><strong>{pedido.cantidad_ids} ID · productos del pedido {pedido.numero}</strong><span className="text-muted-foreground">Seleccione «Áreas» en un ID para consultar sus fases.</span></div>
                  <div className="overflow-x-auto"><table className="w-full min-w-[1060px] text-left text-xs">
                    <thead className="bg-secondary/50 uppercase text-muted-foreground"><tr><th rowSpan={2} className="px-2 py-2">ID</th><th rowSpan={2} className="px-2 py-2">Producto / medida</th><th rowSpan={2} className="px-2 py-2">Estado</th><th colSpan={2} className="border-x border-border px-2 py-2 text-center">Kilogramos</th><th colSpan={2} className="border-r border-border px-2 py-2 text-center">Unidades*</th><th rowSpan={2} className="px-2 py-2">Avance</th><th rowSpan={2} className="px-2 py-2 text-right">Importe Bs</th><th rowSpan={2} className="px-2 py-2 text-right">Detalle</th></tr><tr><th className="px-2 py-2 text-right">Objetivo</th><th className="px-2 py-2 text-right">PT / pend.</th><th className="px-2 py-2 text-right">Objetivo</th><th className="px-2 py-2 text-right">PT / pend.</th></tr></thead>
                    <tbody className="divide-y divide-border">
                      {pedido.productos.flatMap(producto => {
                        const rows = producto.ids.length ? producto.ids : [null];
                        return rows.map((id, index) => {
                          const expandedArea = id ? expandedAreas.has(id.id) : false;
                          return <Fragment key={`${producto.id}-${id?.id ?? "sin-id"}`}>
                            <tr className="align-middle hover:bg-secondary/20">
                              <td className="px-2 py-2">{id ? <button type="button" className="inline-flex items-center gap-1 font-semibold text-primary hover:underline" aria-expanded={expandedArea} onClick={() => toggleArea(id.id)}>{expandedArea ? <ChevronDown className="h-3.5 w-3.5" /> : <ChevronRight className="h-3.5 w-3.5" />}{id.numero}</button> : <span className="text-muted-foreground">Sin ID</span>}</td>
                              <td className="max-w-[240px] px-2 py-2"><div className="font-medium">{producto.nombre}</div><div className="text-muted-foreground">{producto.unidad} · {amount(producto.cantidad_solicitada)} solicitadas</div><div className="mt-1 flex flex-wrap gap-x-2 text-[10px] text-muted-foreground">{Object.entries(producto.especificaciones).map(([key, value]) => <span key={key}>{key}: {value}</span>)}</div></td>
                              <td className="px-2 py-2">{id ? <Badge variant={id.estado === "finalizada" || id.estado === "completada" ? "success" : id.iniciada ? "info" : "outline"}>{id.estado.replaceAll("_", " ")}</Badge> : <span className="text-muted-foreground">Sin ID generado</span>}</td>
                              <td className="px-2 py-2 text-right tabular-nums">{metric(id?.kg_objetivo)}</td><td className="px-2 py-2 text-right tabular-nums"><div>{metric(id?.kg_terminado)}</div><div className="text-muted-foreground">Pend. {metric(id?.kg_pendiente)}</div></td>
                              <td className="px-2 py-2 text-right tabular-nums">{metric(id?.unidades_objetivo)}</td><td className="px-2 py-2 text-right tabular-nums"><div>{metric(id?.unidades_terminadas)}</div><div className="text-muted-foreground">Pend. {metric(id?.unidades_pendientes)}</div></td>
                              <td className="px-2 py-2">{id ? <Progress value={id.avance} compact /> : "—"}</td>
                              <td className="px-2 py-2 text-right tabular-nums">{index === 0 ? metric(producto.importe_bs) : "—"}</td>
                              <td className="px-2 py-2 text-right"><div className="flex flex-wrap justify-end gap-1">{id && <Button size="sm" variant="outline" aria-expanded={expandedArea} onClick={() => toggleArea(id.id)}>{expandedArea ? "Ocultar" : "Áreas"}</Button>}{canCreateId && index === 0 && Number(producto.cantidad_ids_pendientes) > 0 && ["confirmado", "habilitado_produccion", "en_produccion"].includes(pedido.estado_pedido) && <><input aria-label={`Cantidad para ID de ${producto.nombre}`} type="number" min="0.01" max={producto.cantidad_ids_pendientes} step="0.01" value={cantidadPorDetalle[producto.id] ?? producto.cantidad_ids_pendientes} onChange={event => setCantidadPorDetalle(current => ({ ...current, [producto.id]: event.target.value }))} className="h-8 w-24 rounded-md border border-border bg-background px-2 text-xs text-foreground" /><Button size="sm" loading={createId.isPending} onClick={() => createId.mutate({ producto, cantidad: Number(cantidadPorDetalle[producto.id] ?? producto.cantidad_ids_pendientes) })}>Generar ID</Button></>}</div></td>
                            </tr>
                            {id && expandedArea && <tr><td colSpan={10} className="bg-secondary/10 p-3"><section className="overflow-hidden rounded-lg border border-border bg-background"><div className="border-b border-border px-3 py-2"><h3 className="text-xs font-semibold">Avance por áreas · ID {id.numero}</h3><p className="text-[11px] text-muted-foreground">Fases de la ruta productiva asociada a este ID.</p></div><PhaseTable id={id} /></section></td></tr>}
                          </Fragment>;
                        });
                      })}
                    </tbody>
                  </table></div>
                  <div className="border-t border-border px-3 py-2 text-[11px] text-muted-foreground">* Las unidades e importes se muestran cuando la respuesta actual los permite determinar. El importe de la línea del producto aparece en su primer ID para no repetirlo en los totales.</div>
                </div>
              </td></tr>}
            </Fragment>)}
            {!isError && orders.length === 0 && <tr><td colSpan={11} className="px-4 py-12 text-center text-muted-foreground">No hay pedidos para estos filtros.</td></tr>}
          </tbody>
        </table>
      </div>
      <div className="flex items-center justify-between border-t border-border px-4 py-3 text-xs text-muted-foreground"><span>{data?.count ?? 0} pedidos · Página {Math.min(page, pageCount)} de {pageCount}</span><div className="flex gap-2"><Button size="sm" variant="outline" disabled={page <= 1} onClick={() => setPage(value => Math.max(1, value - 1))}>Anterior</Button><Button size="sm" variant="outline" disabled={page >= pageCount} onClick={() => setPage(value => value + 1)}>Siguiente</Button></div></div>
    </Card>
  </main>;
}
