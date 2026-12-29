/** Flexografía: tintas y solventes, cerrados hasta que hagan falta. El encabezado dice qué está pendiente. */
import { TintasEtapa } from "../tintas/TintasEtapa";
import { useTintasEtapa } from "../tintas/tintas.api";
import { Insumos } from "./Insumos";
import { mayuscula } from "./registro.model";
import type { DatosInsumo, Hoja } from "./registro.types";

export function SeccionTintas({ hoja, etapa, editable, ocupado, onGuardar }: {
  hoja: Hoja;
  etapa: number;
  editable: boolean;
  ocupado: boolean;
  onGuardar: (datos: DatosInsumo) => Promise<boolean>;
}) {
  const pedidos = useTintasEtapa(etapa).data?.pedidos ?? [];
  const porRecibir = pedidos.filter(p => p.estado === "entregado").length;
  const camaras = hoja.insumos.length;
  const sinFinal = hoja.insumos.filter(i => (i.tinta_inicial !== null && i.tinta_final === null) || (i.solvente_inicial !== null && i.solvente_final === null)).length;
  const pendiente = [
    porRecibir > 0 && `${porRecibir} ${porRecibir === 1 ? "pedido" : "pedidos"} por recibir`,
    sinFinal > 0 && `falta el peso final en ${sinFinal} ${sinFinal === 1 ? "cámara" : "cámaras"}`,
  ].filter(Boolean).join(" · ");
  return (
    <details className="pid-card reg-plegado">
      <summary>
        <span><b>Tintas y solventes</b><small>{mayuscula(pendiente) || (camaras ? `${camaras} ${camaras === 1 ? "cámara" : "cámaras"}` : "Pide aquí a Almacenes")}</small></span>
      </summary>
      <TintasEtapa etapa={etapa} camaras={hoja.insumos} />
      <Insumos insumos={hoja.insumos} editable={editable} ocupado={ocupado} onGuardar={onGuardar} />
    </details>
  );
}
