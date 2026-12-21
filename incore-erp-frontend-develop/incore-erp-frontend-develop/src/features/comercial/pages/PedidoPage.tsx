import { useEffect, useMemo, useState, type FormEvent, type ReactNode } from "react";
import { useSearchParams } from "react-router-dom";
import { BadgeCheck, ChevronLeft, ChevronRight, CircleDollarSign, Eye, LoaderCircle, PackageCheck, RotateCcw, Search, Wallet, type LucideIcon } from "lucide-react";

import { Card } from "@/components/ui";
import type { ApiQueryParams } from "@/api/api.types";
import { useConfirmarPedido, usePedidoConDetalles, usePedidos, useResumenPedidos } from "../comercial.hooks";
import type { EstadoPedido, Pedido, PedidoConDetalles, PedidoResumen, SnapshotValor } from "../comercial.types";
import { useAuthStore } from "@/app/store/auth.store";

const PAGE_SIZE = 10;
const EMPTY_FILTERS = { search: "", estado: "comercial", desde: "", hasta: "" };
type PedidoFilters = typeof EMPTY_FILTERS;
type EstadoFiltro = "comercial" | "confirmados" | EstadoPedido;

const ESTADOS_PEDIDO: Array<[EstadoFiltro, string]> = [
  ["comercial", "Borrador y confirmados"],
  ["borrador", "Borrador"],
  ["confirmado", "Confirmado"],
  ["habilitado_produccion", "Habilitado para Producción"],
  ["confirmados", "Confirmados y posteriores"],
  ["en_produccion", "En producción"],
  ["finalizado", "Finalizado"],
  ["cancelado", "Cancelado"],
];

