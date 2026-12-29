/** Guardar un traspaso desde su tarjeta. */
import { useState } from "react";

import { useAccionEjecucion } from "../ejecucion/ejecucion.hooks";
import type { Respuesta } from "../ejecucion/ejecucion.types";
import { mensajeError } from "../programacion/programacion.model";

export interface Hecho {
  texto: string;
  /** El comprobante o la nota NEPA que se abre desde el aviso. */
  entrega?: number;
  numero?: string;
}

/** Guarda un traspaso y avisa con su número. Los errores se quedan en el formulario. */
export function useTraspaso(onHecho: (hecho: Hecho) => void) {
  const { mutateAsync, isPending } = useAccionEjecucion();
  const [error, setError] = useState("");
  const enviar = (accion: () => Promise<Respuesta>, texto: string) => {
    setError("");
    // Al refrescar, la tarjeta puede desaparecer: el aviso no depende de que siga en pantalla.
    mutateAsync(accion).then(r => onHecho({ texto, entrega: r.nota ?? r.entrega, numero: r.numero }), e => setError(mensajeError(e)));
  };
  return { enviar, error, setError, ocupado: isPending };
}
