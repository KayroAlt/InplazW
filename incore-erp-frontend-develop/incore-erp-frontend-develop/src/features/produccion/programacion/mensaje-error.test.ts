import { describe, expect, it } from "vitest";

import { AppError } from "@/app/errors/app-error";
import { mensajeError } from "./programacion.model";

describe("mensajeError", () => {
  it("dice en español que no hay conexión o que el sistema falló", () => {
    expect(mensajeError(new AppError("NETWORK_ERROR", "Network Error"))).toMatch(/^No hay conexión con el sistema/);
    expect(mensajeError(new AppError("NETWORK_ERROR", "timeout of 10000ms exceeded"))).toMatch(/revisa si el cambio ya quedó guardado/);
    expect(mensajeError(new AppError("SERVER_ERROR", "Request failed with status code 500", { details: "<html>" }))).toMatch(/^El sistema tuvo una falla interna/);
    expect(mensajeError(new AppError("UNKNOWN_ERROR", "Request failed with status code 409"))).toBe("No se pudo completar la operación.");
  });

  it("conserva lo que explica el sistema", () => {
    expect(mensajeError(new AppError("SERVER_ERROR", "Request failed with status code 503", { details: { detail: "Hay un respaldo en curso." } }))).toBe("Hay un respaldo en curso.");
    expect(mensajeError(new Error("Elige otra máquina."))).toBe("Elige otra máquina.");
  });
});
