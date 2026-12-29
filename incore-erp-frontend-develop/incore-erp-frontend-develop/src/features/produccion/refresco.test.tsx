/** Lo que se hace en una pantalla de producción tiene que verse en las demás sin recargar. */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, renderHook } from "@testing-library/react";
import type { ReactNode } from "react";
import { describe, expect, it, vi } from "vitest";

const api = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn().mockResolvedValue({}), patch: vi.fn(), delete: vi.fn() }));
vi.mock("@/api/api.config", () => ({ api }));

import { useAccion } from "./materiales/materiales.api";
import { useAccionesCola, useAccionesProgramacion } from "./programacion/programacion.hooks";
import { useAccionTintas } from "./tintas/tintas.api";

const PANTALLAS = [
  ["produccion", "programacion", "trabajos-dia", null, 2],
  ["produccion", "materiales", "ordenes"],
  ["produccion", "ejecucion", "lista"],
  ["produccion", "registro", 12],
  ["produccion", "wip", "entregas"],
];

function preparar<T>(hook: () => T) {
  const client = new QueryClient();
  PANTALLAS.forEach(clave => client.setQueryData(clave, {}));
  client.setQueryData(["productos"], {});
  const wrapper = ({ children }: { children: ReactNode }) => <QueryClientProvider client={client}>{children}</QueryClientProvider>;
  const { result } = renderHook(hook, { wrapper });
  return { hook: () => result.current, viejas: () => PANTALLAS.filter(clave => client.getQueryState(clave)?.isInvalidated), client };
}

describe("refresco entre pantallas de producción", () => {
  it("recibir la mezcla, poner un trabajo, reprogramar y recibir tintas refrescan todas", async () => {
    const mezcla = preparar(useAccion);
    await act(() => mezcla.hook().mutateAsync(() => Promise.resolve()));
    expect(mezcla.viejas()).toEqual(PANTALLAS);
    expect(mezcla.client.getQueryState(["productos"])?.isInvalidated).toBe(false);

    const cola = preparar(useAccionesCola);
    await act(() => cola.hook().habilitar.mutateAsync({ id: 1, jornada: "2026-12-29", lineas: [] }));
    expect(cola.viejas()).toEqual(PANTALLAS);

    const plan = preparar(useAccionesProgramacion);
    await act(() => plan.hook().reprogramar.mutateAsync({ id: 1, motivo: "x", version: 0, lineas: [] }));
    expect(plan.viejas()).toEqual(PANTALLAS);

    const tintas = preparar(useAccionTintas);
    await act(() => tintas.hook().mutateAsync(() => Promise.resolve()));
    expect(tintas.viejas()).toEqual(PANTALLAS);
  });
});
