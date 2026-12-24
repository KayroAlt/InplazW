
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";

import {
  productosCategoriasApi,
  productosApi,
  productosSubcategoriasApi,
} from "./productos.api";

import { fotoComoJpeg } from "./productos.model";

import type { BuscarCatalogoParams } from "./productos.api";

import type {
  Producto,
  ProductoComercialCreate,
} from "./productos.types";

import type {
  BuscarSimilaresResponse,
  ProductoVersion,
} from "@/features/comercial/comercial.types";

// ============================================================
// QUERY KEYS
// ============================================================

export const productosQueryKeys = {
  all: ["productos"] as const,

  categorias: () =>
    [...productosQueryKeys.all, "categorias"] as const,

  catalogo: (params: BuscarCatalogoParams) =>
    [...productosQueryKeys.all, "catalogo", params] as const,

  producto: (id: number) =>
    [...productosQueryKeys.all, "producto", id] as const,

  version: (id: number) =>
    [...productosQueryKeys.all, "version", id] as const,

  lista: () => [...productosQueryKeys.all, "lista"] as const,

  precios: (ids: number[]) => [...productosQueryKeys.all, "precios", ids] as const,

  costoColor: (material: string, color: string) =>
    [...productosQueryKeys.all, "costo-color", material, color] as const,
};

// ============================================================
// CATEGORÍAS
// ============================================================

export function useProductosCategorias() {
  return useQuery({
    queryKey: productosQueryKeys.categorias(),
    queryFn: productosCategoriasApi.list,
  });
}

// ============================================================
// PRODUCTOS DEL CATÁLOGO
// ============================================================

export function useBuscarProductosCatalogo(
  params: BuscarCatalogoParams,
  enabled = true
) {
  return useQuery({
    queryKey: productosQueryKeys.catalogo(params),
    queryFn: () => productosApi.buscarCatalogo(params),
    enabled,
  });
}

// ============================================================
// PRODUCTO
// ============================================================

export function useProducto(id: number, enabled = true) {
  return useQuery({
    queryKey: productosQueryKeys.producto(id),
    queryFn: () => productosApi.get(id),
    enabled: enabled && !!id,
  });
}

/** Foto del producto como data URL en JPEG, para incrustarla en el PDF. */
export function useFotoProducto(url: string | null | undefined) {
  return useQuery({
    queryKey: [...productosQueryKeys.all, "foto", url],
    queryFn: () => fotoComoJpeg(url ?? ""),
    enabled: Boolean(url),
    retry: false,
  });
}

export function useSubirFoto() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, foto }: { id: number; foto: File }) => productosApi.subirFoto(id, foto),
    onSuccess: producto => {
      queryClient.setQueryData(productosQueryKeys.producto(producto.id), producto);
      void queryClient.invalidateQueries({ queryKey: productosQueryKeys.lista() });
    },
  });
}

export function useCambiarDiseno() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, arte, cambio }: { id: number; arte: File; cambio: string }) => productosApi.cambiarDiseno(id, arte, cambio),
    onSuccess: producto => {
      queryClient.setQueryData(productosQueryKeys.producto(producto.id), producto);
      return queryClient.invalidateQueries({ queryKey: productosQueryKeys.lista() });
    },
  });
}

/** Como useProducto, pero siempre vuelve a consultar al abrir. */
export function useProductoAlDia(id: number) {
  return useQuery({
    queryKey: productosQueryKeys.producto(id),
    queryFn: () => productosApi.get(id),
    refetchOnMount: "always",
  });
}

// ============================================================
// LISTADO GENERAL DE PRODUCTOS
// ============================================================

export function useProductos() {
  return useQuery({
    queryKey: productosQueryKeys.lista(),
    queryFn: () => productosApi.list(),
  });
}

// ============================================================
// PRECIO CALCULADO E IMPORTACIÓN
// ============================================================

