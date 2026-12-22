/** «Cola de trabajo»: habilitación diaria de kg por máquina y jornada (07:00 → 07:00). */
import { useState } from "react";
import { FileDown } from "lucide-react";

import { fmt, mensajeError } from "../programacion.model";
import { construirPdfCola } from "../programacion-pdf";
import { etiquetaVersion, tonoHabilitacion } from "../programacion.reportes";
import { useGestionCola } from "../useGestionCola";
import { CalendarioMaquinas, HabilitarJornada, RetirarSaldo } from "./ColaPartes";
import { Ventana } from "./Reportes";

export function ColaTrabajoModal({ planId, versionInicial, puede, onCerrar }: {
  planId: number | null;
  versionInicial: number | null;
  puede: boolean;
  onCerrar: () => void;
}) {
  const [jornada, setJornada] = useState<string | undefined>(undefined);
  const [equipo, setEquipo] = useState<number | null>(null);
  const [version, setVersion] = useState<number | null>(versionInicial);

  const g = useGestionCola(planId, {
    ...(jornada ? { jornada } : {}),
    ...(equipo ? { equipo } : {}),
    ...(version !== null ? { version } : {}),
  });
  const { consulta: q, cola: c, mensaje } = g;

  const elegirJornada = (fecha: string, maquina: number | null) => {
    setJornada(fecha);
    setEquipo(maquina);
    g.limpiar();
  };

  const versiones = c ? Array.from({ length: c.cronograma.version + 1 }, (_, i) => c.cronograma.version - i) : [];
  // Se usa el estado local (no la respuesta) para no arrastrar un filtro viejo mientras se recarga.
  const maquinaFiltrada = equipo ? c?.maquinas.find(m => m.equipo.id === equipo) : undefined;

  return (
    <Ventana
      abierta={planId !== null}
      onCerrar={onCerrar}
      ancha
      etiqueta="Cola de trabajo"
      titulo={c ? `Cola de trabajo · Cronograma N° ${c.cronograma.numero} · ${etiquetaVersion(c.version_consultada)}` : "Cola de trabajo"}
      subtitulo={c ? `${c.cronograma.area?.nombre ?? ""} · ${c.historico ? `${etiquetaVersion(c.version_consultada)} · historial` : "Cronograma completo"}` : undefined}
      pie={c && (
        <button type="button" className="pid-btn" onClick={() => construirPdfCola(c).guardar(`Cola_N${c.cronograma.numero}_${c.jornada}`)}>
          <FileDown /> Imprimir / PDF
        </button>
      )}
    >
      {q.error && <div className="pid-banner error" role="alert">{mensajeError(q.error)}</div>}
      {q.isLoading && <p className="pid-empty">Cargando…</p>}
      {mensaje && (
        <div className={`pid-banner ${mensaje.tipo === "error" ? "error" : "ok"}`} role={mensaje.tipo === "error" ? "alert" : "status"}>
          {mensaje.texto}
        </div>
      )}
      {c && (
        <div className="prg-cola">
          {c.cronograma.version > 0 && (
            <div className="prg-row">
              <label className="prg-field-label" htmlFor="prg-cola-version" style={{ margin: 0 }}>Versión</label>
              <select
                id="prg-cola-version"
                className="pid-select"
                value={version ?? c.cronograma.version}
                onChange={e => {
                  const v = Number(e.target.value);
                  setVersion(v === c.cronograma.version ? null : v);
                  g.limpiar();
                }}
              >
                {versiones.map(v => (
                  <option key={v} value={v}>{etiquetaVersion(v)} · {v === c.cronograma.version ? "vigente" : "histórica"}</option>
                ))}
              </select>
            </div>
          )}

          <CalendarioMaquinas cola={c} equipo={equipo} onElegir={elegirJornada} />

          <div className="prg-row" style={{ marginTop: 10 }}>
            <label className="prg-field-label" htmlFor="prg-cola-jornada" style={{ margin: 0 }}>Jornada productiva</label>
            <select
              id="prg-cola-jornada"
              className="pid-select"
              value={c.jornada}
              onChange={e => elegirJornada(e.target.value, equipo)}
            >
              {c.jornadas.map(j => <option key={j.fecha} value={j.fecha}>{j.etiqueta}{j.hoy ? " · hoy" : ""}</option>)}
            </select>
            {maquinaFiltrada && (
              <>
                <b>{maquinaFiltrada.equipo.codigo}</b>
                <button type="button" className="pid-btn mini" onClick={() => elegirJornada(c.jornada, null)}>Ver todas las máquinas</button>
              </>
            )}
          </div>
          <p className="prg-note">
            <b>{c.jornada_etiqueta}</b> · Turnos y operadores se registran en Ejecución.
            {q.isPlaceholderData && <span className="pid-date-today"> Actualizando…</span>}
          </p>

          {c.puede_habilitar && puede ? (
            <>
              <h4>Habilitar jornada</h4>
              <HabilitarJornada
                cola={c}
                borrador={g.borrador}
                ocupado={g.ocupado}
                habilitando={g.habilitando}
                onKg={g.setKg}
                onHabilitar={g.habilitar}
              />
            </>
          ) : (
            <div className="pid-banner">
              {c.puede_habilitar ? "Modo consulta: solo el Jefe de Producción habilita jornadas." : c.motivo_bloqueo}
            </div>
          )}

          <h4>Trabajos de la jornada y arrastre</h4>
          <div className="pid-scroll">
            <table className="pid-table prg-table" aria-label="Trabajos de la jornada">
              <thead>
                <tr>
                  <th className="left">Jornada origen</th>
                  <th className="left">Ref.</th>
                  <th className="left">Versión</th>
                  <th className="left">Máquina</th>
                  <th className="left">ID</th>
                  <th>Habilitado</th>
                  <th>Hecho</th>
                  <th>Saldo</th>
                  <th className="left">Estado</th>
                  {puede && <th>Acción</th>}
                </tr>
              </thead>
              <tbody>
                {c.trabajos.length === 0 && <tr><td colSpan={puede ? 10 : 9} className="pid-empty">Sin trabajos habilitados para esta jornada.</td></tr>}
                {c.trabajos.map(t => (
                  <tr key={t.id} className={`pid-row${t.arrastre ? " prg-arrastre" : ""}`}>
                    <td className="left">{t.jornada}</td>
                    <td className="left">{t.referencia}</td>
                    <td className="left">{etiquetaVersion(t.version)}</td>
                    <td className="left">{t.equipo?.codigo ?? "—"}</td>
                    <td className="left">
                      <b>{t.orden_produccion.numero}</b>
                      <small style={{ display: "block", color: "var(--pid-muted-2)" }}>{t.producto?.nombre ?? ""}</small>
                    </td>
                    <td>{fmt(t.kg_habilitados, 2)}</td>
                    <td>{fmt(t.kg_hechos, 2)}</td>
                    <td>{fmt(t.kg_saldo, 2)}</td>
                    <td className="left">
                      <span className={`prg-chip ${tonoHabilitacion[t.estado]}`} title={t.motivo_liberacion || undefined}>{t.estado_label}</span>
                    </td>
                    {puede && (
                      <td>
                        <RetirarSaldo trabajo={t} gestion={g} />
                      </td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="prg-note">
            Lo hecho se toma de los resultados de producción registrados en esa máquina desde el inicio de la jornada.
            El arrastre conserva la habilitación original sin pedir material de nuevo. Retirar libera solo el saldo pendiente;
            las filas sustituidas o retiradas se mantienen para trazabilidad.
          </p>
        </div>
      )}
    </Ventana>
  );
}
