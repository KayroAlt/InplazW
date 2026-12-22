import axios from "axios";

import { AppError } from "@/app/errors/app-error";

const ACCESS = "access_token";
const REFRESH = "refresh_token";
const BLOQUEO = "incore-renovar-sesion";
const ESPERA_OTRA_PESTANA_MS = 600;

/** La sesión terminó: no hay token de renovación o el backend lo rechazó. */
export class SesionVencidaError extends AppError {
  constructor() {
    super("UNAUTHORIZED", "Tu sesión venció. Vuelve a iniciar sesión.");
  }
}

export const tokens = {
  access: () => localStorage.getItem(ACCESS),
  refresh: () => localStorage.getItem(REFRESH),
  guardar: (access: string, refresh: string) => {
    localStorage.setItem(ACCESS, access);
    localStorage.setItem(REFRESH, refresh);
  },
  borrar: () => {
    localStorage.removeItem(ACCESS);
    localStorage.removeItem(REFRESH);
  },
};

let alVencer: () => void = () => {};

/** La capa de autenticación registra aquí cómo cerrar la sesión, sin que la API dependa de ella. */
export const alVencerSesion = (accion: () => void) => {
  alVencer = accion;
};

export const vencerSesion = () => alVencer();

async function pedirRenovacion(baseURL: string, tokenUsado: string): Promise<string> {
  // Otra petición u otra pestaña ya renovó mientras esta esperaba.
  const yaRenovado = () => {
    const actual = tokens.access();
    return actual && actual !== tokenUsado ? actual : null;
  };
  const previo = yaRenovado();
  if (previo) return previo;

  const refresh = tokens.refresh();
  if (!refresh) throw new SesionVencidaError();

  try {
    // Axios directo: el cliente de la aplicación volvería a interceptar un 401 de aquí.
    const { data } = await axios.post<{ access: string; refresh?: string }>(
      `${baseURL.replace(/\/+$/, "")}/token/refresh/`, { refresh }, { timeout: 10_000 },
    );
    // Si mientras tanto se cerró la sesión o entró otro usuario, no se pisan sus tokens.
    if (tokens.refresh() !== refresh) {
      const otro = yaRenovado();
      if (otro) return otro;
      throw new SesionVencidaError();
    }
    // El backend rota el token de renovación: el anterior queda en la lista negra.
    tokens.guardar(data.access, data.refresh ?? refresh);
    return data.access;
  } catch (error) {
    const status = axios.isAxiosError(error) ? error.response?.status : undefined;
    if (status !== 400 && status !== 401) throw error; // Red o servidor: la sesión puede seguir siendo válida.
    // Sin Web Locks (http fuera de localhost), otra pestaña pudo gastar el mismo token.
    if (tokens.refresh() === refresh) await new Promise(r => setTimeout(r, ESPERA_OTRA_PESTANA_MS));
    const otro = yaRenovado();
    if (otro) return otro;
    throw new SesionVencidaError();
  }
}

let enCurso: Promise<string> | null = null;

/** Un solo intento a la vez: con la rotación, dos renovaciones con el mismo token cerrarían la sesión. */
export function renovarSesion(baseURL: string, tokenUsado: string): Promise<string> {
  enCurso ??= (async () => {
    const pedir = () => pedirRenovacion(baseURL, tokenUsado);
    return navigator.locks ? await navigator.locks.request(BLOQUEO, pedir) : await pedir();
  })().finally(() => {
    enCurso = null;
  });
  return enCurso;
}
