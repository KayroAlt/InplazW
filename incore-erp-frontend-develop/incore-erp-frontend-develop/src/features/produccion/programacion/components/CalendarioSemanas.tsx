import type { ReactNode } from "react";
import { ChevronLeft, ChevronRight } from "lucide-react";

import { DIAS_CORTOS, tituloMes, type SemanaCalendario } from "../programacion.model";

interface CalendarioSemanasProps {
  anio: number;
  mes: number;
  semanas: SemanaCalendario[];
  hoy: string;
  seleccion: string;
  /** Días con entregas que todavía no están en ningún cronograma. */
  entregas: Set<string>;
  onMes: (delta: -1 | 1) => void;
  onSelect: (lunes: string) => void;
  celda: (semana: SemanaCalendario) => ReactNode;
}

export function CalendarioSemanas({ anio, mes, semanas, hoy, seleccion, entregas, onMes, onSelect, celda }: CalendarioSemanasProps) {
  return (
    <section className="pid-card pse-cal" aria-label="Calendario">
      <div className="pse-cal-head">
        <button type="button" className="pse-ico" aria-label="Mes anterior" onClick={() => onMes(-1)}><ChevronLeft /></button>
        <h2>{tituloMes(anio, mes)}</h2>
        <button type="button" className="pse-ico" aria-label="Mes siguiente" onClick={() => onMes(1)}><ChevronRight /></button>
      </div>
      <table>
        <thead>
          <tr>
            <th className="sem">Sem.</th>
            {DIAS_CORTOS.map(d => <th key={d} abbr={d}>{d.charAt(0)}</th>)}
            <th className="plan">Plan</th>
          </tr>
        </thead>
        <tbody>
          {semanas.map(s => (
            <tr key={s.lunes} className={s.lunes === seleccion ? "sel" : undefined} onClick={() => onSelect(s.lunes)}>
              <td>
                <button type="button" aria-pressed={s.lunes === seleccion} aria-label={`Semana ${s.semana}, del ${s.lunes} al ${s.domingo}`}>
                  {s.semana}
                </button>
              </td>
              {s.dias.map(d => (
                <td key={d.iso}>
                  <span className={`pse-dia${d.delMes ? "" : " fuera"}${d.iso === hoy ? " hoy" : ""}`}>
                    {d.dia}
                    {entregas.has(d.iso) && <i role="img" aria-label="Entrega sin programar" title="Entrega sin programar" />}
                  </span>
                </td>
              ))}
              <td className="plan">{celda(s)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <div className="pse-leyenda" aria-hidden="true">
        <span><i className="hoy" />Hoy</span>
        <span><i className="entrega" />Entrega sin programar</span>
      </div>
    </section>
  );
}