function money(value: string | number | undefined, currency: "BOB" | "USD") {
  const amount = Number(value ?? 0).toLocaleString("es-BO", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  return `${currency === "BOB" ? "Bs" : "USD"} ${amount}`;
}

function formatDate(value?: string | null) {
  if (!value) return "—";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? "—" : date.toLocaleDateString("es-BO", { day: "2-digit", month: "short", year: "numeric" });
}

function displayMoneyByCurrency(summary?: PedidoResumen, key: "valor_comprometido" | "anticipos_recibidos" | "saldo_por_cobrar" = "valor_comprometido") {
  const currencies = (["BOB", "USD"] as const).filter(currency => summary?.por_moneda?.[currency]);
  if (!currencies.length) return <span>{money(0, "BOB")}</span>;
  return currencies.map(currency => <span key={currency} className="block">{money(summary?.por_moneda?.[currency]?.[key], currency)}</span>);
}

function statusLabel(status: EstadoPedido) {
  return ({
    borrador: "Borrador",
    confirmado: "Confirmado",
    habilitado_produccion: "Habilitado para Producción",
    en_produccion: "En producción",
    finalizado: "Finalizado",
    cancelado: "Cancelado",

  } satisfies Record<EstadoPedido, string>)[status];
}

export default function PedidoPage() {
  const [searchParams] = useSearchParams();
  const requestedPedidoId = Number(searchParams.get("pedido"));
  const [filters, setFilters] = useState<PedidoFilters>(EMPTY_FILTERS);
  const [appliedFilters, setAppliedFilters] = useState<PedidoFilters>(EMPTY_FILTERS);
  const [page, setPage] = useState(1);
  const [selectedPedidoId, setSelectedPedidoId] = useState<number | null>(null);
  const [approvalPedidoId, setApprovalPedidoId] = useState<number | null>(null);
  const [approvalPedido, setApprovalPedido] = useState<Pedido | null>(null);
  const currentUser = useAuthStore(state => state.user);
  const [filterError, setFilterError] = useState("");
  const [confirmationFeedback, setConfirmationFeedback] = useState<{ kind: "success" | "warning" | "error"; message: string } | null>(null);
  // /usuarios/me/ serializa el codename Django sin el prefijo de aplicación.
  const canApproveCommercially = useAuthStore(state => state.hasPermission("approve_pedido_comercial"));
  const confirmOrder = useConfirmarPedido();

  useEffect(() => {
    if (requestedPedidoId > 0) setSelectedPedidoId(requestedPedidoId);
  }, [requestedPedidoId]);

  const activeParams = useMemo(() => {
    const params: ApiQueryParams = {};
    for (const [key, value] of Object.entries(appliedFilters)) {
      if (value !== "") params[key] = value;
    }
    return params;
  }, [appliedFilters]);
  const listParams = useMemo(() => ({ ...activeParams, page, page_size: PAGE_SIZE }), [activeParams, page]);
  const { data, isLoading, isError, error } = usePedidos(listParams);
  const { data: summary, isLoading: isSummaryLoading, isError: isSummaryError } = useResumenPedidos(activeParams);
  const orders = data?.results ?? [];
  const pageCount = Math.max(1, Math.ceil((data?.count ?? 0) / PAGE_SIZE));

  useEffect(() => {
    if (!confirmationFeedback) return;
    const timeout = window.setTimeout(() => setConfirmationFeedback(null), 6000);
    return () => window.clearTimeout(timeout);
  }, [confirmationFeedback]);

  const handleConfirmOrder = async (pedido: Pedido, observaciones: string) => {
    try {
      const result = await confirmOrder.mutateAsync({
        pedidoId: pedido.id,
        observaciones,
        confirmacionAceptada: true,
      });
      setApprovalPedidoId(null);
      setApprovalPedido(null);

      if (result.estado === "habilitado_produccion") {
        setConfirmationFeedback({
          kind: "success",
          message: `${pedido.numero} fue confirmado comercialmente y quedó habilitado para producción. El Jefe de Producción podrá revisar cada producto y generar sus órdenes de trabajo individualmente.`,
        });
        return;
      }

      setConfirmationFeedback(
        result.notificacion_almacenes_enviada
          ? {
            kind: "success",
            message: `${pedido.numero} fue confirmado comercialmente y se notificó a Almacenes.`,
          }
          : {
            kind: "warning",
            message: `${pedido.numero} fue confirmado, pero no se notificó a Almacenes porque el grupo aún no está configurado con usuarios activos.`,
          }
      );
    } catch (error) {
      const message = error instanceof Error ? error.message : "No se pudo confirmar el pedido. Verifica los datos e inténtalo nuevamente.";
      setConfirmationFeedback({ kind: "error", message });
    }
  };

  const applyFilters = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (filters.desde && filters.hasta && filters.desde > filters.hasta) {
      setFilterError("La fecha inicial debe ser anterior o igual a la fecha final.");
      return;
    }
    setFilterError("");
    setAppliedFilters({ ...filters });
    setPage(1);
  };

  const clearFilters = () => {
    setFilters(EMPTY_FILTERS);
    setAppliedFilters(EMPTY_FILTERS);
    setFilterError("");
    setPage(1);
  };

  return <main className="mx-auto w-full max-w-[1500px] space-y-5 text-foreground">
    <header>
      <p className="text-xs font-medium uppercase tracking-wider text-primary">Comercial</p>
      <h1 className="mt-1 text-2xl font-semibold tracking-tight">Pedidos comerciales</h1>
      <p className="mt-1 text-sm text-muted-foreground">Ofertas aceptadas, revisiones técnicas y pedidos confirmados comercialmente.</p>
    </header>

    <section className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4" aria-label="Resumen financiero de pedidos">
      <SummaryCard icon={CircleDollarSign} title="Valor comprometido" loading={isSummaryLoading}>{displayMoneyByCurrency(summary, "valor_comprometido")}</SummaryCard>
      <SummaryCard icon={Wallet} title="Anticipos registrados" loading={isSummaryLoading}>{displayMoneyByCurrency(summary, "anticipos_recibidos")}</SummaryCard>
      <SummaryCard icon={BadgeCheck} title="Saldo por cobrar" loading={isSummaryLoading}>{displayMoneyByCurrency(summary, "saldo_por_cobrar")}</SummaryCard>
      <SummaryCard icon={PackageCheck} title="Pedidos registrados" loading={isSummaryLoading}>{summary?.pedidos_registrados ?? 0}</SummaryCard>
    </section>

    {isSummaryError && <p role="alert" className="rounded-lg border border-destructive/30 bg-destructive/5 p-3 text-sm text-destructive">No se pudo cargar el resumen financiero.</p>}
    {confirmationFeedback && <div role={confirmationFeedback.kind === "error" ? "alert" : "status"} className={`fixed right-5 top-5 z-[70] flex max-w-md items-start gap-3 rounded-xl border p-4 text-sm shadow-xl ${confirmationFeedback.kind === "error" ? "border-destructive/30 bg-background text-destructive" : confirmationFeedback.kind === "warning" ? "border-amber-300 bg-amber-50 text-amber-950" : "border-emerald-200 bg-background text-emerald-800"}`}><BadgeCheck className="mt-0.5 h-5 w-5 shrink-0" /><span>{confirmationFeedback.message}</span><button type="button" aria-label="Cerrar notificación" onClick={() => setConfirmationFeedback(null)} className="ml-2 text-muted-foreground hover:text-foreground">×</button></div>}

    <Card className="overflow-hidden">
      <form onSubmit={applyFilters} className="grid gap-3 border-b border-border p-4 sm:grid-cols-2 lg:grid-cols-[minmax(220px,1.5fr)_minmax(190px,1fr)_minmax(145px,1fr)_minmax(145px,1fr)_auto] lg:items-end">
        <label className="space-y-1 text-xs font-medium text-muted-foreground">
          Buscar pedido o cliente
          <span className="flex h-10 items-center gap-2 rounded-md border border-border bg-background px-3">
            <Search className="h-4 w-4" />
            <input value={filters.search} onChange={event => setFilters(current => ({ ...current, search: event.target.value }))} placeholder="N.º pedido, nombre o alias" className="w-full bg-transparent text-sm text-foreground outline-none placeholder:text-muted-foreground" />
          </span>
        </label>
        <label className="space-y-1 text-xs font-medium text-muted-foreground">Estado<select value={filters.estado} onChange={event => setFilters(current => ({ ...current, estado: event.target.value }))} className="h-10 w-full rounded-md border border-border bg-background px-3 text-sm text-foreground">{ESTADOS_PEDIDO.map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></label>
        <label className="space-y-1 text-xs font-medium text-muted-foreground">Desde · fecha de pedido<input type="date" value={filters.desde} onChange={event => setFilters(current => ({ ...current, desde: event.target.value }))} className="h-10 w-full rounded-md border border-border bg-background px-3 text-sm text-foreground" /></label>
        <label className="space-y-1 text-xs font-medium text-muted-foreground">Hasta · fecha de pedido<input type="date" value={filters.hasta} onChange={event => setFilters(current => ({ ...current, hasta: event.target.value }))} className="h-10 w-full rounded-md border border-border bg-background px-3 text-sm text-foreground" /></label>
        <div className="flex gap-2">
          <button type="submit" className="h-10 rounded-md bg-primary px-4 text-sm font-medium text-primary-foreground hover:opacity-90">Aplicar</button>
          <button type="button" onClick={clearFilters} aria-label="Limpiar filtros" title="Limpiar filtros" className="inline-flex h-10 items-center justify-center rounded-md border border-border px-3 text-muted-foreground hover:bg-muted"><RotateCcw className="h-4 w-4" /></button>
        </div>
        {filterError && <p role="alert" className="text-sm text-destructive lg:col-span-5">{filterError}</p>}
      </form>

      <div className="overflow-x-auto">
        <table className="w-full min-w-[1250px] text-left text-sm">
          <thead className="bg-muted/50 text-[11px] uppercase tracking-wide text-muted-foreground">
            <tr>{["N.º pedido", "Cliente / alias", "Oferta / versión", "Fecha del pedido", "Fecha de entrega", "Subtotal", "Anticipo", "Saldo", "Estado comercial", "Revisión técnica", "Productos", "Acciones"].map(label => <th key={label} className="px-3 py-3 font-semibold">{label}</th>)}</tr>
          </thead>
          <tbody className="divide-y divide-border">
            {isLoading ? <tr><td colSpan={12} className="px-4 py-12 text-center text-muted-foreground">Cargando pedidos…</td></tr>
              : isError ? <tr><td colSpan={12} role="alert" className="px-4 py-12 text-center text-destructive">No se pudieron cargar los pedidos. {(error as Error)?.message}</td></tr>
                : orders.length === 0 ? <tr><td colSpan={12} className="px-4 py-12 text-center text-muted-foreground">No hay pedidos comerciales para estos filtros.</td></tr>
                  : orders.map(order => <PedidoRow key={order.id} pedido={order} canApprove={canApproveCommercially} isConfirming={confirmOrder.isPending} onConfirm={() => { setApprovalPedido(order); setApprovalPedidoId(order.id); }} onDetail={() => setSelectedPedidoId(order.id)} />)}
          </tbody>
        </table>
      </div>

      <footer className="flex flex-wrap items-center justify-between gap-3 border-t border-border px-4 py-3 text-xs text-muted-foreground">
        <span>{data?.count ?? 0} pedidos · Página {Math.min(page, pageCount)} de {pageCount}</span>
        <div className="flex items-center gap-2">
          <button type="button" disabled={page <= 1 || isLoading} onClick={() => setPage(value => Math.max(1, value - 1))} className="inline-flex h-8 items-center gap-1 rounded-md border border-border px-2.5 disabled:opacity-40"><ChevronLeft className="h-4 w-4" />Anterior</button>
          <button type="button" disabled={page >= pageCount || isLoading} onClick={() => setPage(value => Math.min(pageCount, value + 1))} className="inline-flex h-8 items-center gap-1 rounded-md border border-border px-2.5 disabled:opacity-40">Siguiente<ChevronRight className="h-4 w-4" /></button>
        </div>
      </footer>
    </Card>

    {selectedPedidoId !== null && <PedidoDetailModal pedidoId={selectedPedidoId} onClose={() => setSelectedPedidoId(null)} />}
    {approvalPedidoId !== null && approvalPedido && <ConfirmarPedidoModal
      pedidoId={approvalPedidoId}
      pedido={approvalPedido}
      ejecutivaNombre={[currentUser?.first_name, currentUser?.last_name].filter(Boolean).join(" ") || currentUser?.username || "Usuario autenticado"}
      isSubmitting={confirmOrder.isPending}
      onClose={() => { if (!confirmOrder.isPending) { setApprovalPedidoId(null); setApprovalPedido(null); } }}
      onConfirm={observaciones => void handleConfirmOrder(approvalPedido, observaciones)}
    />}
  </main>;
}

function SummaryCard({ icon: Icon, title, children, loading }: { icon: LucideIcon; title: string; children: ReactNode; loading: boolean }) {
  return <Card className="p-4">
    <div className="flex items-center justify-between gap-3"><p className="text-xs font-medium text-muted-foreground">{title}</p><span className="rounded-lg bg-primary/10 p-2 text-primary"><Icon className="h-4 w-4" /></span></div>
    <div className="mt-2 min-h-7 text-lg font-semibold">{loading ? <span className="text-sm text-muted-foreground">Cargando…</span> : children}</div>
  </Card>;
}

function PedidoRow({ pedido, canApprove, isConfirming, onConfirm, onDetail }: { pedido: Pedido; canApprove: boolean; isConfirming: boolean; onConfirm: () => void; onDetail: () => void }) {
  return <tr className="hover:bg-muted/30">
    <td className="whitespace-nowrap px-3 py-3 font-semibold text-primary">{pedido.numero}</td>
    <td className="px-3 py-3"><span className="block font-medium">{pedido.cliente_nombre}</span>{pedido.cliente_alias && <span className="text-xs text-muted-foreground">{pedido.cliente_alias}</span>}</td>
    <td className="whitespace-nowrap px-3 py-3">{pedido.cotizacion_numero} / V{String(pedido.version_numero).padStart(2, "0")}</td>
    <td className="whitespace-nowrap px-3 py-3">{formatDate(pedido.fecha_pedido)}</td>
    <td className="whitespace-nowrap px-3 py-3">{formatDate(pedido.fecha_entrega_comprometida)}</td>
    <td className="whitespace-nowrap px-3 py-3 font-medium">{money(pedido.subtotal, pedido.moneda)}</td>
    <td className="whitespace-nowrap px-3 py-3">{money(pedido.anticipo_recibido, pedido.moneda)}</td>
    <td className="whitespace-nowrap px-3 py-3">{money(Math.max(0, Number(pedido.subtotal) - Number(pedido.anticipo_recibido)), pedido.moneda)}</td>
    <td className="px-3 py-3"><PedidoStatus status={pedido.estado} /></td>
    <td className="px-3 py-3"><RevisionStatus status={pedido.estado_revision_tecnica ?? null} /></td>
    <td className="px-3 py-3 text-center">{pedido.productos_count}</td>
    <td className="px-3 py-3"><div className="flex flex-wrap gap-2">
      <button type="button" onClick={onDetail} className="inline-flex items-center gap-1.5 rounded-md border border-border px-2.5 py-2 text-xs font-medium hover:bg-muted"><Eye className="h-3.5 w-3.5" />Ver</button>
      {canApprove && pedido.estado === "borrador" && (
        <button
          type="button"
          onClick={onConfirm}
          disabled={
            isConfirming ||
            !pedido.puede_confirmar_comercialmente
          }
          title={
            !pedido.puede_confirmar_comercialmente
              ? "Los productos deben estar homologados o contar con aprobación técnica."
              : "Confirmar comercialmente"
          }
          className="inline-flex items-center gap-1.5 rounded-md bg-primary px-2.5 py-2 text-xs font-medium text-primary-foreground disabled:cursor-not-allowed disabled:opacity-50"
        >
          {isConfirming && (
            <LoaderCircle className="h-3.5 w-3.5 animate-spin" />
          )}
          Confirmar
        </button>
      )}
    </div></td>
  </tr>;
}

function RevisionStatus({ status }: { status: Pedido["estado_revision_tecnica"] }) {
  const labels = { pendiente: "Pendiente", observada: "Observada", aprobada: "Aprobada" } as const;
  const classes = { pendiente: "bg-amber-100 text-amber-800", observada: "bg-orange-100 text-orange-800", aprobada: "bg-emerald-100 text-emerald-800" } as const;
  return <span className={`whitespace-nowrap rounded-full px-2.5 py-1 text-xs font-medium ${status ? classes[status] : "bg-muted text-muted-foreground"}`}>{status ? labels[status] : "Sin revisión"}</span>;
}

function PedidoStatus({ status }: { status: EstadoPedido }) {
  const styles: Record<EstadoPedido, string> = {
    borrador: "bg-amber-100 text-amber-800",
    confirmado: "bg-emerald-100 text-emerald-800",
    habilitado_produccion: "bg-blue-100 text-blue-800",
    en_produccion: "bg-blue-100 text-blue-800",
    finalizado: "bg-slate-100 text-slate-800",
    cancelado: "bg-rose-100 text-rose-800",
  };
  return <span className={`whitespace-nowrap rounded-full px-2.5 py-1 text-xs font-medium ${styles[status]}`}>{statusLabel(status)}</span>;
}

function ProductIdentification({ line }: { line: PedidoConDetalles["detalles"][number] }) {
  // El backend entrega el estado vigente del catálogo en producto_version.
  // El snapshot se conserva como respaldo para registros históricos.
  const codigo = line.producto_version?.codigo ?? line.especificacion_snapshot?.codigo;
  const numeroVersion =
    line.producto_version?.numero_version ??
    line.especificacion_producto_solicitado_version?.version;
  const estadoRaw =
    line.producto_version?.estado_homologacion ??
    line.especificacion_snapshot?.estado_homologacion;

  const estadoNormalizado = String(estadoRaw ?? "").trim().toLowerCase().replaceAll("_", " ");
  const estadoHomologacion = !estadoNormalizado
    ? "Homologación no disponible"
    : estadoNormalizado === "homologado"
      ? "Homologado"
      : estadoNormalizado === "rechazado"
        ? "Rechazado"
        : "No homologado";

  return <p className="mt-1 text-xs text-muted-foreground">
    {codigo ? `Nro ${codigo}` : "Sin código"}
    {" - V"}{numeroVersion ?? "—"}
    {" - "}{estadoHomologacion}
  </p>;
}

function ConfirmarPedidoModal({
  pedidoId, pedido, ejecutivaNombre, isSubmitting, onClose, onConfirm,
}: {
  pedidoId: number; pedido: Pedido; ejecutivaNombre: string; isSubmitting: boolean;
  onClose: () => void; onConfirm: (observaciones: string) => void;
}) {
  const { data, isLoading, isError } = usePedidoConDetalles(pedidoId);
  const [observaciones, setObservaciones] = useState("");
  const [aceptacion, setAceptacion] = useState(false);
  const order = data?.pedido;
  const version = order?.version_cotizacion_vigente ?? order?.cotizacion_version;

  const numeroVersion =
    order?.version_cotizacion_vigente?.numero ??
    order?.cotizacion_version?.version ??
    pedido.version_numero;
  const currency = version?.moneda ?? pedido.moneda;
  const canSubmit = Boolean(data && !isLoading && !isError && data.detalles.length > 0 && aceptacion && !isSubmitting);

  return <div className="fixed inset-0 z-[60] flex items-center justify-center bg-black/60 p-3 sm:p-5" onMouseDown={event => { if (event.target === event.currentTarget && !isSubmitting) onClose(); }}>
    <section role="dialog" aria-modal="true" aria-labelledby="confirm-order-title" className="flex max-h-[94vh] w-full max-w-5xl flex-col overflow-hidden rounded-2xl border border-border bg-background shadow-2xl">
      <header className="flex items-start justify-between gap-3 border-b border-border px-5 py-4">
        <div><div className="flex flex-wrap items-center gap-2"><h2 id="confirm-order-title" className="text-lg font-semibold">Revisión y confirmación comercial</h2><span className="rounded-full bg-primary/10 px-2.5 py-1 text-[11px] font-semibold text-primary">Revisión previa a producción</span></div><p className="mt-1 text-sm text-muted-foreground">Verifica cuidadosamente las características que serán utilizadas para fabricar el pedido.</p></div>
        <button type="button" onClick={onClose} disabled={isSubmitting} className="rounded-md border border-border px-3 py-1.5 text-sm hover:bg-muted disabled:opacity-50">Cerrar</button>
      </header>
      <div className="flex-1 space-y-5 overflow-y-auto p-5">
        <div className="grid gap-3 rounded-xl bg-muted/40 p-4 sm:grid-cols-2 lg:grid-cols-4">
          <DetailValue label="Pedido" value={pedido.numero} />
          <DetailValue label="Cliente" value={order?.cuenta_comercial.nombre || pedido.cliente_nombre} />
          <DetailValue
            label="Oferta / versión"
            value={`${order?.cotizacion_version.cotizacion_numero ?? pedido.cotizacion_numero} / V${String(numeroVersion).padStart(2, "0")}`}
          />
          <DetailValue label="Entrega comprometida" value={formatDate(order?.fecha_entrega_comprometida ?? pedido.fecha_entrega_comprometida)} />
        </div>
        <section className="space-y-3">
          <div className="flex items-center justify-between gap-2"><div><h3 className="font-semibold">Características de fabricación</h3><p className="text-xs text-muted-foreground">Datos de la versión aceptada. Solo lectura.</p></div><span className="text-xs text-muted-foreground">{data?.cantidad_detalles ?? 0} producto(s)</span></div>
          {isLoading ? <p className="rounded-lg border border-dashed border-border p-8 text-center text-sm text-muted-foreground">Cargando especificaciones aceptadas…</p>
            : isError || !data ? <p role="alert" className="rounded-lg border border-destructive/30 p-4 text-sm text-destructive">No fue posible cargar las características. No se puede confirmar el pedido.</p>
              : data.detalles.length === 0 ? <p role="alert" className="rounded-lg border border-destructive/30 p-4 text-sm text-destructive">El pedido no tiene productos vigentes para revisar.</p>
                : <div className="space-y-3">{data.detalles.map((line, index) => <article key={line.id} className="rounded-xl border border-border p-4">
                  <div className="flex flex-wrap items-start justify-between gap-3"><div><p className="text-xs font-semibold uppercase tracking-wide text-primary">Producto {index + 1}</p><h4 className="mt-1 font-semibold">{line.especificacion_snapshot?.nombre || line.especificacion_snapshot?.descripcion || line.producto_version?.nombre || line.especificacion_producto_solicitado_version?.categoria || "Producto solicitado"}</h4><ProductIdentification line={line} /></div><span className="rounded-lg bg-primary/10 px-3 py-2 text-sm font-semibold text-primary">{line.cantidad} {line.unidad_comercial}</span></div>
                  <AcceptedSpecification line={line} />
                  <div className="mt-3 grid gap-2 border-t border-border pt-3 sm:grid-cols-3"><DetailValue label="Peso estimado" value={line.peso_kg != null ? `${line.peso_kg} kg` : "No especificado"} /><DetailValue label="Precio unitario" value={money(line.precio_unitario, currency)} /><DetailValue label="Subtotal" value={money(line.precio_total, currency)} /></div>
                  {line.observaciones && <p className="mt-3 whitespace-pre-wrap text-xs text-muted-foreground">Observaciones del producto: {line.observaciones}</p>}
                </article>)}</div>}
        </section>
        <section className="rounded-xl border border-border p-4">
          <h3 className="font-semibold">Constancia de aprobación comercial</h3><p className="mt-1 text-xs text-muted-foreground">La identidad y la fecha/hora se registrarán desde la sesión y el servidor.</p>
          <div className="mt-3 grid gap-3 sm:grid-cols-2"><DetailValue label="Ejecutiva responsable" value={ejecutivaNombre} /><DetailValue label="Fecha y hora" value="Se registrará al confirmar" /></div>
          <label className="mt-4 block space-y-1 text-xs font-medium text-muted-foreground">Observaciones (opcional)<textarea value={observaciones} onChange={event => setObservaciones(event.target.value)} rows={3} maxLength={1000} placeholder="Añadir observaciones sobre la confirmación…" className="w-full resize-y rounded-md border border-border bg-background px-3 py-2 text-sm text-foreground outline-none focus:ring-2 focus:ring-primary/30" /></label>
          <label className="mt-4 flex cursor-pointer items-start gap-3 rounded-lg bg-muted/40 p-3 text-sm"><input type="checkbox" checked={aceptacion} onChange={event => setAceptacion(event.target.checked)} className="mt-0.5 h-4 w-4 accent-primary" /><span>Confirmo que he revisado las características y cantidades de los productos, así como las condiciones comerciales, y autorizo la confirmación de este pedido para continuar con el proceso productivo.</span></label>
        </section>
      </div>
      <footer className="flex flex-wrap items-center justify-between gap-3 border-t border-border bg-muted/20 px-5 py-4"><p className="max-w-xl text-xs text-muted-foreground">Si detectas un dato incorrecto, cancela y solicita la corrección antes de aprobar. Las características mostradas no se modifican desde aquí.</p><div className="flex gap-2"><button type="button" onClick={onClose} disabled={isSubmitting} className="rounded-md border border-border px-4 py-2 text-sm font-medium hover:bg-muted">Cancelar</button><button type="button" onClick={() => onConfirm(observaciones.trim())} disabled={!canSubmit} className="inline-flex items-center gap-2 rounded-md bg-primary px-4 py-2 text-sm font-semibold text-primary-foreground disabled:cursor-not-allowed disabled:opacity-50">{isSubmitting && <LoaderCircle className="h-4 w-4 animate-spin" />}Confirmar pedido</button></div></footer>
    </section>
  </div>;
}

function PedidoDetailModal({ pedidoId, onClose }: { pedidoId: number; onClose: () => void }) {
  const { data, isLoading, isError } = usePedidoConDetalles(pedidoId);
  const order = data?.pedido;
  const currentVersion = order?.version_cotizacion_vigente ?? order?.cotizacion_version;
  const currentAcceptedVersion = data?.historial_versiones.find(version => version.vigente);
  const currency = currentVersion?.moneda ?? "BOB";
  const valorComprometido = Number(currentVersion?.precio_total ?? 0);
  const anticipoRegistrado = Number(order?.anticipo_recibido ?? 0);
  const saldoPorCobrar = Math.max(0, valorComprometido - anticipoRegistrado);
  const excedenteAnticipo = Math.max(0, anticipoRegistrado - valorComprometido);

  return <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4" onMouseDown={event => { if (event.target === event.currentTarget) onClose(); }}>
    <section role="dialog" aria-modal="true" aria-labelledby="pedido-detail-title" className="max-h-[90vh] w-full max-w-4xl overflow-y-auto rounded-xl border border-border bg-background shadow-xl">
      <header className="sticky top-0 z-10 flex items-start justify-between gap-3 border-b border-border bg-background px-5 py-4">
        <div><h2 id="pedido-detail-title" className="text-lg font-semibold">{order ? `Pedido ${order.numero}` : "Detalle del pedido"}</h2><p className="mt-1 text-sm text-muted-foreground">Productos y condiciones de la versión aceptada vigente.</p></div>
        <button type="button" onClick={onClose} className="rounded-md border border-border px-3 py-1.5 text-sm hover:bg-muted">Cerrar</button>
      </header>
      {isLoading ? <p className="p-8 text-center text-sm text-muted-foreground">Cargando detalle…</p>
        : isError || !data ? <p role="alert" className="p-8 text-center text-sm text-destructive">No se pudo cargar el detalle del pedido.</p>
          : <div className="space-y-5 p-5">
            <div className="grid gap-3 rounded-lg bg-muted/40 p-4 sm:grid-cols-2 lg:grid-cols-4">
              <DetailValue label="Cliente" value={order?.cuenta_comercial.nombre || "—"} />
              <DetailValue label="Oferta / versión vigente" value={`${order?.cotizacion_version.cotizacion_numero} / V${String(order?.version_cotizacion_vigente?.numero ?? order?.cotizacion_version.version ?? "—").padStart(2, "0")}`} />
              <DetailValue label="Fecha del pedido" value={formatDate(order?.fecha_pedido)} />
              <DetailValue label="Entrega comprometida" value={formatDate(order?.fecha_entrega_comprometida)} />
              <DetailValue label="Valor comprometido vigente" value={money(valorComprometido, currency)} />
              <DetailValue label="Anticipo registrado" value={money(anticipoRegistrado, currency)} />
              <DetailValue label="Saldo por cobrar" value={money(saldoPorCobrar, currency)} />
              <DetailValue label="Estado" value={order ? statusLabel(order.estado) : "—"} />
            </div>
            {currentAcceptedVersion && <CommercialConditions conditions={currentAcceptedVersion.condiciones_comerciales} />}
            {excedenteAnticipo > 0 && <div role="status" className="rounded-lg border border-amber-300 bg-amber-50 p-3 text-sm text-amber-950">
              El anticipo registrado supera el importe de la versión vigente por {money(excedenteAnticipo, currency)}. Requiere gestión manual.
            </div>}
            <div><div className="mb-3 flex items-center gap-2"><PackageCheck className="h-4 w-4 text-primary" /><h3 className="font-semibold">Productos ({data.cantidad_detalles})</h3></div>
              {data.detalles.length ? <div className="space-y-3">{data.detalles.map(line => <article key={line.id} className="rounded-lg border border-border p-4">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div><ProductIdentification line={line} /></div>
                </div>
                <div className="mt-4 grid gap-2 text-sm sm:grid-cols-2 lg:grid-cols-4">
                  <DetailValue label="Cantidad" value={`${line.cantidad} ${line.unidad_comercial || line.producto_version?.unidad_medida || ""}`} />
                  <DetailValue label="Precio unitario" value={money(line.precio_unitario, currency)} />
                  <DetailValue label="Subtotal" value={money(line.precio_total, currency)} />
                  <DetailValue label="Entrega" value={formatDate(line.fecha_entrega_comprometida)} />
                </div>
                <AcceptedSpecification line={line} />
                <div className="mt-3 flex flex-wrap items-start justify-between gap-2 border-t border-border pt-3 text-sm">
                  <span>Revisión técnica: <TechnicalStatus status={line.estado_revision_tecnica} /></span>
                  {line.observacion_tecnica && <p className="max-w-xl whitespace-pre-wrap text-orange-800">{line.observacion_tecnica}</p>}
                  {line.produccion_asociada && <span className="text-xs text-muted-foreground">Tiene producción asociada</span>}
                </div>
              </article>)}</div> : <p className="rounded-lg border border-dashed border-border p-8 text-center text-sm text-muted-foreground">El pedido no tiene productos asociados.</p>}
            </div>
            <OrderVersionHistory versions={data.historial_versiones} currency={currency} />
            {order?.observaciones && <div><p className="text-xs font-medium text-muted-foreground">Observaciones</p><p className="mt-1 whitespace-pre-wrap text-sm">{order.observaciones}</p></div>}
          </div>}
    </section>
  </div>;
}

const TECHNICAL_LABELS: Record<string, string> = {
  material: "Material", capas: "Capas", cara_impresion: "Cara de impresión", tratamiento_impresion: "Tratamiento de impresión",
  tipo_impresion: "Tipo de impresión", apto_alimento: "Apto para alimentos", micraje: "Micraje", color_bolsa: "Color",
  impresion: "Impresión", color_impresion: "Colores de impresión", metros: "Metros", refilado: "Refilado", laminado: "Laminado",
  medio: "Medio", numero_version: "Versión técnica", estado: "Estado técnico", observaciones: "Otras observaciones",
  ancho_doblado: "Ancho doblado", ancho_desdoblado: "Ancho desarrollado", largo_doblado: "Largo doblado",
  largo_desdoblado: "Largo desarrollado", fuelle: "Fuelle", fuelle_izquierdo: "Fuelle izquierdo", fuelle_derecho: "Fuelle derecho",
  fuelle_inferior: "Fuelle inferior", fuelle_superior: "Fuelle superior", tipo_troquel: "Tipo de troquel", tipo_sello: "Tipo de sello",
  pestana: "Pestaña", acabado_especial: "Acabado especial", otras_caracteristicas: "Otras características", ancho: "Ancho",
  configuracion_pelicula: "Configuración de película", diametro: "Diámetro", diametro_nucleo: "Diámetro del núcleo",
  tipo_nucleo: "Tipo de núcleo", peso: "Peso", longitud: "Longitud",
};

const TECHNICAL_METADATA = new Set(["id", "created_at", "updated_at"]);

function readableSnapshotValue(value: SnapshotValor, key?: string): string {
  if (Array.isArray(value)) return value.map(item => readableSnapshotValue(item)).filter(Boolean).join(", ");
  if (value && typeof value === "object") return Object.entries(value)
    .filter(([childKey, childValue]) => !isTechnicalMetadata(childKey) && hasDisplayValue(childValue))
    .map(([childKey, childValue]) => `${TECHNICAL_LABELS[childKey] ?? humanizeKey(childKey)}: ${readableSnapshotValue(childValue, childKey)}`)
    .join(" · ");
  if (typeof value === "boolean") return value ? "Sí" : "No";
  if (value === null || value === "") return "";
  const unit = key === "micraje" ? " micras" : ["ancho", "ancho_doblado", "ancho_desdoblado", "largo_doblado", "largo_desdoblado", "fuelle_izquierdo", "fuelle_derecho", "fuelle_inferior", "fuelle_superior", "diametro", "diametro_nucleo"].includes(key ?? "") ? " cm" : key === "peso" ? " kg" : key === "longitud" || key === "metros" ? " m" : "";
  return `${String(value)}${unit}`;
}

function isTechnicalMetadata(key: string) {
  return TECHNICAL_METADATA.has(key) || key.endsWith("_id");
}

function hasDisplayValue(value: SnapshotValor) {
  return value !== null && value !== "" && (!Array.isArray(value) || value.length > 0);
}

function humanizeKey(key: string) {
  return key.replaceAll("_", " ").replace(/^./, first => first.toUpperCase());
}

function AcceptedSpecification({ line, compact = false }: { line: PedidoConDetalles["detalles"][number]; compact?: boolean }) {
  const snapshot = line.especificacion_snapshot;
  const version = snapshot?.version ?? {};
  const bag = snapshot?.especificacion_bolsa ?? {};
  const bobbin = snapshot?.especificacion_bobina ?? {};
  const requested = line.especificacion_producto_solicitado_version;
  const category = line.producto_version?.categoria ?? requested?.categoria ?? (snapshot?.tipo === "solicitado" ? snapshot.nombre : "");
  const value = (source: Record<string, SnapshotValor>, key: string) => source[key];
  const firstValue = (...values: Array<SnapshotValor | undefined>) => values.find(candidate => candidate !== undefined && candidate !== null && candidate !== "");
  const bagDimensions = Object.entries(bag).filter(([key, item]) => ["ancho_doblado", "ancho_desdoblado", "largo_doblado", "largo_desdoblado"].includes(key) && hasDisplayValue(item));
  const bobbinDimensions = Object.entries(bobbin).filter(([key, item]) => ["ancho", "ancho_doblado", "ancho_desdoblado", "diametro", "diametro_nucleo", "longitud"].includes(key) && hasDisplayValue(item));
  const fuelles = Object.entries(bag).filter(([key, item]) => key.startsWith("fuelle_") && hasDisplayValue(item));
  const quickFields: Array<[string, SnapshotValor | undefined]> = [
    ["Tipo de producto", category || undefined],
    ["Material", firstValue(value(version, "material"), line.producto_version?.material, requested?.material)],
    ["Color", firstValue(value(version, "color_bolsa"), line.producto_version?.color_bolsa)],
    ["Micraje", firstValue(value(version, "micraje"), line.producto_version?.micraje, requested?.micraje)],
    ["Capas", firstValue(value(version, "capas"), line.producto_version?.capas, requested?.capas)],
    ["Impresión", value(version, "impresion") === true || line.producto_version?.impresion || requested?.impresion
      ? firstValue(value(version, "color_impresion"), line.producto_version?.color_impresion, requested?.color_impresion) ?? "Sí"
      : undefined],
    ["Sello", value(bag, "tipo_sello")],
    ["Troquel", value(bag, "tipo_troquel")],
    ["Otras características", firstValue(value(bag, "otras_caracteristicas"), value(bobbin, "otras_caracteristicas"), requested?.otras_caracteristicas)],
  ];
  const renderedFields = quickFields.filter(([, item]) => item !== undefined && item !== null && item !== "" && item !== false);
  const allSections: Array<[string, Record<string, SnapshotValor> | null | undefined]> = [
    ["Versión técnica", snapshot ? snapshot.version : legacyVersion(line)],
    ["Especificación de bolsa", snapshot ? snapshot.especificacion_bolsa : undefined],
    ["Especificación de bobina", snapshot ? snapshot.especificacion_bobina : undefined],
  ];
  const hasCompleteSpecs = allSections.some(([, fields]) => fields && Object.entries(fields).some(([key, item]) => !isTechnicalMetadata(key) && hasDisplayValue(item)));

  return <section className={`mt-3 rounded-lg border border-border ${compact ? "p-3" : "p-4"}`}>
    <h4 className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">Características aceptadas</h4>
    {(bagDimensions.length > 0 || bobbinDimensions.length > 0) && <p className="mt-2 text-sm"><span className="font-medium">Medidas: </span>{[...bagDimensions, ...bobbinDimensions].map(([key, item]) => `${TECHNICAL_LABELS[key]} ${readableSnapshotValue(item, key)}`).join(" · ")}</p>}
    {fuelles.length > 0 && value(bag, "fuelle") !== false && <p className="mt-1 text-sm"><span className="font-medium">Fuelle: </span>{fuelles.map(([key, item]) => `${TECHNICAL_LABELS[key]} ${readableSnapshotValue(item, key)}`).join(" · ")}</p>}
    <dl className="mt-2 grid gap-2 sm:grid-cols-2 lg:grid-cols-3">{renderedFields.map(([label, item]) => <div key={label} className="min-w-0"><dt className="text-[11px] text-muted-foreground">{label}</dt><dd className="break-words text-sm font-medium">{readableSnapshotValue(item!)}</dd></div>)}</dl>
    {hasCompleteSpecs && <details className="mt-3 border-t border-border pt-2">
      <summary className="cursor-pointer text-xs font-medium text-primary">Ver especificaciones técnicas completas</summary>
      <div className="mt-3 space-y-3">{allSections.map(([title, fields]) => fields && <SnapshotSection key={title} title={title} fields={fields} />)}</div>
    </details>}
  </section>;
}

function legacyVersion(line: PedidoConDetalles["detalles"][number]): Record<string, SnapshotValor> | undefined {
  const product = line.producto_version;
  const requested = line.especificacion_producto_solicitado_version;
  if (product) return {
    material: product.material, capas: product.capas, micraje: product.micraje, color_bolsa: product.color_bolsa,
    impresion: product.impresion, color_impresion: product.color_impresion,
  };
  if (requested) return {
    material: requested.material, capas: requested.capas, micraje: requested.micraje, impresion: requested.impresion,
    color_impresion: requested.color_impresion, tratamiento_impresion: requested.tratamiento_impresion,
    apto_alimento: requested.apto_alimento, otras_caracteristicas: requested.otras_caracteristicas,
  };
  return undefined;
}

function SnapshotSection({ title, fields }: { title: string; fields: Record<string, SnapshotValor> }) {
  const entries = Object.entries(fields).filter(([key, item]) => !isTechnicalMetadata(key) && hasDisplayValue(item));
  if (!entries.length) return null;
  return <div className="rounded-md bg-muted/30 p-3"><h5 className="mb-2 text-xs font-semibold">{title}</h5><dl className="grid gap-x-4 gap-y-2 sm:grid-cols-2">{entries.map(([key, item]) => <div key={key} className="min-w-0"><dt className="text-[11px] text-muted-foreground">{TECHNICAL_LABELS[key] ?? humanizeKey(key)}</dt><dd className="break-words text-xs font-medium">{readableSnapshotValue(item, key)}</dd></div>)}</dl></div>;
}

const DELIVERY_LABELS: Record<string, string> = {
  casa_matriz: "INPLAZ · Casa Matriz", cliente: "Ubicación del cliente", envio_interior: "Envío al interior", sucursal: "Recojo en sucursal",
  calendario: "Días calendario", habiles: "Días hábiles", confirmacion: "Desde confirmación", anticipo: "Desde anticipo", emision: "Desde emisión",
  bolsa: "Bolsa", kilo: "Kilo", bobina: "Bobina",
};

const COMMERCIAL_CONDITION_LABELS: Record<string, string> = {
  forma_pago: "Forma de pago", validez_dias: "Validez", plazo_entrega_dias: "Plazo de entrega", tipo_dias: "Tipo de días",
  inicio_plazo: "Inicio del plazo", fecha_entrega_comprometida: "Fecha comprometida", tipo_lugar_entrega: "Lugar de entrega",
  departamento_destino: "Departamento", ciudad_destino: "Ciudad", sucursal_inplaz: "Sucursal INPLAZ",
  observaciones_comerciales: "Observaciones comerciales", venta_por: "Venta por",
};

function CommercialConditions({ conditions }: { conditions: Record<string, SnapshotValor> }) {
  const entries = Object.entries(conditions).filter(([key, item]) => !isTechnicalMetadata(key) && !key.endsWith("_id") && hasDisplayValue(item));
  if (!entries.length) return null;
  return <section className="rounded-lg border border-border p-4">
    <h3 className="mb-3 font-semibold">Condiciones de la versión aceptada</h3>
    <dl className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">{entries.map(([key, item]) => {
      let value = readableSnapshotValue(item, key);
      if (key === "tipo_lugar_entrega" || key === "tipo_dias" || key === "inicio_plazo" || key === "venta_por") value = DELIVERY_LABELS[String(item)] ?? value;
      if (key === "fecha_entrega_comprometida") value = formatDate(String(item));
      if (key === "validez_dias") value = `${value} días`;
      if (key === "plazo_entrega_dias") value = `${value} días`;
      return <div key={key} className="min-w-0"><dt className="text-[11px] font-medium text-muted-foreground">{COMMERCIAL_CONDITION_LABELS[key] ?? humanizeKey(key)}</dt><dd className="mt-1 whitespace-pre-wrap break-words text-sm">{value}</dd></div>;
    })}</dl>
  </section>;
}

