import { fmt, num } from "../programacion.model";

/** Kg que Calidad rechazó, debajo de lo procesado: se produjeron, pero siguen pendientes. */
export function Rechazado({ kg }: { kg: string | number }) {
  const valor = num(kg);
  return valor > 0.005 ? <small className="prg-rechazado">{fmt(valor)} rechazado</small> : null;
}
