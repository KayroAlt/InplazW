import { RiskSignal } from "./RiskSignal";
import {
  TARJETAS_ESTADO,
  TARJETAS_RIESGO,
  fmtBs,
  fmtKg,
  type EstadoFiltro,
  type ResumenGrupo,
  type RiesgoFiltro,
} from "./pedidos-ids.model";

const parcial = (flag: boolean) => (flag ? "*" : "");

interface EstadoKpisProps {
  resumen: Record<EstadoFiltro, ResumenGrupo>;
  seleccionado: EstadoFiltro;
  onSelect: (estado: EstadoFiltro) => void;
}

export function EstadoKpis({ resumen, seleccionado, onSelect }: EstadoKpisProps) {
  return (
    <section className="pid-kpis" aria-label="Pedidos por estado">
      {TARJETAS_ESTADO.map(tarjeta => {
        const r = resumen[tarjeta.filtro];
        const sel = seleccionado === tarjeta.filtro;
        return (
          <button
            key={tarjeta.filtro}
            type="button"
            className={`pid-kpi ${tarjeta.tono}${sel ? " sel" : ""}`}
            aria-pressed={sel}
            onClick={() => onSelect(tarjeta.filtro)}
          >
            <small>{tarjeta.titulo}</small>
            <b>{r.pedidos}</b>
            <span>
              {r.ids} ID · {fmtKg(r.kg, 3)} kg{parcial(r.kgParcial)}
              <br />
              {fmtBs(r.importe)}{parcial(r.importeParcial)}
            </span>
          </button>
        );
      })}
    </section>
  );
}

interface RiesgoKpisProps {
  resumen: Record<Exclude<RiesgoFiltro, "">, ResumenGrupo>;
  seleccionado: RiesgoFiltro;
  onSelect: (riesgo: RiesgoFiltro) => void;
}

export function RiesgoKpis({ resumen, seleccionado, onSelect }: RiesgoKpisProps) {
  return (
    <section className="pid-risks" aria-label="Alertas de entrega">
      {TARJETAS_RIESGO.map(tarjeta => {
        const r = resumen[tarjeta.riesgo];
        const sel = seleccionado === tarjeta.riesgo;
        return (
          <button
            key={tarjeta.riesgo}
            type="button"
            className={`pid-risk ${tarjeta.riesgo}${sel ? " sel" : ""}`}
            aria-pressed={sel}
            title={`${tarjeta.ayuda} Pulsa para filtrar.`}
            onClick={() => onSelect(sel ? "" : tarjeta.riesgo)}
          >
            <RiskSignal riesgo={tarjeta.riesgo} label={tarjeta.titulo} />
            <span className="pid-risk-copy">
              <span className="pid-risk-label">{tarjeta.titulo}</span>
              <span className="pid-risk-meta">
                {r.ids} ID · {fmtKg(r.kg)} kg{parcial(r.kgParcial)}
                <br />
                {fmtBs(r.importe)}{parcial(r.importeParcial)}
              </span>
            </span>
            <b className="pid-risk-count">{r.pedidos}</b>
          </button>
        );
      })}
    </section>
  );
}