// El precio sale del Cotizador, que se edita en otra pantalla: se consulta siempre de nuevo.
export function usePrecios(ids: number[]) {
  return useQuery({
    queryKey: productosQueryKeys.precios(ids),
    queryFn: () => productosApi.precios(ids),
    enabled: ids.length > 0,
    staleTime: 0,
  });
}

export function useCostoColor(material: string, color: string) {
  return useQuery({
    queryKey: productosQueryKeys.costoColor(material, color),
    queryFn: () => productosApi.costoColor(material, color),
    enabled: Boolean(material && color),
    staleTime: 0,
  });
}

export function useImportarProductos() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ archivo, simular }: { archivo: File; simular: boolean }) => productosApi.importar(archivo, simular),
    onSuccess: resultado => {
      if (!resultado.simulado) void queryClient.invalidateQueries({ queryKey: productosQueryKeys.all });
    },
  });
}

// ============================================================
// VERSIÓN DE PRODUCTO
// ============================================================

export function useProductoVersion(id: number, enabled = true) {
  return useQuery({
    queryKey: productosQueryKeys.version(id),
    queryFn: () => productosApi.getVersion(id),
    enabled: enabled && !!id,
  });
}

// ============================================================
// PRODUCTOS SIMILARES
// ============================================================

export function useBuscarProductosSimilares() {
  return useMutation<
    BuscarSimilaresResponse,
    Error,
    {
      especificacion_producto_id?: number;
      especificacion_producto_solicitado_version_id?: number;
    }
  >({
    mutationFn: (data) =>
      productosApi.buscarSimilares(data),
  });
}

export function useUpdateProductoVersion() {
  return useMutation({
    mutationFn: ({
      id,
      data,
    }: {
      id: number;
      data: Partial<ProductoVersion>;
    }) => productosApi.updateVersion(id, data),
  });
}

export function useUpdateEspecificacionBolsa() {
  return useMutation({
    mutationFn: ({
      id,
      data,
    }: {
      id: number;
      data: Record<string, unknown>;
    }) => productosApi.updateEspecificacionBolsa(id, data),
  });
}

export function useUpdateEspecificacionBobina() {
  return useMutation({
    mutationFn: ({
      id,
      data,
    }: {
      id: number;
      data: Record<string, unknown>;
    }) => productosApi.updateEspecificacionBobina(id, data),
  });
}

export function useCreateProducto() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (data: Partial<Producto> | FormData) =>
      productosApi.create(data),

    onSuccess: () => {
      queryClient.invalidateQueries({
        queryKey: productosQueryKeys.all,
      });
    },
  });
}

export function useCreateProductoComercial() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (data: ProductoComercialCreate) =>
      productosApi.createComercial(data),

    onSuccess: () => {
      queryClient.invalidateQueries({
        queryKey: productosQueryKeys.all,
      });
    },
  });
}

export function useUpdateProductoComercial() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({
      id,
      data,
    }: {
      id: number;
      data: ProductoComercialCreate;
    }) => productosApi.updateComercial(id, data),

    onSuccess: (_producto, variables) => {
      queryClient.invalidateQueries({
        queryKey: productosQueryKeys.all,
      });

      queryClient.invalidateQueries({
        queryKey: productosQueryKeys.producto(variables.id),
      });
    },
  });
}

export function useUpdateProducto() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({
      id,
      data,
    }: {
      id: number;
      data: Partial<Producto> | FormData;
    }) => productosApi.update(id, data),

    onSuccess: (_producto, variables) => {
      queryClient.invalidateQueries({
        queryKey: productosQueryKeys.all,
      });

      queryClient.invalidateQueries({
        queryKey: productosQueryKeys.producto(variables.id),
      });
    },
  });
}

export function useProductosSubcategorias(categoria?: number) {
  return useQuery({
    queryKey: ["productos", "subcategorias", categoria],
    queryFn: () => productosSubcategoriasApi.list(categoria),
    enabled: Boolean(categoria),
  });
}
