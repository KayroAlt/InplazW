/** Lo último que se usó en este equipo: el área y, en cada área, la máquina. */
import type { AreaRegistro } from "./registro.types";

const CLAVE = "inplaz-anotar-produccion";

interface Ultima {
  area?: AreaRegistro;
  maquinas?: Partial<Record<AreaRegistro, string>>;
}

export function leerUltima(): Ultima {
  try {
    const guardado: unknown = JSON.parse(localStorage.getItem(CLAVE) ?? "{}");
    return guardado && typeof guardado === "object" ? guardado : {};
  } catch {
    return {};
  }
}

export function guardarUltima(area: AreaRegistro, maquina?: string) {
  const { maquinas } = leerUltima();
  try {
    localStorage.setItem(CLAVE, JSON.stringify({ area, maquinas: maquina ? { ...maquinas, [area]: maquina } : maquinas }));
  } catch {
    // Sin espacio o en modo privado: solo se pierde la comodidad.
  }
}
