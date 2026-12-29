import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { programacionApi } from "./programacion.api";
import type { ColaParams, LineaInput } from "./programacion.types";

const KEY = ["produccion", "programacion"] as const;
/** Lo que cambia aquí se ve también en Materiales, Ejecución, Anotar producción y WIP. */
const PRODUCCION = ["produccion"] as const;

export function useAreasProgramacion() {
  return useQuery({ queryKey: [...KEY, "areas"], queryFn: programacionApi.areas, staleTime: 60_000 });
}

export function useCronogramas(desde: string, hasta: string) {
  return useQuery({
    queryKey: [...KEY, "lista", desde, hasta],
    queryFn: () => programacionApi.listar({ desde, hasta }),
    placeholderData: previous => previous,
  });
}

export function useTablero(id: number | null) {
  return useQuery({
    queryKey: [...KEY, "tablero", id],
    queryFn: () => programacionApi.tablero(id!),
    enabled: id !== null,
  });
}

export function useTableroIntegral(semana: string, enabled: boolean) {
  return useQuery({
    queryKey: [...KEY, "integral", semana],
    queryFn: () => programacionApi.integral(semana),
    enabled,
  });
}

export function usePendientes(area: number | null, cronograma: number | null) {
  return useQuery({
    queryKey: [...KEY, "pendientes", area, cronograma],
    queryFn: () => programacionApi.pendientes({ area: area!, ...(cronograma ? { cronograma } : {}) }),
    enabled: area !== null,
  });
}

export function useHistorial(id: number | null) {
  return useQuery({
    queryKey: [...KEY, "historial", id],
    queryFn: () => programacionApi.historial(id!),
    enabled: id !== null,
  });
}

export function useDocumento(id: number | null, version: number | null) {
  return useQuery({
    queryKey: [...KEY, "documento", id, version],
    queryFn: () => programacionApi.documento(id!, version),
    enabled: id !== null,
  });
}

export function useEvaluacion(id: number | null) {
  return useQuery({
    queryKey: [...KEY, "evaluacion", id],
    queryFn: () => programacionApi.evaluacion(id!),
    enabled: id !== null,
  });
}

export function useCola(id: number | null, params: ColaParams) {
  return useQuery({
    queryKey: [...KEY, "cola", id, params.jornada ?? null, params.equipo ?? null, params.version ?? null, params.historial ?? null],
    queryFn: () => programacionApi.cola(id!, params),
    enabled: id !== null,
    placeholderData: previous => previous,
  });
}

/** Se consulta cada 30 s, también con la ventana en segundo plano: suele quedar abierto en un monitor. */
export function usePanel(area: number | null) {
  return useQuery({
    queryKey: [...KEY, "panel", area],
    queryFn: () => programacionApi.panel(area!),
    enabled: area !== null,
    // Al rotar, cada área se pide de nuevo: el intervalo se reinicia con cada cambio y no llegaría a cumplirse.
    staleTime: 0,
    refetchInterval: 30_000,
    refetchIntervalInBackground: true,
    // Sin red debe fallar y avisar, no quedarse en pausa con datos viejos.
    networkMode: "always",
  });
}

/** Sin jornada, el servidor responde la que está en curso: así la pantalla pasa sola al día siguiente. */
export function useTrabajosDia(jornada: string | null, area: number | null, enabled: boolean) {
  return useQuery({
    queryKey: [...KEY, "trabajos-dia", jornada, area],
    queryFn: () => programacionApi.trabajosDia({ ...(jornada ? { jornada } : {}), ...(area ? { area } : {}) }),
    enabled,
    placeholderData: previous => previous,
    refetchInterval: 60_000,
  });
}

export function useAccionesCola() {
  const qc = useQueryClient();
  const refrescar = () => qc.invalidateQueries({ queryKey: PRODUCCION });
  return {
    habilitar: useMutation({
      mutationFn: ({ id, jornada, lineas }: { id: number; jornada: string; lineas: Array<{ orden_produccion: number; kg: string }> }) =>
        programacionApi.habilitar(id, { jornada, lineas }),
      onSuccess: refrescar,
    }),
    reordenar: useMutation({
      mutationFn: ({ id, ...datos }: { id: number; jornada: string; equipo: number; habilitaciones: number[] }) =>
        programacionApi.reordenarCola(id, datos),
      // También al fallar: el rechazo habitual es que la cola cambió.
      onSettled: refrescar,
    }),
    retirar: useMutation({
      mutationFn: ({ id, habilitaciones, motivo, jornada }: { id: number; habilitaciones: number[]; motivo: string; jornada?: string }) =>
        programacionApi.retirarHabilitacion(id, { habilitaciones, motivo }, jornada),
      onSuccess: refrescar,
    }),
  };
}

/** Todas las acciones de escritura; al terminar refrescan todas las pantallas de producción. */
export function useAccionesProgramacion() {
  const qc = useQueryClient();
  const refrescar = () => qc.invalidateQueries({ queryKey: PRODUCCION });
  const opciones = { onSuccess: refrescar };
  return {
    crear: useMutation({
      mutationFn: (d: { area_produccion: number; fecha_inicio: string; lineas: LineaInput[] }) => programacionApi.crear(d),
      ...opciones,
    }),
    guardar: useMutation({
      mutationFn: ({ id, ...datos }: { id: number; lineas: LineaInput[]; visto?: string }) => programacionApi.actualizar(id, datos),
      // También al fallar: puede ser que otra persona ya lo haya cambiado.
      onSettled: refrescar,
    }),
    publicar: useMutation({
      mutationFn: async ({ id, lineas, visto }: { id: number; lineas?: LineaInput[]; visto?: string }) => {
        if (lineas) await programacionApi.actualizar(id, { lineas, visto });
        return programacionApi.publicar(id);
      },
      onSettled: refrescar,
    }),
    reprogramar: useMutation({
      mutationFn: ({ id, ...datos }: { id: number; motivo: string; version: number; lineas: LineaInput[] }) =>
        programacionApi.reprogramar(id, datos),
      // También al fallar: puede ser que otra persona ya haya guardado una versión nueva.
      onSettled: refrescar,
    }),
    eliminar: useMutation({ mutationFn: (id: number) => programacionApi.eliminar(id), ...opciones }),
    siguienteCiclo: useMutation({ mutationFn: (id: number) => programacionApi.siguienteCiclo(id), ...opciones }),
  };
}
