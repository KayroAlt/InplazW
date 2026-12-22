import { fmt } from "../programacion/programacion.model";
import type { ArticuloRef } from "./tintas.types";

/** «7,00 kg» */
export const cantidad = (valor: string | number, articulo: ArticuloRef) => `${fmt(valor, 2)} ${articulo.unidad}`;
