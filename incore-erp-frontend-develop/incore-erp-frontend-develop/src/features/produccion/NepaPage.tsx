/** NEPA: nota de entrega de producto terminado a Almacenes, su recepción y su historial. */
import { Link, useNavigate, useSearchParams } from "react-router-dom";

import { CATEGORIA } from "@/app/config/categorias";
import { usePosicion } from "@/hooks/usePosicion";
import { Movimientos } from "./wip/Movimientos";
import { Nepa } from "./wip/Nepa";
import { Pestanas } from "./wip/Pestanas";
import "./pedidos-ids/pedidos-ids.css";
import "./programacion/programacion.css";
import "./ejecucion/ejecucion.css";
import "./materiales/materiales.css";
import "./listas.css";

const VISTAS = [
  { id: "entregas", label: "Entregar y recibir" },
  { id: "historial", label: "Historial" },
] as const;

export default function NepaPage() {
  usePosicion();
  const [params, setParams] = useSearchParams();
  const navigate = useNavigate();
  const vista = VISTAS.find(v => v.id === params.get("vista"))?.id ?? "entregas";

  return (
    <main className={`${CATEGORIA.produccion} pid prg mat pagina-larga mx-auto w-full max-w-[1600px]`}>
      <header className="pid-top">
        <div>
          <div className="pid-eyebrow">INCORE / Producto terminado</div>
          <h1 className="pid-title">NEPA</h1>
          <p className="pid-subtitle">Nota de entrega de producto terminado a Almacenes</p>
        </div>
        <div className="pid-top-actions">
          <Link className="pid-btn" to="/produccion/ejecucion">Ejecución</Link>
          <Link className="pid-btn" to="/produccion/wip">WIP</Link>
        </div>
      </header>
      <Pestanas nombre="NEPA" vistas={VISTAS} vista={vista} onElegir={id => setParams({ vista: id })} />
      {vista === "entregas" && <Nepa />}
      {vista === "historial" && <Movimientos tipo="nepa" onVerId={id => navigate(`/produccion/wip?vista=kardex&id=${id}`)} />}
    </main>
  );
}
