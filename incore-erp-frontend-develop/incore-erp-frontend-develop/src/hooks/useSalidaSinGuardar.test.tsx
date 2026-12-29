import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { BrowserRouter, Link, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { useSalidaSinGuardar } from "./useSalidaSinGuardar";

function Plan({ cambios }: { cambios: boolean }) {
  useSalidaSinGuardar(cambios, "¿Descartarlos?");
  return <><h1>Plan</h1><Link to="/cola">Trabajos del día</Link></>;
}

async function abrir(cambios: boolean) {
  window.history.replaceState(null, "", "/inicio");
  render(
    <BrowserRouter>
      <Routes>
        <Route path="/inicio" element={<Link to="/plan">Ir al plan</Link>} />
        <Route path="/plan" element={<Plan cambios={cambios} />} />
        <Route path="/cola" element={<h1>Cola</h1>} />
      </Routes>
    </BrowserRouter>,
  );
  const user = userEvent.setup();
  await user.click(screen.getByText("Ir al plan"));
  return user;
}

const alCerrar = () => {
  const evento = new Event("beforeunload", { cancelable: true });
  window.dispatchEvent(evento);
  return evento.defaultPrevented;
};

describe("useSalidaSinGuardar", () => {
  const confirmar = vi.spyOn(window, "confirm");
  beforeEach(() => { confirmar.mockReset(); });

  it("sin cambios no pregunta", async () => {
    const user = await abrir(false);
    expect(alCerrar()).toBe(false);
    await user.click(screen.getByText("Trabajos del día"));
    expect(screen.getByRole("heading")).toHaveTextContent("Cola");
    expect(confirmar).not.toHaveBeenCalled();
  });

  it("con cambios, un enlace solo sale si se acepta", async () => {
    const user = await abrir(true);
    confirmar.mockReturnValueOnce(false).mockReturnValueOnce(true);
    await user.click(screen.getByText("Trabajos del día"));
    expect(screen.getByRole("heading")).toHaveTextContent("Plan");
    await user.click(screen.getByText("Trabajos del día"));
    expect(screen.getByRole("heading")).toHaveTextContent("Cola");
    expect(alCerrar()).toBe(false);
  });

  it("con cambios, «Atrás» se deshace si no se acepta", async () => {
    await abrir(true);
    expect(alCerrar()).toBe(true);
    confirmar.mockReturnValueOnce(false).mockReturnValueOnce(true);
    act(() => window.history.back());
    await waitFor(() => expect(confirmar).toHaveBeenCalledTimes(1));
    await waitFor(() => expect(window.location.pathname).toBe("/plan"));
    expect(screen.getByRole("heading")).toHaveTextContent("Plan");
    act(() => window.history.back());
    expect(await screen.findByText("Ir al plan")).toBeInTheDocument();
    expect(confirmar).toHaveBeenCalledTimes(2);
  });
});
