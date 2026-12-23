/** Materiales y mezclas: materias primas, fórmulas, preparadas de hasta 250 kg y kardex de mezclas. */
import { Link, useSearchParams } from "react-router-dom";

import { TintasAlmacen } from "../tintas/TintasAlmacen";
import { Distribucion } from "./Distribucion";
import { Ejecucion } from "./Ejecucion";
import { KardexMezclas } from "./Kardex";
import { MateriasPrimas } from "./MateriasPrimas";
import { Mezclas } from "./Mezclas";
import { Ordenes } from "./Ordenes";
import { useMaterias } from "./materiales.api";
import { VISTAS, rolMateriales, type Vista } from "./materiales.model";
import "../pedidos-ids/pedidos-ids.css";
import "../programacion/programacion.css";
import "../ejecucion/ejecucion.css";
import "./materiales.css";

export default function MaterialesPage() {
  const [params, setParams] = useSearchParams();
  const { data } = useMaterias();
  const vista: Vista = VISTAS.find(v => v.id === params.get("vista"))?.id ?? "materias";
  const orden = Number(params.get("orden")) || null;
  const ejecutar = (id: number) => setParams({ vista: "ejecucion", orden: String(id) });

  return (
    <main className="pid prg mat mx-auto w-full max-w-[1600px]">
      <header className="pid-top">
        <div>
          <div className="pid-eyebrow">INCORE / Trazabilidad y control</div>
          <h1 className="pid-title">Materiales y mezclas</h1>
          <p className="pid-subtitle">Fórmulas, preparadas de hasta 250 kg y saldo de cada mezcla</p>
        </div>
        <div className="pid-top-actions">
          <span className="pid-chip">{rolMateriales(data)}</span>
          <Link className="pid-btn" to="/produccion/cola">Cola de producción</Link>
        </div>
      </header>
      <nav className="mat-tabs" aria-label="Materiales y mezclas">
        {VISTAS.map(v => (
          <button key={v.id} type="button" className={`pid-btn${v.id === vista ? " sel" : ""}`} aria-current={v.id === vista ? "page" : undefined} onClick={() => setParams({ vista: v.id })}>{v.label}</button>
        ))}
      </nav>
      {vista === "materias" && <MateriasPrimas />}
      {vista === "mezclas" && <Mezclas />}
      {vista === "ordenes" && <Ordenes onEjecutar={ejecutar} />}
      {vista === "ejecucion" && <Ejecucion elegida={orden} onElegir={ejecutar} />}
      {vista === "distribucion" && <Distribucion />}
      {vista === "kardex" && <KardexMezclas />}
      {vista === "tintas" && <TintasAlmacen />}
    </main>
  );
}
