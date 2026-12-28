/** WIP: material que se mueve entre las áreas, con su historial y su kardex. Lo que va a Almacenes está en NEPA. */
import { Link, Navigate, useSearchParams } from "react-router-dom";

import { usePosicion } from "@/hooks/usePosicion";
import { Entregas } from "./wip/Entregas";
import { Kardex } from "./wip/Kardex";
import { KardexArea } from "./wip/KardexArea";
import { Movimientos } from "./wip/Movimientos";
import { Pestanas } from "./wip/Pestanas";
import "./pedidos-ids/pedidos-ids.css";
import "./programacion/programacion.css";
import "./ejecucion/ejecucion.css";
import "./materiales/materiales.css";
import "./listas.css";

const VISTAS = [
  { id: "entregas", label: "Entre áreas" },
  { id: "movimientos", label: "Movimientos" },
  { id: "area", label: "Kardex por área" },
  { id: "kardex", label: "Kardex por ID" },
] as const;

export default function WipPage() {
  usePosicion();
  const [params, setParams] = useSearchParams();
  const vista = VISTAS.find(v => v.id === params.get("vista"))?.id ?? "entregas";
  const orden = Number(params.get("id")) || null;
  const verKardex = (id: number) => setParams({ vista: "kardex", id: String(id) });
  // Enlaces guardados de cuando NEPA era una pestaña de esta pantalla.
  if (params.get("vista") === "nepa") return <Navigate to="/produccion/nepa" replace />;

  return (
    <main className="pid prg mat pagina-larga mx-auto w-full max-w-[1600px]">
      <header className="pid-top">
        <div>
          <div className="pid-eyebrow">INCORE / Trazabilidad y control</div>
          <h1 className="pid-title">WIP</h1>
          <p className="pid-subtitle">Producto en proceso que se mueve de un área a otra</p>
        </div>
        <div className="pid-top-actions">
          <Link className="pid-btn" to="/produccion/ejecucion">Ejecución</Link>
          <Link className="pid-btn" to="/produccion/nepa">NEPA</Link>
        </div>
      </header>
      <Pestanas nombre="WIP" vistas={VISTAS} vista={vista} onElegir={id => setParams({ vista: id })} />
      {vista === "entregas" && <Entregas />}
      {vista === "movimientos" && <Movimientos tipo="areas" onVerId={verKardex} />}
      {vista === "area" && <KardexArea onVerId={verKardex} />}
      {vista === "kardex" && <Kardex orden={orden} onElegir={verKardex} />}
    </main>
  );
}
