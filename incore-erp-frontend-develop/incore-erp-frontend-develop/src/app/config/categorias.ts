import "../../styles/categorias.css";

/** Color de cada categoría del menú. Para cambiarlo o invertirlo, basta con editar estas líneas. */
export const CATEGORIA = {
  comercial: "cat-azul",
  produccion: "cat-verde",
  administracion: "cat-neutro",
} as const;

/** Color del elemento activo del menú según su ruta. Lo que no es de Producción ni de Administración es Comercial. */
export function categoriaDe(href: string): string {
  if (href.startsWith("/produccion") || href === "/maquinas") return CATEGORIA.produccion;
  if (href === "/" || href.startsWith("/admin")) return CATEGORIA.administracion;
  return CATEGORIA.comercial;
}
