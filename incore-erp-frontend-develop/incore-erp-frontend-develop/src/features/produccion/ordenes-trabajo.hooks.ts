
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ordenesTrabajoApi,
  type ActualizarParametrosOTRequest,
} from "@/features/produccion/ordenes-trabajo-api";

export const ordenesTrabajoQueryKeys = {
  all: ["ordenes-trabajo"] as const,

  pedidosHabilitados: () =>
    [...ordenesTrabajoQueryKeys.all, "pedidos-habilitados"] as const,

  parametrosOT: (ordenId: number) =>
    [...ordenesTrabajoQueryKeys.all, "parametros-ot", ordenId] as const,

  historialParametrosOT: (ordenId: number) =>
    [...ordenesTrabajoQueryKeys.all, "historial-parametros", ordenId] as const,
};

export function usePedidosHabilitadosParaOT() {
  return useQuery({
    queryKey: ordenesTrabajoQueryKeys.pedidosHabilitados(),
    queryFn: ordenesTrabajoApi.pedidosHabilitados,
    refetchInterval: 30_000,
  });
}

// ============================================================
// CONSULTAR PARÁMETROS DE OT
// ============================================================

export function useParametrosOT(ordenId: number | null) {
  return useQuery({
    queryKey: ordenId
      ? ordenesTrabajoQueryKeys.parametrosOT(ordenId)
      : [...ordenesTrabajoQueryKeys.all, "parametros-ot", null],

    queryFn: () => {
      if (!ordenId) {
        throw new Error("No se proporcionó el ID de la OT.");
      }

      return ordenesTrabajoApi.obtenerParametrosOT(ordenId);
    },

    enabled: ordenId !== null,
  });
}

// ============================================================
// ACTUALIZAR PARÁMETROS DE OT
// ============================================================

export function useActualizarParametrosOT() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({
      ordenId,
      datos,
    }: {
      ordenId: number;
      datos: ActualizarParametrosOTRequest;
    }) => ordenesTrabajoApi.actualizarParametrosOT(ordenId, datos),

    onSuccess: async (_, variables) => {
      await Promise.all([
        queryClient.invalidateQueries({
          queryKey: ordenesTrabajoQueryKeys.parametrosOT(variables.ordenId),
        }),
        queryClient.invalidateQueries({
          queryKey: ordenesTrabajoQueryKeys.historialParametrosOT(variables.ordenId),
        }),
        queryClient.invalidateQueries({
          queryKey: ordenesTrabajoQueryKeys.pedidosHabilitados(),
        }),
      ]);
    },
  });
}

// ============================================================
// CONSULTAR HISTORIAL DE MODIFICACIONES
// ============================================================

export function useHistorialParametrosOT(ordenId: number | null) {
  return useQuery({
    queryKey: ordenId
      ? ordenesTrabajoQueryKeys.historialParametrosOT(ordenId)
      : [...ordenesTrabajoQueryKeys.all, "historial-parametros", null],

    queryFn: () => {
      if (!ordenId) {
        throw new Error("No se proporcionó el ID de la OT.");
      }

      return ordenesTrabajoApi.obtenerHistorialParametrosOT(ordenId);
    },

    enabled: ordenId !== null,
  });
}

// ============================================================
// CREAR OT DESDE PEDIDO
// ============================================================

export function useCrearOTDesdePedido() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({
      pedidoDetalleId,
      observaciones,
    }: {
      pedidoDetalleId: number;
      observaciones?: string;
    }) =>
      ordenesTrabajoApi.crearDesdePedido(
        pedidoDetalleId,
        observaciones,
      ),

    onSuccess: () => {
      queryClient.invalidateQueries({
        queryKey: ordenesTrabajoQueryKeys.all,
      });

      queryClient.invalidateQueries({
        queryKey: ["comercial", "pedidos"],
      });

      queryClient.invalidateQueries({
        queryKey: ["comercial", "pedidos-detalles"],
      });
    },
  });
}
