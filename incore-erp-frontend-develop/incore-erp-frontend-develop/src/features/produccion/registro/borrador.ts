/**
 * Lo que se está escribiendo en una hoja, mientras no se guarde. Vive en la pestaña del navegador: sobrevive a tocar
 * otra máquina, a cambiar de pantalla y a que venza la sesión. Es de cada usuario y dura lo que un turno.
 */
import { useEffect, useRef, useState, type Dispatch, type SetStateAction } from "react";

import { useAuthStore } from "@/app/store/auth.store";

const PREFIJO = "inplaz-borrador";
const DURA_MS = 12 * 60 * 60 * 1000;

const completa = (clave: string) => `${PREFIJO}/${useAuthStore.getState().user?.id ?? ""}/${clave}`;

function leer<T>(clave: string): T | undefined {
  try {
    const { valor, en } = JSON.parse(sessionStorage.getItem(completa(clave)) ?? "{}") as { valor?: T; en?: number };
    return en && Date.now() - en < DURA_MS ? valor : undefined;
  } catch {
    return undefined;
  }
}

/** Como useState, pero al volver a la hoja sigue lo que se había escrito. `clave`: etapa/formulario/campo. */
export function useBorrador<T>(clave: string, inicial: T): [T, Dispatch<SetStateAction<T>>] {
  const [valor, setValor] = useState<T>(() => leer<T>(clave) ?? inicial);
  const guardado = useRef(valor);
  // Lo que propone el sistema no se guarda: solo lo que alguien cambió.
  useEffect(() => {
    if (guardado.current === valor) return;
    guardado.current = valor;
    try {
      sessionStorage.setItem(completa(clave), JSON.stringify({ valor, en: Date.now() }));
    } catch {
      // Sin espacio o en modo privado: solo se pierde la comodidad.
    }
  }, [clave, valor]);
  return [valor, setValor];
}

/** Ya se guardó: el siguiente formulario empieza limpio. */
export function borrarBorrador(formulario: string) {
  try {
    const inicio = `${completa(formulario)}/`;
    Object.keys(sessionStorage).filter(k => k.startsWith(inicio)).forEach(k => sessionStorage.removeItem(k));
  } catch {
    // Igual que al guardar.
  }
}
