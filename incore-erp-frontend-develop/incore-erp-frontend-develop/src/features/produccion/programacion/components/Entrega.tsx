import { addDays, fechaCorta } from "../programacion.model";

/** Fecha de entrega: en rojo si ya venció, en ámbar si cae en la semana del plan o antes. */
export function Entrega({ fecha, hoy, lunes }: { fecha: string | null; hoy: string; lunes: string }) {
  if (!fecha) return <span className="pse-entrega sin">Sin fecha</span>;
  const tono = fecha < hoy ? " vencida" : fecha <= addDays(lunes, 6) ? " pronto" : "";
  return <span className={`pse-entrega${tono}`} title={fecha < hoy ? "Entrega vencida" : undefined}>{fechaCorta(fecha)}</span>;
}
