import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes, useLocation } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { AppError } from "@/app/errors/app-error";
import { RouteGuard } from "@/app/router/route-guard";
import { useAuthStore } from "@/app/store/auth.store";
import LoginPage from "./LoginPage";

const login = vi.fn();

function Ruta() {
  const { pathname, search } = useLocation();
  return <output>{pathname + search}</output>;
}

function abrir(sesionVencida: boolean) {
  useAuthStore.setState({ login, isAuthenticated: false, sesionVencida });
  const protegida = { path: "/registro", element: null, meta: { requiresAuth: true } };
  render(
    <MemoryRouter initialEntries={["/registro?etapa=4"]}>
      <Routes>
        <Route path="/login" element={<LoginPage />} />
        <Route path="/registro" element={<RouteGuard route={protegida} canAccess={() => (useAuthStore.getState().isAuthenticated ? "allowed" : "denied")}><Ruta /></RouteGuard>} />
        <Route path="/" element={<Ruta />} />
      </Routes>
    </MemoryRouter>,
  );
}

async function entrar() {
  const user = userEvent.setup();
  await user.type(screen.getByLabelText("Usuario"), "ana");
  await user.type(screen.getByLabelText("Contraseña"), "clave");
  await user.click(screen.getByRole("button", { name: /Ingresar/ }));
}

describe("LoginPage", () => {
  beforeEach(() => {
    login.mockReset().mockImplementation(async () => { useAuthStore.setState({ isAuthenticated: true, sesionVencida: false }); return true; });
  });

  it("vuelve a la pantalla donde estaba si la sesión venció, y si no entra por Inicio", async () => {
    abrir(true);
    await entrar();
    expect(await screen.findByRole("status")).toHaveTextContent("/registro?etapa=4");
  });

  it("quien cerró sesión entra por Inicio", async () => {
    abrir(false);
    await entrar();
    expect((await screen.findByRole("status")).textContent).toBe("/");
  });

  it("distingue la contraseña equivocada de la falta de conexión", async () => {
    abrir(false);
    login.mockRejectedValueOnce(new AppError("UNAUTHORIZED", "x"));
    await entrar();
    expect(await screen.findByText("El usuario o la contraseña no son correctos.")).toBeInTheDocument();
    login.mockRejectedValueOnce(new AppError("NETWORK_ERROR", "Network Error"));
    await userEvent.setup().click(screen.getByRole("button", { name: /Ingresar/ }));
    expect(await screen.findByText("No hay conexión con el sistema. Revisa la red y vuelve a intentar.")).toBeInTheDocument();
  });
});
