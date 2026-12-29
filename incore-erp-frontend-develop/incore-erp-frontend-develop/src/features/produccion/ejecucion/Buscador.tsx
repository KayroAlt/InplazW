/** Resultados del buscador de arriba: pantallas del menú y trabajos en curso. Solo consulta los trabajos mientras está abierto. */
import { useNavigate } from "react-router-dom";

import type { NavigationItem } from "@/app/config/navigation";
import { mensajeError, normalizar } from "../programacion/programacion.model";
import { useEjecucion } from "./ejecucion.hooks";
import { filtrarIds, nombreProducto } from "./ejecucion.model";

const MAXIMO = 6;

export function Buscador({ texto, pantallas, onCerrar }: { texto: string; pantallas: NavigationItem[]; onCerrar: () => void }) {
  const navegar = useNavigate();
  const q = useEjecucion();
  const buscado = normalizar(texto);
  if (!buscado) return <p className="text-sm text-muted-foreground">Escribe el número de una OT, un cliente, un producto o el nombre de una pantalla.</p>;

  const halladas = pantallas.filter(p => !p.disabled && typeof p.label === "string" && normalizar(p.label).includes(buscado));
  const todos = q.data?.ids ?? [];
  // Primero los pendientes; los terminados también se buscan.
  const ids = [...filtrarIds(todos, null, texto), ...filtrarIds(todos, "terminado", texto)];
  const trabajos = ids.slice(0, MAXIMO).map(id => ({
    a: `/produccion/ejecucion?id=${id.orden_produccion.id}`,
    titulo: id.orden_produccion.numero,
    detalle: [nombreProducto(id.producto), id.pedido?.cliente].filter(Boolean).join(" · "),
  }));

  const grupo = (nombre: string, filas: Array<{ a: string; titulo: string; detalle?: string }>) => filas.length > 0 && (
    <section aria-label={nombre}>
      <h2 className="text-xs font-medium uppercase tracking-wider text-muted-foreground">{nombre}</h2>
      <ul className="mt-1 min-w-0">
        {filas.map(f => (
          <li key={f.a}>
            <button type="button" data-resultado className="w-full rounded-md px-2 py-2 text-left text-sm text-foreground hover:bg-secondary focus-visible:bg-secondary focus-visible:outline-none" onClick={() => { navegar(f.a); onCerrar(); }}>
              <b className="font-semibold">{f.titulo}</b>
              {f.detalle && <span className="block truncate text-xs text-muted-foreground">{f.detalle}</span>}
            </button>
          </li>
        ))}
      </ul>
    </section>
  );

  return (
    <div className="grid grid-cols-1 gap-3">
      {grupo("Trabajos", trabajos)}
      {ids.length > MAXIMO && <p className="text-xs text-muted-foreground">{ids.length - MAXIMO === 1 ? "Hay 1 trabajo más" : `Hay ${ids.length - MAXIMO} trabajos más`}: escribe más letras para afinar la búsqueda.</p>}
      {grupo("Pantallas", halladas.map(p => ({ a: p.href, titulo: String(p.label) })))}
      {q.isLoading ? <p className="text-sm text-muted-foreground">Buscando…</p>
        : q.error && !q.data ? <p role="alert" className="text-sm text-destructive">No se pudieron buscar los trabajos. {mensajeError(q.error)}</p>
          : !ids.length && !halladas.length && <p className="text-sm text-muted-foreground">No hay trabajos ni pantallas con «{texto.trim()}».</p>}
    </div>
  );
}
