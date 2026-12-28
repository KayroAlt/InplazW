/** Historial de la semana de «Trabajos del día». */
import { fmt } from "../programacion.model";
import { etiquetaVersion, tonoHabilitacion } from "../programacion.reportes";
import type { TrabajoCola } from "../programacion.types";

function EstadoTrabajo({ trabajo: t }: { trabajo: TrabajoCola }) {
  return <span className={`prg-chip ${tonoHabilitacion[t.estado]}`} title={t.motivo_liberacion || undefined}>{t.estado_label}</span>;
}

/** Todas las habilitaciones de la semana, incluidas las completadas, retiradas y sustituidas. */
export function HistorialCola({ trabajos }: { trabajos: TrabajoCola[] }) {
  return (
    <div className="pid-scroll">
      <table className="pid-table prg-table" aria-label="Historial de la semana">
        <thead>
          <tr>
            <th className="left">Jornada</th>
            <th className="left">Ref.</th>
            <th className="left">Versión</th>
            <th className="left">Máquina</th>
            <th className="left">ID</th>
            <th>Habilitado kg</th>
            <th>Hecho kg</th>
            <th>Saldo kg</th>
            <th className="left">Estado</th>
            <th className="left">Habilitó</th>
          </tr>
        </thead>
        <tbody>
          {trabajos.length === 0 && <tr><td colSpan={10} className="pid-empty">Sin habilitaciones en la semana.</td></tr>}
          {trabajos.map(t => (
            <tr key={t.id} className="pid-row">
              <td className="left">{t.jornada}</td>
              <td className="left">{t.referencia}</td>
              <td className="left">{etiquetaVersion(t.version)}</td>
              <td className="left">{t.equipo?.codigo ?? "—"}{t.equipo_real && ` (hecho en ${t.equipo_real.codigo})`}</td>
              <td className="left"><b>{t.orden_produccion.numero}</b></td>
              <td>{fmt(t.kg_habilitados, 2)}</td>
              <td>{fmt(t.kg_hechos, 2)}</td>
              <td>{fmt(t.kg_saldo, 2)}</td>
              <td className="left"><EstadoTrabajo trabajo={t} /></td>
              <td className="left">{t.creado_por ?? "—"}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
