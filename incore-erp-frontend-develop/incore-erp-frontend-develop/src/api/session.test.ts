/// <reference types="node" />
import { createServer, type Server } from "node:http";
import type { AddressInfo } from "node:net";
import axios from "axios";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { createApiClient } from "./api-client";
import { SesionVencidaError, renovarSesion, tokens } from "./session";

/** Servidor que imita a SimpleJWT: el token de renovación rota y el anterior deja de valer. */
let server: Server;
let base = "";
let access = "";
let refresh = "";
let renovaciones = 0;
let estadoRenovacion = 200;
let alRenovar: () => void = () => {};
let cuerpos: string[] = [];

const crear = (onUnauthorized = vi.fn()) => ({
  onUnauthorized,
  api: createApiClient({
    baseURL: base,
    auth: {
      scheme: "Bearer",
      getToken: tokens.access,
      renew: rechazado => renovarSesion(base, rechazado),
      skipRenew: url => url.startsWith("/auth/login/"),
    },
    onUnauthorized,
  }),
});

beforeEach(async () => {
  axios.defaults.adapter = "http";
  [access, refresh, renovaciones, estadoRenovacion, cuerpos, alRenovar] = ["a1", "r1", 0, 200, [], () => {}];
  tokens.guardar("vencido", "r1");
  server = createServer((req, res) => {
    let cuerpo = "";
    req.on("data", parte => (cuerpo += parte));
    req.on("end", () => {
      const responder = (status: number, data: unknown) => {
        res.writeHead(status, { "Content-Type": "application/json" });
        res.end(JSON.stringify(data));
      };
      if (req.url === "/token/refresh/") {
        renovaciones += 1;
        alRenovar();
        if (estadoRenovacion !== 200) return responder(estadoRenovacion, {});
        if (JSON.parse(cuerpo).refresh !== refresh) return responder(401, { detail: "Token is blacklisted" });
        access = `a${renovaciones + 1}`;
        refresh = `r${renovaciones + 1}`;
        return responder(200, { access, refresh });
      }
      if (req.headers.authorization !== `Bearer ${access}`) return responder(401, { detail: "Given token not valid for any token type" });
      cuerpos.push(cuerpo);
      responder(200, { url: req.url });
    });
  });
  await new Promise<void>(ok => server.listen(0, "127.0.0.1", ok));
  base = `http://127.0.0.1:${(server.address() as AddressInfo).port}`;
});

afterEach(() => {
  server.close();
  localStorage.clear();
});

describe("renovación de la sesión", () => {
  it("renueva una sola vez aunque fallen varias peticiones a la vez", async () => {
    const { api, onUnauthorized } = crear();
    const r = await Promise.all([1, 2, 3, 4].map(n => api.get<{ url: string }>(`/x/${n}`)));
    expect(r.map(x => x.url)).toEqual(["/x/1", "/x/2", "/x/3", "/x/4"]);
    expect(renovaciones).toBe(1);
    expect([tokens.access(), tokens.refresh()]).toEqual(["a2", "r2"]);
    expect(onUnauthorized).not.toHaveBeenCalled();
  });

  it("repite un POST con el mismo contenido", async () => {
    await crear().api.post("/x/", { cantidad: "5.00" });
    expect(cuerpos.map(c => JSON.parse(c))).toEqual([{ cantidad: "5.00" }]);
  });

  it("un 401 tardío usa el token ya renovado", async () => {
    tokens.guardar("a1", "r1");
    await expect(renovarSesion(base, "vencido")).resolves.toBe("a1");
    expect(renovaciones).toBe(0);
  });

  it("avisa que la sesión venció si la renovación se rechaza o falta", async () => {
    const { api, onUnauthorized } = crear();
    refresh = "otro";
    await expect(api.get("/x/")).rejects.toBeInstanceOf(SesionVencidaError);
    tokens.borrar();
    await expect(api.get("/x/")).rejects.toThrow("Tu sesión venció");
    expect(onUnauthorized.mock.calls.every(([e]) => e instanceof SesionVencidaError)).toBe(true);
    expect(onUnauthorized).toHaveBeenCalledTimes(2);
  });

  it("aprovecha la renovación que otra pestaña hizo con el mismo token", async () => {
    refresh = "r9";
    access = "a9";
    alRenovar = () => setTimeout(() => tokens.guardar("a9", "r9"), 100);
    await expect(crear().api.get("/x/")).resolves.toEqual({ url: "/x/" });
  });

  it("no cierra la sesión por un fallo del servidor", async () => {
    const { api, onUnauthorized } = crear();
    estadoRenovacion = 503;
    await expect(api.get("/x/")).rejects.not.toBeInstanceOf(SesionVencidaError);
    expect(onUnauthorized).not.toHaveBeenCalled();
    expect(tokens.refresh()).toBe("r1");
  });

  it("no revive una sesión que se cerró durante la renovación", async () => {
    alRenovar = () => tokens.borrar();
    await expect(crear().api.get("/x/")).rejects.toBeInstanceOf(SesionVencidaError);
    expect(tokens.access()).toBeNull();
  });

  it("no renueva por credenciales incorrectas en el login", async () => {
    await expect(crear().api.post("/auth/login/", {})).rejects.toMatchObject({ code: "UNAUTHORIZED" });
    expect(renovaciones).toBe(0);
  });
});
