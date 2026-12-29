import { render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { LimiteError } from "./LimiteError";

const Falla = ({ mensaje }: { mensaje: string }): never => { throw new Error(mensaje); };

describe("LimiteError", () => {
  beforeEach(() => { vi.spyOn(console, "error").mockImplementation(() => {}); });
  afterEach(() => vi.restoreAllMocks());

  it("sin red avisa en lugar de dejar la pantalla en blanco, y no toca lo demás", () => {
    render(<><nav>Menú</nav><LimiteError><Falla mensaje="Failed to fetch dynamically imported module: /WipPage.js" /></LimiteError></>);
    expect(screen.getByRole("alert")).toHaveTextContent("No hay conexión con el sistema");
    expect(screen.getByText("Menú")).toBeInTheDocument();
  });

  it("al ir a otra pantalla la muestra", () => {
    const { rerender } = render(<LimiteError ruta="/a"><Falla mensaje="x is undefined" /></LimiteError>);
    expect(screen.getByRole("alert")).toHaveTextContent("Esta pantalla tuvo una falla");
    rerender(<LimiteError ruta="/b"><p>WIP</p></LimiteError>);
    expect(screen.getByText("WIP")).toBeInTheDocument();
  });
});
