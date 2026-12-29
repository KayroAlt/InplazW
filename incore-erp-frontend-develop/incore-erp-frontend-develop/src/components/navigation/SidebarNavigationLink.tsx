import { useEffect, useRef } from "react";
import { NavLink, useLocation } from "react-router-dom";

import type { SidebarItemRenderContext } from "./Sidebar";

import { categoriaDe } from "../../app/config/categorias";
import type { NavigationItem } from "../../app/config/navigation";

interface SidebarNavigationLinkProps {
  item: NavigationItem;

  context: SidebarItemRenderContext;
}

export function SidebarNavigationLink({
  item,
  context,
}: SidebarNavigationLinkProps) {
  const enlace = useRef<HTMLAnchorElement>(null);
  const { pathname } = useLocation();

  // En pantallas bajas el menú se desplaza: la opción abierta tiene que quedar a la vista.
  useEffect(() => {
    if (enlace.current?.getAttribute("aria-current")) enlace.current.scrollIntoView?.({ block: "nearest" });
  }, [pathname]);

  return (
    <NavLink
      ref={enlace}
      to={item.href}
      title={context.collapsed ? item.tooltip : undefined}
      aria-disabled={item.disabled}
      onClick={(event) => {
        if (item.disabled) {
          event.preventDefault();
          return;
        }

        context.closeMobileMenu();
      }}
      className={({ isActive }) =>
        [
          "flex items-center gap-3",
          "rounded-md px-3 py-2.5 [@media(max-height:860px)]:py-1.5",
          "text-sm font-medium",
          "transition-colors",

          context.collapsed && "justify-center px-2",

          item.disabled && "cursor-not-allowed opacity-50",

          isActive && !item.disabled
            ? `${categoriaDe(item.href)} bg-(--cat-fondo) text-white`
            : [
              "text-sidebar-foreground",
              "hover:bg-sidebar-hover",
              "hover:text-sidebar-foreground",
            ].join(" "),
        ]
          .filter(Boolean)
          .join(" ")
      }
    >
      {item.icon && (
        <span className="flex h-5 w-5 shrink-0 items-center justify-center">
          {item.icon}
        </span>
      )}

      {!context.collapsed && <span className="truncate">{item.label}</span>}
    </NavLink>
  );
}

export default SidebarNavigationLink;
