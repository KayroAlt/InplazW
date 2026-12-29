/** El comprobante de un traspaso: qué salió, qué llegó y quién respondió por cada parte. */
import { LoadingState } from "@/components/ui/States";
import { Aviso } from "../materiales/partes";
import { datosComprobante } from "./comprobante.model";
import { imprimirComprobante } from "./comprobante-pdf";
import { HojaNota } from "../nepa/HojaNota";
import { useComprobante } from "./wip.api";

export function Comprobante({ id, onVolver, onVerId }: { id: number | null; onVolver: () => void; onVerId: (orden: number) => void }) {
  const q = useComprobante(id);
  const e = q.data;
  if (e?.nota) return <HojaNota id={e.nota} onVolver={onVolver} onVerId={onVerId} />;
  const c = e && datosComprobante(e);
  return (
    <div className="wip-comprobante">
      <div className="reg-linea">
        <button type="button" className="pid-btn" onClick={onVolver}>Volver</button>
        {e && (
          <div className="dia-botones">
            <button type="button" className="pid-btn" onClick={() => onVerId(e.orden_produccion.id)}>Recorrido de {e.orden_produccion.numero}</button>
            <button type="button" className="pid-btn blue" onClick={() => imprimirComprobante(e)}>Imprimir o PDF</button>
          </div>
        )}
      </div>
      <Aviso error={q.error} />
      {q.isLoading && <LoadingState message="Cargando comprobante…" />}
      {c && (
        <article className="pid-card wip-hoja" aria-label={`Comprobante ${c.numero}`}>
          <div className="reg-linea">
            <div><span className="reg-nota">INPLAZ · {c.titulo}</span><h2>{c.numero}</h2></div>
            <span className={`pid-badge ${c.estado.tono}`}>{c.estado.texto}</span>
          </div>
          <div className="wip-ruta"><b>{c.origen} → {c.destino}</b>{c.sigue && <span>{c.sigue}</span>}</div>
          <dl className="wip-datos">{c.datos.map(([nombre, valor]) => <div key={nombre}><dt>{nombre}</dt><dd>{valor}</dd></div>)}</dl>
          <dl className="wip-pesos">
            {c.pesos.map(([nombre, valor]) => <div key={nombre}><dt>{nombre}</dt><dd className={nombre === "Diferencia" && c.falta ? "mat-mal" : undefined}>{valor}</dd></div>)}
          </dl>
          {c.bobinas && <p className={c.faltanBobinas ? "mat-corto" : undefined}><b>{c.bobinas}</b></p>}
          {c.motivo && <p className="mat-corto">{c.motivo}</p>}
          {c.observaciones && <p><b>Nota:</b> {c.observaciones}</p>}
          <dl className="wip-firmas">{c.personas.map(p => <div key={p.papel}><dt>{p.papel}</dt><dd>{p.nombre}</dd>{p.fecha && <dd className="reg-nota">{p.fecha}</dd>}</div>)}</dl>
        </article>
      )}
    </div>
  );
}
