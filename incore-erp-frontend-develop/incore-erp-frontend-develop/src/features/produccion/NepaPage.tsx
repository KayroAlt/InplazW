/** NEPA: entrega de producto terminado a Almacenes, cuánto falta de cada pedido y la nota de cada entrega. */
import { Link, useLocation, useNavigate, useSearchParams } from "react-router-dom";

import { CATEGORIA } from "@/app/config/categorias";
import { LoadingState } from "@/components/ui/States";
import { usePosicion } from "@/hooks/usePosicion";
import { Aviso } from "./materiales/partes";
import { Avance } from "./nepa/Avance";
import { EntregarRecibir } from "./nepa/EntregarRecibir";
import { HojaNota } from "./nepa/HojaNota";
import { Notas } from "./nepa/Notas";
import { leerVista, type Busqueda, type Vista } from "./nepa/nepa.model";
import { useNepa, useNotas } from "./wip/wip.api";
import type { NepaPendientes } from "./wip/wip.types";
import "./pedidos-ids/pedidos-ids.css";
import "./programacion/programacion.css";
import "./ejecucion/ejecucion.css";
import "./registro/registro.css";
import "./programacion/trabajos-dia.css";
import "./materiales/materiales.css";
import "./listas.css";
import "./wip/wip.css";
import "./nepa/nepa.css";

const CAMPOS_BUSQUEDA = ["q", "ver", "desde", "hasta", "pagina"] as const;

function Pestanas({ datos: d, vista, onElegir }: { datos?: NepaPendientes; vista: Vista; onElegir: (vista: Vista) => void }) {
  const total = useNotas({}).data?.total;
  const faltan = d?.avance.filter(a => !a.completo).length;
  const pestanas: Array<{ id: Vista; label: string; detalle: string }> = [
    { id: "entregas", label: "Entregar y recibir", detalle: d ? `${d.listos.length} ID por entregar, ${d.en_transito.length} ${d.en_transito.length === 1 ? "nota" : "notas"} por recibir${d.diferencias.length ? `, ${d.diferencias.length} por aclarar` : ""}` : "…" },
    { id: "avance", label: "Cuánto falta de cada pedido", detalle: d ? `${faltan} de ${d.avance.length} sin terminar` : "…" },
    { id: "notas", label: "Notas NEPA", detalle: total === undefined ? "…" : `${total} ${total === 1 ? "guardada" : "guardadas"}` },
  ];
  return (
    <nav className="wip-pestanas" aria-label="NEPA">
      {pestanas.map(p => (
        <button key={p.id} type="button" className={`dia-area${p.id === vista ? " sel" : ""}`} aria-current={p.id === vista ? "page" : undefined} onClick={() => onElegir(p.id)}>
          {p.label}<small>{p.detalle}</small>
        </button>
      ))}
    </nav>
  );
}

export default function NepaPage() {
  usePosicion();
  const navigate = useNavigate();
  const { key } = useLocation();
  const [params, setParams] = useSearchParams();
  const vista = leerVista(params.get("vista"));
  const q = useNepa();
  const d = q.data;

  const ir = (nueva: Vista, datos: Busqueda & { nota?: number } = {}, replace = false) => setParams(
    Object.fromEntries(Object.entries({ vista: nueva, ...datos }).filter(([, v]) => v).map(([k, v]) => [k, String(v)])), { replace },
  );
  // Con un enlace directo no hay a dónde volver.
  const volver = () => { if (key === "default") ir("notas"); else void navigate(-1); };
  const verNota = (nota: number) => ir("nota", { nota });
  const busqueda: Busqueda = Object.fromEntries(CAMPOS_BUSQUEDA.flatMap(c => (params.get(c) ? [[c, params.get(c)!]] : [])));
  const filtro = { busqueda, onBuscar: (b: Busqueda) => ir(vista, b, true) };

  return (
    <main className={`${CATEGORIA.produccion} pid prg reg dia mat wip nepa pagina-larga mx-auto w-full max-w-[1600px]`}>
      <header className="pid-top">
        <div>
          <h1 className="pid-title">NEPA</h1>
          <p className="pid-subtitle">Entrega de producto terminado a Almacenes</p>
        </div>
        <div className="pid-top-actions">
          <Link className="pid-btn" to="/produccion/ejecucion">Ejecución</Link>
          <Link className="pid-btn" to="/produccion/wip">WIP</Link>
        </div>
      </header>
      {vista === "nota"
        ? <HojaNota id={Number(params.get("nota")) || null} onVolver={volver} onVerId={id => navigate(`/produccion/wip?vista=recorrido&id=${id}`)} />
        : (
          <>
            <Pestanas datos={d} vista={vista} onElegir={ir} />
            {vista === "notas" ? <Notas {...filtro} onVerNota={verNota} /> : (
              <>
                <Aviso error={q.error} />
                {q.isLoading && <LoadingState message="Cargando entregas a Almacenes…" />}
                {d && vista === "entregas" && <EntregarRecibir datos={d} {...filtro} onVerNota={verNota} />}
                {d && vista === "avance" && <Avance avance={d.avance} {...filtro} onVerNotas={numero => ir("notas", { q: numero })} />}
              </>
            )}
          </>
        )}
    </main>
  );
}
