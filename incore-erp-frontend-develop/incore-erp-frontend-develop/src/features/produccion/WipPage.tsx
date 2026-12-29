/** WIP: pasar material de un área a otra, lo que hay en cada una y el comprobante de cada traspaso. Lo que va a Almacenes está en NEPA. */
import { Link, Navigate, useLocation, useNavigate, useSearchParams } from "react-router-dom";

import { CATEGORIA } from "@/app/config/categorias";
import { usePosicion } from "@/hooks/usePosicion";
import { num } from "./programacion/programacion.model";
import { Comprobante } from "./wip/Comprobante";
import { Comprobantes, type Busqueda } from "./wip/Comprobantes";
import { Inventario } from "./wip/Inventario";
import { PasarMaterial } from "./wip/PasarMaterial";
import { Recorrido } from "./wip/Recorrido";
import { useEntregas, useKardexArea, useMovimientos } from "./wip/wip.api";
import { conKg, diaDe, leerVista, type Vista } from "./wip/wip.model";
import type { FiltroKardexArea } from "./wip/wip.types";
import "./pedidos-ids/pedidos-ids.css";
import "./programacion/programacion.css";
import "./ejecucion/ejecucion.css";
import "./registro/registro.css";
import "./programacion/trabajos-dia.css";
import "./materiales/materiales.css";
import "./listas.css";
import "./wip/wip.css";

const CAMPOS_BUSQUEDA = ["q", "ver", "desde", "hasta", "pagina"] as const;

function Pestanas({ vista, onElegir }: { vista: Vista; onElegir: (vista: Vista) => void }) {
  const hoy = diaDe(new Date());
  const entregas = useEntregas().data;
  const areas = useKardexArea({ desde: hoy, hasta: hoy }).data?.areas;
  const total = useMovimientos({ tipo: "areas" }).data?.total;
  const pestanas: Array<{ id: Vista; label: string; detalle: string }> = [
    { id: "pasar", label: "Pasar material", detalle: entregas ? `${entregas.en_transito.length} por recibir, ${entregas.listos.length + entregas.de_paso.length} por entregar` : "…" },
    { id: "area", label: "Lo que hay en cada área", detalle: areas ? `${conKg(areas.reduce((s, a) => s + num(a.kg), 0))} en planta` : "…" },
    { id: "comprobantes", label: "Comprobantes", detalle: total === undefined ? "…" : `${total} ${total === 1 ? "guardado" : "guardados"}` },
  ];
  return (
    <nav className="wip-pestanas" aria-label="WIP">
      {pestanas.map(p => (
        <button key={p.id} type="button" className={`dia-area${p.id === vista ? " sel" : ""}`} aria-current={p.id === vista ? "page" : undefined} onClick={() => onElegir(p.id)}>
          {p.label}<small>{p.detalle}</small>
        </button>
      ))}
    </nav>
  );
}

export default function WipPage() {
  usePosicion();
  const navigate = useNavigate();
  const { key } = useLocation();
  const [params, setParams] = useSearchParams();
  const vista = leerVista(params.get("vista"));
  const numero = (clave: string) => Number(params.get(clave)) || null;
  // Enlaces guardados de cuando NEPA era una pestaña de esta pantalla.
  if (params.get("vista") === "nepa") return <Navigate to="/produccion/nepa" replace />;

  const ir = (nueva: Vista, datos: Record<string, string | number | null | undefined> = {}, replace = false) => setParams(
    Object.fromEntries(Object.entries({ vista: nueva, ...datos }).filter(([, v]) => v).map(([k, v]) => [k, String(v)])), { replace },
  );
  // Con un enlace directo no hay a dónde volver.
  const volver = () => { if (key === "default") ir("pasar"); else void navigate(-1); };
  const abrir = { onVerComprobante: (wip: number) => ir("comprobante", { wip }), onVerId: (id: number) => ir("recorrido", { id }) };
  const periodo: FiltroKardexArea = {
    ...(numero("area") && { area: numero("area")! }), ...(params.get("desde") && { desde: params.get("desde")! }), ...(params.get("hasta") && { hasta: params.get("hasta")! }),
  };
  const busqueda: Busqueda = Object.fromEntries(CAMPOS_BUSQUEDA.flatMap(c => (params.get(c) ? [[c, params.get(c)!]] : [])));

  return (
    <main className={`${CATEGORIA.produccion} pid prg reg dia mat wip pagina-larga mx-auto w-full max-w-[1600px]`}>
      <header className="pid-top">
        <h1 className="pid-title">WIP</h1>
        <div className="pid-top-actions">
          <Link className="pid-btn" to="/produccion/ejecucion">Ejecución</Link>
          <Link className="pid-btn" to="/produccion/nepa">NEPA</Link>
        </div>
      </header>
      {vista !== "comprobante" && vista !== "recorrido" && <Pestanas vista={vista} onElegir={ir} />}
      {vista === "pasar" && <PasarMaterial area={numero("area")} onElegirArea={area => ir("pasar", { area }, true)} {...abrir} />}
      {vista === "area" && <Inventario filtro={periodo} onFiltrar={f => ir("area", { ...f }, true)} {...abrir} />}
      {vista === "comprobantes" && <Comprobantes busqueda={busqueda} onBuscar={b => ir("comprobantes", { ...b }, true)} {...abrir} />}
      {vista === "comprobante" && <Comprobante id={numero("wip")} onVolver={volver} onVerId={abrir.onVerId} />}
      {vista === "recorrido" && <Recorrido orden={numero("id")} onElegir={id => ir("recorrido", { id }, true)} onVolver={volver} onVerComprobante={abrir.onVerComprobante} />}
    </main>
  );
}
