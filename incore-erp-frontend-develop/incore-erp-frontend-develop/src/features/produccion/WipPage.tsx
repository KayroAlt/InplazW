/** WIP: material entre áreas y producto terminado a Almacenes (NEPA), con historial y kardex de cada ID. */
import { Link, useSearchParams } from "react-router-dom";

import { Entregas } from "./wip/Entregas";
import { Kardex } from "./wip/Kardex";
import { Movimientos } from "./wip/Movimientos";
import { Nepa } from "./wip/Nepa";
import "./pedidos-ids/pedidos-ids.css";
import "./programacion/programacion.css";
import "./ejecucion/ejecucion.css";
import "./materiales/materiales.css";

const VISTAS = [
  { id: "entregas", label: "Entre áreas" },
  { id: "nepa", label: "Almacenes (NEPA)" },
  { id: "movimientos", label: "Movimientos" },
  { id: "kardex", label: "Kardex por ID" },
] as const;

export default function WipPage() {
  const [params, setParams] = useSearchParams();
  const vista = VISTAS.find(v => v.id === params.get("vista"))?.id ?? "entregas";
  const orden = Number(params.get("id")) || null;
  const verKardex = (id: number) => setParams({ vista: "kardex", id: String(id) });

  return (
    <main className="pid prg mat mx-auto w-full max-w-[1600px]">
      <header className="pid-top">
        <div>
          <div className="pid-eyebrow">INCORE / Trazabilidad y control</div>
          <h1 className="pid-title">WIP y NEPA</h1>
          <p className="pid-subtitle">Material que pasa de un área a la siguiente y producto terminado que recibe Almacenes</p>
        </div>
        <div className="pid-top-actions">
          <Link className="pid-btn" to="/produccion/ejecucion">Ejecución</Link>
        </div>
      </header>
      <nav className="mat-tabs" aria-label="WIP">
        {VISTAS.map(v => (
          <button key={v.id} type="button" className={`pid-btn${v.id === vista ? " sel" : ""}`} aria-current={v.id === vista ? "page" : undefined} onClick={() => setParams({ vista: v.id })}>{v.label}</button>
        ))}
      </nav>
      {vista === "entregas" && <Entregas />}
      {vista === "nepa" && <Nepa />}
      {vista === "movimientos" && <Movimientos onVerId={verKardex} />}
      {vista === "kardex" && <Kardex orden={orden} onElegir={verKardex} />}
    </main>
  );
}
