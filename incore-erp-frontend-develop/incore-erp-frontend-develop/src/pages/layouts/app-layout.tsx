import { Suspense, useState } from "react";
import { ChevronLeft, X } from "lucide-react";
import { Outlet, useLocation, useNavigate } from "react-router-dom";

import { Header } from "../../components/navigation/Header";

import { Sidebar, type SidebarItem } from "../../components/navigation/Sidebar";

import { SidebarNavigationLink } from "../../components/navigation/SidebarNavigationLink";

import { navigationItems } from "../../app/config/navigation";

import { LimiteError } from "@/app/errors/LimiteError";
import { LoadingState } from "@/components/ui/States";
import { useAuthStore } from "@/app/store/auth.store";
import { useMarcarNotificacionLeida, useMarcarTodasNotificacionesLeidas, useNotificaciones, useNotificacionesNoLeidasCount } from "@/features/notificaciones/notificaciones.hooks";
import { Buscador } from "@/features/produccion/ejecucion/Buscador";
import type { HeaderNotification } from "../../components/navigation/Header";
export function AppLayout() {
  const [mobileOpen, setMobileOpen] = useState(false);
  const { user, roles, logout } = useAuthStore();
  const navigate = useNavigate();
  const { pathname } = useLocation();
  const { data: notificationData = [] } = useNotificaciones();
  const { data: unreadData } = useNotificacionesNoLeidasCount();
  const markRead = useMarcarNotificacionLeida();
  const markAllRead = useMarcarTodasNotificacionesLeidas();
  const notifications: HeaderNotification[] = notificationData.map((notification) => ({
    id: String(notification.id),
    title: notification.titulo,
    message: notification.mensaje,
    read: notification.leida,
    createdAt: notification.fecha_creacion,
    entityType: notification.entidad_tipo,
    entityId: notification.entidad_id,
  }));

  const openNotification = (notification: HeaderNotification) => {
    if (!notification.read) markRead.mutate(Number(notification.id));
    if (notification.entityType === "revision_tecnica" && notification.entityId) {
      navigate(`/produccion/revisiones-tecnicas?revision=${notification.entityId}`);
    } else if (notification.entityType === "orden_produccion" && notification.entityId) {
      navigate(`/produccion/liberacion?id=${notification.entityId}`);
    } else if (
      notification.entityType === "pedido" &&
      notification.entityId &&
      notification.title.toLowerCase().includes("generar órdenes de trabajo")
    ) {
      navigate("/produccion/ordenes-trabajo");
    } else if (notification.entityType === "pedido" && notification.entityId) {
      navigate(`/pedido?pedido=${notification.entityId}`);
    }
  };

  //Crear usuario para Header
  const headerUser = user
    ? {
        name:
          `${user.first_name} ${user.last_name}`.trim() ||
          user.username,
        email: user.email,
        role: roles[0]?.name,
        initials:
          `${user.first_name?.[0] ?? ""}${user.last_name?.[0] ?? ""}` ||
          user.username[0]?.toUpperCase(),
      }
    : undefined;

  /*
   * Convertimos NavigationItem a la interfaz
   * mínima que entiende Sidebar.
   */
  const visibleNavigationItems = navigationItems.filter((item) =>
    !item.requiredRoles || roles.some((role) => item.requiredRoles?.includes(role.name)),
  );

  const sidebarItems: SidebarItem[] = visibleNavigationItems.map((item) => ({
    id: item.id,
    label: item.label,
    icon: item.icon,
    disabled: item.disabled,
  }));

  return (
    <div className="flex min-h-screen bg-background text-foreground">
      <Sidebar
        items={sidebarItems}
        mobileOpen={mobileOpen}
        onMobileOpenChange={setMobileOpen}
        showMobileTrigger={false}
        mobileCloseIcon={<X className="h-5 w-5" />}
        collapseIcon={<ChevronLeft className="h-5 w-5" />}
        expandIcon={<ChevronLeft className="h-5 w-5 rotate-180" />}
        header={<SidebarBrand />}
        renderItem={(sidebarItem, context) => {
          const navigationItem = visibleNavigationItems.find(
            (item) => item.id === sidebarItem.id,
          );

          if (!navigationItem) {
            return null;
          }

          return (
            <SidebarNavigationLink item={navigationItem} context={context} />
          );
        }}
      />

      <div className="flex min-w-0 flex-1 flex-col">
        <Header
          title="INPLAZ"
          search
          searchPlaceholder="Buscar..."
          renderSearchResults={(texto, cerrar) => <Buscador texto={texto} pantallas={visibleNavigationItems} onCerrar={cerrar} />}
          showMenuButton
          onMenuClick={() => setMobileOpen(true)}
          user={headerUser}
          onLogout={logout}
          notifications={notifications}
          unreadNotificationsCount={unreadData?.count}
          onNotificationClick={openNotification}
          onMarkAllRead={() => markAllRead.mutate()}
        />

        <main className="min-w-0 flex-1 overflow-x-hidden bg-background p-4 md:p-6">
          <LimiteError ruta={pathname}>
            <Suspense fallback={<LoadingState message="Cargando…" />}>
              <Outlet />
            </Suspense>
          </LimiteError>
        </main>
      </div>
    </div>
  );
}

/**
 * Branding del Sidebar.
 *
 * Esto está fuera del Sidebar porque el Sidebar
 * no debe saber qué es un logo o una aplicación.
 */
function SidebarBrand() {
  return (
    <div className="flex min-w-0 items-center gap-3">
      <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-md bg-primary text-sm font-bold text-primary-foreground">
        I
      </div>

      <span className="truncate font-semibold text-white">
        INPLAZ
      </span>
    </div>
  );
}

export default AppLayout;
