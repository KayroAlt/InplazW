/** Guardar desde un formulario que vive dentro de una tarjeta. */
import { useState, type FormEvent } from "react";

import { mensajeError } from "../programacion/programacion.model";
import { useAccion } from "./materiales.api";
import { kilos } from "./materiales.model";

/** Manda un cambio y, ya con los datos al día, avisa. Los errores se quedan en el formulario. */
export function useEnvio(onHecho: (mensaje: string) => void, accion = useAccion) {
  const { mutateAsync, isPending } = accion();
  const [error, setError] = useState("");
  const enviar = (cambio: () => Promise<unknown>, mensaje: string) => {
    setError("");
    // Al refrescar, la tarjeta puede desaparecer: el aviso no depende de que siga en pantalla.
    mutateAsync(cambio).then(() => onHecho(mensaje), e => setError(mensajeError(e)));
  };
  return { enviar, error, setError, ocupado: isPending };
}
/** Lo que necesita un formulario para mostrar cómo va el envío. */
export type Envio = Pick<ReturnType<typeof useEnvio>, "error" | "setError" | "ocupado">;

/** Revisa unos kg escritos: null si están bien. */
export function errorKg(valor: number | null, maximo: number, vacio = "Escribe cuántos kg."): string | null {
  if (valor === null || valor <= 0) return vacio;
  return valor > maximo ? `Como máximo ${kilos(maximo)} kg.` : null;
}

export const alEnviar = (fn: () => void) => (e: FormEvent) => { e.preventDefault(); fn(); };
