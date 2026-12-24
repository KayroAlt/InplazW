import { Home, PanelsTopLeft, BriefcaseBusiness, Package, UserPlus2, PhoneCallIcon, ShoppingCart, Workflow, Factory, CalculatorIcon, HandCoins, ClipboardList, Tags, CalendarRange, ListOrdered, CirclePlay, BadgeCheck, Blend, ArrowRightLeft, MonitorPlay, NotebookPen, PackageCheck } from "lucide-react";

import type { SidebarItem } from "../../components/navigation";

/**
 * Elemento de navegación específico de la aplicación.
 *
 * Extiende el contrato genérico del Sidebar con la información
 * necesaria para integrar React Router.
 */
export interface NavigationItem extends SidebarItem {
  /**
   * Ruta a la que debe navegar el elemento.
   */
  href: string;

  /**
   * Icono de Lucide utilizado por la aplicación.
   */
  icon?: React.ReactNode;
  requiredRoles?: string[];
}

/**
 * Configuración de navegación de la aplicación.
 *
 * Este archivo sí puede depender de:
 *
 * - React Router
 * - Lucide
 * - permisos
 * - rutas específicas
 * - features de la aplicación
 *
 * El Sidebar genérico no conoce ninguna de estas decisiones.
 */
export const navigationItems: NavigationItem[] = [
  {
    id: "home",
    label: "Inicio",
    href: "/",
    icon: <Home className="size-5" />,
  },
   {
    id: "clientes",
    label: "Contactos/CRM",
    href: "/clientes",
    icon: <UserPlus2 className="size-5" />,
  },
  {
    id: "comercial",
    label: "Ofertas comerciales",
    href: "/requerimientoListPage",
    icon: <BriefcaseBusiness className="size-5" />,
  },
  {
    id: "agenda",
    label: "Seguimiento",
    href: "/agenda",
    icon: <PhoneCallIcon className="size-5" />,
  },
  {
    id: "pedido",
    label: "Pedidos comerciales",
    href: "/pedido",
    icon: <ShoppingCart className="size-5" />,
  },
  {
    id: "pedidos-ids",
    label: "Pedidos e IDs",
    href: "/produccion/pedidos-ids",
    icon: <Tags className="size-5" />,
  },
  {
    id: "programacion",
    label: "Programación",
    href: "/produccion/programacion",
    icon: <CalendarRange className="size-5" />,
  },
  {
    id: "cola-produccion",
    label: "Cola de producción",
    href: "/produccion/cola",
    icon: <ListOrdered className="size-5" />,
  },
  {
    id: "panel-aeropuerto",
    label: "Panel aeropuerto",
    href: "/produccion/panel",
    icon: <MonitorPlay className="size-5" />,
  },
  {
    id: "materiales",
    label: "Materiales y mezclas",
    href: "/produccion/materiales",
    icon: <Blend className="size-5" />,
  },
  {
    id: "liberacion",
    label: "Aceptar y homologar",
    href: "/produccion/liberacion",
    icon: <BadgeCheck className="size-5" />,
  },
  {
    id: "ejecucion",
    label: "Ejecución",
    href: "/produccion/ejecucion",
    icon: <CirclePlay className="size-5" />,
  },
  {
    id: "registro",
    label: "Registro por área",
    href: "/produccion/registro",
    icon: <NotebookPen className="size-5" />,
  },
  {
    id: "wip",
    label: "WIP",
    href: "/produccion/wip",
    icon: <ArrowRightLeft className="size-5" />,
  },
  {
    id: "nepa",
    label: "NEPA",
    href: "/produccion/nepa",
    icon: <PackageCheck className="size-5" />,
  },
  {
    id: "revision-tecnica",
    label: "Revisión técnica",
    href: "/produccion/revisiones-tecnicas",
    icon: <Factory className="size-5" />,
  },
  {
    id: "ordenes-trabajo",
    label: "Órdenes de trabajo",
    href: "/produccion/ordenes-trabajo",
    icon: <ClipboardList className="size-5" />,
    requiredRoles: ["Jefe de Producción"],
  },
  {
    id: "productos",
    label: "Productos",
    href: "/productos",
    icon: <Package className="size-5" />,
  },
  {
    id: "maquinas",
    label: "Máquinas y límites",
    href: "/maquinas",
    icon: <Workflow className="size-5" />,
  },
  {
    id: "simulador",
    label: "Simulador",
    href: "/simulador",
    icon: <CalculatorIcon className="size-5" />,
  },
  {
    id: "admin",
    label: "Usuario", //Como se ve en el navar
    href: "/admin", //usuarios 
    icon: <PanelsTopLeft className="size-5" />,
  },
  {
    id: "cotizador",
    label: "Cotizador",
    href: "/cotizador",
    icon: <HandCoins className="size-5" />,
  },
];
