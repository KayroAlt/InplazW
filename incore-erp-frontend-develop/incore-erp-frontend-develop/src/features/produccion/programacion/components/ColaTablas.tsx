/** Tablas de la página «Cola de producción»: trabajos abiertos por máquina e historial. */
import { Fragment } from "react";
import { ArrowDown, ArrowUp } from "lucide-react";

import { fmt, num } from "../programacion.model";
import { etiquetaVersion, moverTrabajo, tonoHabilitacion, trabajosAbiertos } from "../programacion.reportes";
import type { ColaTrabajo, TrabajoCola } from "../programacion.types";
import type { GestionCola } from "../useGestionCola";
import { RetirarSaldo } from "./ColaPartes";

function EstadoTrabajo({ trabajo: t }: { trabajo: TrabajoCola }) {
  return <span className={`prg-chip ${tonoHabilitacion[t.estado]}`} title={t.motivo_liberacion || undefined}>{t.estado_label}</span>;
}

/** Trabajos con saldo de cada máquina, en su orden, con las flechas para cambiarlo. */
export function ColaMaquinas({ cola, equipo, gestion: g, puede }: {
  cola: ColaTrabajo;
  equipo: number | null;
  gestion: GestionCola;
  puede: boolean;
}) {
  const ordenable = puede && cola.puede_habilitar;
  const columnas = puede ? 9 : 8;
  return (
    <div className="pid-scroll">
      <table className="pid-table prg-table" aria-label="Cola habilitada por máquina">
        <thead>
          <tr>
            <th className="left">Orden</th>
            <th className="left">ID / producto</th>
            <th className="left">Cliente</th>
            <th className="left">Ref. / jornada</th>
            <th>Habilitado kg</th>
            <th>Hecho kg</th>
            <th>Saldo kg</th>
            <th className="left">Estado</th>
            {puede && <th>Acción</th>}
          </tr>
        </thead>
        <tbody>
          {cola.maquinas.length === 0 && <tr><td colSpan={columnas} className="pid-empty">El área no tiene máquinas registradas.</td></tr>}
          {cola.maquinas.filter(m => !equipo || m.equipo.id === equipo).map(({ equipo: maquina }) => {
            const abiertos = trabajosAbiertos(cola.trabajos, maquina.id);
            return (
              <Fragment key={maquina.id}>
                <tr className="prg-group">
                  <td className="left" colSpan={6}>
                    <span className="prg-group-name">{maquina.codigo} <small>{abiertos.length} trabajo(s)</small></span>
                  </td>
                  <td>{fmt(abiertos.reduce((s, t) => s + num(t.kg_saldo), 0), 2)}</td>
                  <td colSpan={columnas - 7} />
                </tr>
                {abiertos.length === 0 && <tr className="prg-empty-machine"><td colSpan={columnas}>Sin trabajos habilitados.</td></tr>}
                {abiertos.map(t => (
                  <tr key={t.id} className={`pid-row${t.arrastre ? " prg-arrastre" : ""}`}>
                    <td className="left">
                      <span className="prg-row" style={{ flexWrap: "nowrap" }}>
                        <b>{t.posicion}</b>
                        {ordenable && abiertos.length > 1 && ([[-1, "Subir", ArrowUp], [1, "Bajar", ArrowDown]] as const).map(([paso, texto, Icono]) => {
                          const ids = moverTrabajo(abiertos, t.id, paso);
                          return (
                            <button
                              key={texto}
                              type="button"
                              className="prg-icon-btn"
                              aria-label={`${texto} ${t.orden_produccion.numero} (${t.referencia}) en ${maquina.codigo}`}
                              disabled={!ids || g.ocupado}
                              onClick={() => ids && g.reordenar(maquina.id, ids)}
                            >
                              <Icono />
                            </button>
                          );
                        })}
                      </span>
                    </td>
                    <td className="prg-prod">
                      <b>{t.orden_produccion.numero}{t.pedido ? ` · ${t.pedido.numero}` : ""}</b>
                      {[t.producto?.nombre, t.producto?.medida, t.producto?.material?.toUpperCase()].filter(Boolean).join(" · ") || "—"}
                    </td>
                    <td className="left">{t.pedido?.cliente ?? "—"}</td>
                    <td className="left">{t.referencia}<br />{t.jornada}</td>
                    <td>{fmt(t.kg_habilitados, 2)}</td>
                    <td>{fmt(t.kg_hechos, 2)}</td>
                    <td><b>{fmt(t.kg_saldo, 2)}</b></td>
                    <td className="left">
                      <EstadoTrabajo trabajo={t} />
                      {t.equipo_real && <small className="prg-note"> Se trabaja en {t.equipo_real.codigo}</small>}
                    </td>
                    {puede && <td><RetirarSaldo trabajo={t} gestion={g} /></td>}
                  </tr>
                ))}
              </Fragment>
            );
          })}
        </tbody>
      </table>
    </div>
  );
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
