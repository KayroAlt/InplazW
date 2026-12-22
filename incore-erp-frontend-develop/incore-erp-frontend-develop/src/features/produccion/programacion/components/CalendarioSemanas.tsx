import type { ReactNode } from "react";
import { ChevronLeft, ChevronRight } from "lucide-react";

import { DIAS_CORTOS, tituloMes, type SemanaCalendario } from "../programacion.model";

interface CalendarioSemanasProps {
  anio: number;
  mes: number;
  semanas: SemanaCalendario[];
  hoy: string;
  seleccion: string;
  onMes: (delta: -1 | 1) => void;
  onSelect: (lunes: string) => void;
  celda: (semana: SemanaCalendario) => ReactNode;
}

export function CalendarioSemanas({ anio, mes, semanas, hoy, seleccion, onMes, onSelect, celda }: CalendarioSemanasProps) {
  return (
    <section className="prg-cal" aria-label="Calendario de cronogramas">
      <div className="prg-cal-head">
        <button type="button" className="prg-cal-nav" aria-label="Mes anterior" onClick={() => onMes(-1)}><ChevronLeft /></button>
        <h3>{tituloMes(anio, mes)}</h3>
        <button type="button" className="prg-cal-nav" aria-label="Mes siguiente" onClick={() => onMes(1)}><ChevronRight /></button>
      </div>
      <table>
        <thead>
          <tr>
            <th>SEM.</th>
            {DIAS_CORTOS.map(d => <th key={d}>{d}</th>)}
            <th>CRONOGRAMA</th>
          </tr>
        </thead>
        <tbody>
          {semanas.map(s => {
            const actual = hoy >= s.lunes && hoy <= s.domingo;
            const sel = s.lunes === seleccion;
            return (
              <tr
                key={s.lunes}
                className={`prg-week${actual ? " now" : ""}${sel ? " sel" : ""}`}
                onClick={() => onSelect(s.lunes)}
                aria-selected={sel}
                aria-label={`Semana ${s.semana}, del ${s.lunes} al ${s.domingo}`}
              >
                <td>
                  <div className="prg-weeknum">{s.semana}{actual && <small>Actual</small>}</div>
                </td>
                {s.dias.map(d => (
                  <td key={d.iso} className={`prg-day${d.delMes ? "" : " out"}${d.iso === hoy ? " today" : ""}`}>{d.dia}</td>
                ))}
                <td>{celda(s)}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
      <div className="prg-legend">
        <span><i className="pub" />Publicado</span>
        <span><i className="draft" />Borrador</span>
        <span><i className="close" />Pend. cierre</span>
        <span><i className="closed" />Cerrado</span>
        <span><i className="now" />Semana actual</span>
        <span><i className="sel" />Selección</span>
      </div>
    </section>
  );
}
