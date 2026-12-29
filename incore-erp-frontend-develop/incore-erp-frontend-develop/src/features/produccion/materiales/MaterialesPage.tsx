/** Materiales y mezclas: lo que falta para Extrusión hoy, las materias primas, las recetas y las tintas. */
import { Link, useSearchParams } from "react-router-dom";

import { CATEGORIA } from "@/app/config/categorias";
import { usePosicion } from "@/hooks/usePosicion";
import { TintasAlmacen } from "../tintas/TintasAlmacen";
import { useTintasAlmacen } from "../tintas/tintas.api";
import { useDistribucion, useMaterias, useMezclas, useNecesidades } from "./materiales.api";
import { estadoStock, leerVista, type Vista } from "./materiales.model";
import { MateriasPrimas } from "./MateriasPrimas";
import { MezclasHoy } from "./MezclasHoy";
import { contarEspera, trabajosMezcla } from "./mezclas-hoy.model";
import { Recetas } from "./Recetas";
import "../pedidos-ids/pedidos-ids.css";
import "../programacion/programacion.css";
import "../ejecucion/ejecucion.css";
import "../registro/registro.css";
import "../programacion/trabajos-dia.css";
import "./materiales.css";
import "../listas.css";

/** «3 trabajos esperan». Sin datos todavía, «…». */
const cuenta = (n: number | undefined, uno: string, varios: string, cero: string) => (n === undefined ? "…" : n === 0 ? cero : `${n} ${n === 1 ? uno : varios}`);

export default function MaterialesPage() {
  usePosicion();
  const [params, setParams] = useSearchParams();
  const necesidades = useNecesidades().data;
  const distribucion = useDistribucion().data;
  const materias = useMaterias().data;
  const mezclas = useMezclas().data;
  const tintas = useTintasAlmacen().data;
  const vista = leerVista(params.get("vista"));

  const esperan = necesidades && distribucion && mezclas ? contarEspera(trabajosMezcla(necesidades, necesidades, distribucion, mezclas.mezclas)) : undefined;
  const pestanas: Array<{ id: Vista; label: string; detalle: string }> = [
    { id: "hoy", label: "Mezclas de hoy", detalle: cuenta(esperan, "trabajo espera", "trabajos esperan", "Todo entregado") },
    { id: "materias", label: "Materias primas", detalle: cuenta(materias?.materias_primas.filter(m => estadoStock(m).reponer).length, "por reponer", "por reponer", "Nada por reponer") },
    { id: "recetas", label: "Recetas", detalle: cuenta(mezclas?.mezclas.length, "guardada", "guardadas", "Ninguna todavía") },
    { id: "tintas", label: "Tintas", detalle: cuenta(tintas?.pedidos.filter(p => p.estado === "pendiente").length, "pedido", "pedidos", "Sin pedidos") },
  ];

  return (
    <main className={`${CATEGORIA.produccion} pid prg reg dia mat pagina-larga mx-auto w-full max-w-[1600px]`}>
      <header className="pid-top">
        <h1 className="pid-title">Materiales y mezclas</h1>
        <div className="pid-top-actions"><Link className="pid-btn" to="/produccion/cola">Trabajos del día</Link></div>
      </header>
      <nav className="dia-areas mat-pestanas" aria-label="Materiales y mezclas">
        {pestanas.map(p => (
          <button key={p.id} type="button" className={`dia-area${p.id === vista ? " sel" : ""}`} aria-current={p.id === vista ? "page" : undefined} onClick={() => setParams({ vista: p.id })}>
            {p.label}<small>{p.detalle}</small>
          </button>
        ))}
      </nav>
      {vista === "hoy" && <MezclasHoy inicial={params.get("vista") === "kardex" ? "kardex" : null} />}
      {vista === "materias" && <MateriasPrimas />}
      {vista === "recetas" && <Recetas />}
      {vista === "tintas" && <TintasAlmacen />}
    </main>
  );
}
