import { lazy } from "react";
import { Navigate } from "react-router-dom";

import type { AppRoute } from "./route.types";

import { comercialRoutes } from "./routes/comercial.routes";
// Layout
const AppLayout = lazy(
  () => import("../../pages/layouts/app-layout"),
);

// Public pages
const LoginPage = lazy(
  () => import("../../features/auth/LoginPage"),
);

// Application pages
const HomePage = lazy(
  () => import("../../pages/home/home-page"),
);

const DashboardPage = lazy(
  () => import("../../pages/dashboard/dashboard-page"),
);

const UiPlaygroundPage = lazy(
  () => import("../../pages/ui-playground/ui-playground-page"),
);

const AdminPage = lazy(
  () => import("../../features/admin/AdminPage"),
);

const ProductosPage = lazy(
  () => import("../../features/productos/ProductosPage"),
);

const WipPage = lazy(() => import("../../features/produccion/WipPage"));
const NepaPage = lazy(() => import("../../features/produccion/NepaPage"));
const RevisionTecnicaPage = lazy(() => import("../../features/produccion/RevisionTecnicaPage"));
const OrdenesTrabajoPage = lazy(() => import("@/features/produccion/OrdenesTrabajoPage"));
const EjecucionPage = lazy(() => import("@/features/produccion/ejecucion/EjecucionPage"));
const RegistroPage = lazy(() => import("@/features/produccion/registro/RegistroPage"));
const LiberacionPage = lazy(() => import("@/features/produccion/liberacion/LiberacionPage"));
const MaterialesPage = lazy(() => import("@/features/produccion/materiales/MaterialesPage"));
const PedidosIdsPage = lazy(() => import("@/features/produccion/PedidosIdsPage"));
const ColaProduccionPage = lazy(() => import("@/features/produccion/programacion/ColaProduccionPage"));
const PanelAeropuertoPage = lazy(() => import("@/features/produccion/programacion/PanelAeropuertoPage"));
const ProgramacionPage = lazy(() => import("@/features/produccion/programacion/ProgramacionPage"));

// Error
const NotFoundPage = lazy(
  () => import("../../pages/not-found/not-found-page"),
);

const CotizadorPage = lazy(
  () => import("../../features/cotizador/CotizadorPage"),
);

export const appRoutes: AppRoute[] = [
  // ============================================================
  // PUBLIC ROUTES
  // Estas rutas NO utilizan AppLayout
  // Por lo tanto NO tienen Sidebar ni Header
  // ============================================================

  {
    path: "/login",
    element: <LoginPage />,
  },

  // ============================================================
  // APPLICATION ROUTES
  // Estas rutas SÍ utilizan AppLayout
  // ============================================================

  {
    element: <AppLayout />,
    meta: {
      requiresAuth: true,
    },
    children: [
      {
        path: "/",
        element: <HomePage />,
      },
      {
        path: "/dashboard",
        element: <DashboardPage />,
      },
      {
        path: "/ui-playground",
        element: <UiPlaygroundPage />,
      },
      {
        path: "/admin",
        element: <AdminPage />,
      },
      {
        path: "/productos",
        element: <ProductosPage />,
      },
      {
        path: "/produccion/wip",
        element: <WipPage />,
      },
      {
        path: "/produccion/nepa",
        element: <NepaPage />,
      },
      {
        path: "/produccion/revisiones-tecnicas",
        element: <RevisionTecnicaPage />,
      },
      {
        path: "/produccion/ordenes-trabajo",
        element: <OrdenesTrabajoPage />,
      },
      {
        path: "/produccion/pedidos-ids",
        element: <PedidosIdsPage />,
      },
      {
        path: "/produccion/pedidos-ids/:id",
        element: <PedidosIdsPage />,
      },
      {
        path: "/produccion/programacion",
        element: <ProgramacionPage />,
      },
      {
        path: "/produccion/cola",
        element: <ColaProduccionPage />,
      },
      {
        path: "/produccion/panel",
        element: <PanelAeropuertoPage />,
      },
      {
        path: "/produccion/materiales",
        element: <MaterialesPage />,
      },
      {
        path: "/produccion/liberacion",
        element: <LiberacionPage />,
      },
      {
        path: "/produccion/ejecucion",
        element: <EjecucionPage />,
      },
      {
        path: "/produccion/registro",
        element: <RegistroPage />,
      },
      {
        path: "/cotizador",
        element: <CotizadorPage />,
      },
      ...comercialRoutes,
    ],
  },

  // ============================================================
  // REDIRECTS
  // ============================================================

  {
    path: "/old-dashboard",
    element: <Navigate to="/dashboard" replace />,
  },

  // ============================================================
  // FALLBACK
  // ============================================================
  {
    path: "*",
    element: <NotFoundPage />,
  },
];