function TechnicalStatus({ status }: { status: PedidoConDetalles["detalles"][number]["estado_revision_tecnica"] }) {
  const labels = { pendiente: "Pendiente", aprobado: "Aprobado", observado: "Observado" } as const;
  return <span className={`ml-1 rounded-full px-2 py-0.5 text-xs ${status === "aprobado" ? "bg-emerald-100 text-emerald-800" : status === "observado" ? "bg-orange-100 text-orange-800" : status === "pendiente" ? "bg-amber-100 text-amber-800" : "bg-muted text-muted-foreground"}`}>{status ? labels[status] : "Sin revisión"}</span>;
}

function OrderVersionHistory({ versions, currency }: { versions: PedidoConDetalles["historial_versiones"]; currency: "BOB" | "USD" }) {
  if (!versions.length) return null;
  return <section className="space-y-3">
    <h3 className="font-semibold">Historial de versiones aceptadas</h3>
    <div className="space-y-3">{versions.map(version => <article key={version.id} className={`rounded-lg border p-4 ${version.vigente ? "border-primary/40 bg-primary/5" : "border-border bg-muted/20"}`}>
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div><p className="font-medium">R{String(version.numero).padStart(2, "0")} {version.vigente && <span className="ml-1 rounded-full bg-primary/10 px-2 py-0.5 text-xs text-primary">Vigente</span>}</p><p className="mt-1 text-xs text-muted-foreground">Aceptada: {formatDate(version.fecha_aceptacion)}</p></div>
        <div className="text-right text-sm"><p>{money(version.precio_total, version.moneda ?? currency)}</p><p className="text-xs text-muted-foreground">Revisión: {version.revision_tecnica?.estado ?? "Pendiente de creación"}</p></div>
      </div>
      {version.detalles.length > 0 && <ul className="mt-3 space-y-2 border-t border-border pt-3">{version.detalles.map(detail => <li key={detail.id} className="text-xs">
        <p className="font-medium">{detail.especificacion_snapshot?.nombre || detail.especificacion_snapshot?.descripcion || detail.producto_version?.nombre || detail.especificacion_producto_solicitado_version?.categoria || "Producto"} · {detail.cantidad} {detail.unidad_comercial}</p>
        <AcceptedSpecification line={detail} compact />
        <p className="mt-2 text-muted-foreground">Evaluación: {detail.estado_revision_tecnica ?? "Sin evaluación"}{detail.observacion_tecnica ? ` · ${detail.observacion_tecnica}` : ""}</p>
      </li>)}</ul>}
    </article>)}</div>
  </section>;
}

function DetailValue({ label, value }: { label: string; value: string }) {
  return <div><p className="text-[11px] font-medium text-muted-foreground">{label}</p><p className="mt-1 break-words text-sm">{value}</p></div>;
}
