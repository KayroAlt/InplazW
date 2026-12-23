import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { ejecucionApi } from "./ejecucion.api";
import type { Respuesta } from "./ejecucion.types";

const KEY = ["produccion", "ejecucion"] as const;

export function useEjecucion() {
  return useQuery({ queryKey: [...KEY, "lista"], queryFn: ejecucionApi.listar, refetchInterval: 30_000 });
}

export function useIdEjecucion(id: number | null) {
  return useQuery({
    queryKey: [...KEY, "detalle", id],
    queryFn: () => ejecucionApi.detalle(id!),
    enabled: id !== null,
  });
}

/** Ejecuta una acción de ruta o etapa y refresca Ejecución, Pedidos e IDs, Programación y la cola. */
export function useAccionEjecucion() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (accion: () => Promise<Respuesta>) => accion(),
    // También al fallar: el rechazo habitual es que otro usuario ya avanzó la etapa.
    // Productos: homologar cambia el número que muestran su ficha y su PDF.
    onSettled: () => Promise.all([
      qc.invalidateQueries({ queryKey: ["produccion"] }),
      qc.invalidateQueries({ queryKey: ["productos"] }),
    ]),
  });
}
