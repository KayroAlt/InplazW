/** La nota NEPA en pantalla: qué ID salieron, con sus cantidades, y quién respondió por cada parte. */
import { LoadingState } from "@/components/ui/States";
import { Aviso } from "../materiales/partes";
import { abrirPdf } from "../wip/comprobante-pdf";
import { useNota } from "../wip/wip.api";
import { fechaCompleta } from "../wip/wip.model";
import type { NotaNepa } from "../wip/wip.types";
import { pdfNota } from "./nota-pdf";
import { estadoNota, textoDiferencia } from "./nepa.model";
import { TablaNota } from "./TablaNota";
import "./nepa.css";

function firmas(n: NotaNepa): Array<[papel: string, nombre: string, detalle: string]> {
  const cerrada = n.cerrada_en ? fechaCompleta(n.cerrada_en) : "";
  const apertura = "Saldo de apertura";
  const entrego: [string, string, string] = [`Entregó, ${n.origen}`, n.entregada_por || apertura, fechaCompleta(n.entregada_en)];
  if (n.estado === "devuelta") return [entrego, ["No la recibió, Almacenes", n.cerrada_por, cerrada]];
  const falta = n.estado === "en_transito" ? "Falta" : n.es_apertura ? apertura : "Sin anotar";
  return [entrego, ["Recibió, Almacenes", n.recibio || falta, ""], ["Autorizó, encargado de Almacenes", n.cerrada_por || falta, cerrada]];
}

export function HojaNota({ id, onVolver, onVerId }: { id: number | null; onVolver: () => void; onVerId: (orden: number) => void }) {
  const q = useNota(id);
  const n = q.data;
  const estado = n && estadoNota(n);
  return (
    <div className="wip-comprobante">
      <div className="reg-linea">
        <button type="button" className="pid-btn" onClick={onVolver}>Volver</button>
        {n && <button type="button" className="pid-btn blue" onClick={() => abrirPdf(pdfNota(n), n.numero)}>Imprimir o PDF</button>}
      </div>
      <Aviso error={q.error} />
      {q.isLoading && <LoadingState message="Cargando nota…" />}
      {n && estado && (
        <article className="pid-card wip-hoja" aria-label={`Nota ${n.numero}`}>
          <div className="reg-linea">
            <div><span className="reg-nota">INPLAZ · Nota de entrega a Almacenes</span><h2>{n.numero}</h2></div>
            <span className={`pid-badge ${estado.tono}`}>{estado.texto}</span>
          </div>
          <div className="wip-ruta"><b>{n.origen} → Almacenes</b><span>Turno {n.turno.toLowerCase()}. Visto bueno de Calidad: {n.calidad_por || "sin anotar"}</span></div>
          <TablaNota nota={n} />
          {n.estado === "devuelta" && <p className="mat-corto"><b>No se recibió:</b> {n.motivo}. El producto siguió en {n.origen}.</p>}
          {n.lineas.map(l => l.diferencia_estado && <p key={l.id} className="mat-corto">{textoDiferencia(l)}</p>)}
          {n.observaciones && <p><b>Observaciones:</b> {n.observaciones}</p>}
          <dl className="wip-firmas nepa-firmas">{firmas(n).map(([papel, nombre, detalle]) => <div key={papel}><dt>{papel}</dt><dd>{nombre}</dd>{detalle && <dd className="reg-nota">{detalle}</dd>}</div>)}</dl>
          <div className="mat-enlaces">{n.lineas.map(l => <button key={l.id} type="button" className="reg-enlace" onClick={() => onVerId(l.orden_produccion.id)}>Recorrido de {l.orden_produccion.numero}</button>)}</div>
        </article>
      )}
    </div>
  );
}
