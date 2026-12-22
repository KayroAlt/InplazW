/**
 * Panel aeropuerto — trabajos habilitados de un área, para un monitor en la planta.
 * Solo lectura: se actualiza solo y avisa si deja de recibir datos.
 */
import { useMemo, useRef } from "react";
import { Factory, Maximize } from "lucide-react";
import { Link, useSearchParams } from "react-router-dom";

import { LoadingState } from "@/components/ui/States";
import { useAreasProgramacion, usePanel } from "./programacion.hooks";
import { etiquetaCronograma, fmt, mensajeError, normalizar, num, ordenarAreas } from "./programacion.model";
import type { MaterialPanel, PanelArea, ProductoRef } from "./programacion.types";
import "../pedidos-ids/pedidos-ids.css";
import "./programacion.css";
import "./panel-aeropuerto.css";

const hora = (ms: number) => new Date(ms).toLocaleTimeString("es-BO", { hour: "2-digit", minute: "2-digit", hour12: false });
const detalleProducto = (p: ProductoRef | null) => [p?.nombre ?? "Producto", p?.medida].filter(Boolean).join(" · ");

export default function PanelAeropuertoPage() {
  const [params, setParams] = useSearchParams();
  const tablero = useRef<HTMLElement>(null);
  const areasQ = useAreasProgramacion();
  const areas = useMemo(() => ordenarAreas(areasQ.data?.areas ?? []), [areasQ.data]);
  const area = areas.find(a => a.id === Number(params.get("area")))
    ?? areas.find(a => normalizar(a.nombre).includes("extrus"))
    ?? areas[0]
    ?? null;
  const q = usePanel(area?.id ?? null);

  if (areasQ.isLoading) return <LoadingState message="Cargando panel…" />;

  return (
    <main className="pid prg mx-auto w-full max-w-[1920px]">
      <header className="pid-top">
        <div>
          <div className="pid-eyebrow">INCORE / Trazabilidad y control</div>
          <h1 className="pid-title">Panel aeropuerto</h1>
          <p className="pid-subtitle">Trabajos de la jornada por máquina, para el monitor de la planta</p>
        </div>
        <div className="pid-top-actions">
          <Link className="pid-btn" to={area ? `/produccion/cola?area=${area.id}` : "/produccion/cola"}>Volver a la cola</Link>
          <button type="button" className="pid-btn blue" disabled={!q.data} onClick={() => void tablero.current?.requestFullscreen?.()}>
            <Maximize /> Pantalla completa
          </button>
        </div>
      </header>

      {areasQ.error && <div className="pid-banner error" role="alert">{mensajeError(areasQ.error)}</div>}
      {areasQ.isSuccess && !area && (
        <div className="pid-banner">No hay áreas de producción registradas. Créalas en «Máquinas y límites».</div>
      )}

      {area && (
        <>
          <nav className="prg-tabs" aria-label="Áreas de producción">
            {areas.map(a => (
              <button key={a.id} type="button" className={`prg-tab${a.id === area.id ? " sel" : ""}`} aria-pressed={a.id === area.id} onClick={() => setParams({ area: String(a.id) }, { replace: true })}>
                <Factory /> {a.nombre}
              </button>
            ))}
          </nav>
          <section ref={tablero} className="aero" aria-label={`Panel de ${area.nombre}`}>
            {q.error && (
              <p className="aero-alerta" role="alert">
                {q.data ? `Sin conexión con el sistema. Datos de las ${hora(q.dataUpdatedAt)}.` : mensajeError(q.error)}
              </p>
            )}
            {q.data ? <Tablero panel={q.data} actualizado={hora(q.dataUpdatedAt)} /> : !q.error && <p className="aero-vacio">Cargando…</p>}
          </section>
        </>
      )}
    </main>
  );
}

function Tablero({ panel, actualizado }: { panel: PanelArea; actualizado: string }) {
  const { trabajos, siguientes, completados, cronograma } = panel;
  return (
    <>
      <header className="aero-head">
        <div>
          <small>INPLAZ · INCORE / Panel de producción</small>
          <h2>{panel.area.nombre}</h2>
          <span>{cronograma ? `Cronograma ${etiquetaCronograma(cronograma)}` : "Sin cronograma vigente"} · Jornada {panel.jornada_etiqueta}</span>
        </div>
        <div className="aero-resumen">
          <strong>{trabajos.length} {trabajos.length === 1 ? "trabajo activo" : "trabajos activos"}</strong>
          <span>Actualizado {actualizado}</span>
        </div>
      </header>

      <div className="pid-scroll">
        <table className="aero-tabla" aria-label="Trabajos activos">
          <thead>
            <tr>
              <th>Máquina</th><th>ID / producto</th><th className="num">Habilitado kg</th><th className="num">Hecho kg</th>
              <th className="num">Pendiente kg</th><th>Material *</th><th>Va después a</th>
            </tr>
          </thead>
          <tbody>
            {trabajos.length === 0 && <tr><td colSpan={7} className="aero-vacio">No hay trabajos habilitados en esta jornada.</td></tr>}
            {trabajos.map(t => (
              <tr key={t.id}>
                <td>
                  <b className="aero-grande">{t.equipo?.codigo ?? "—"}</b>
                  {t.equipo_real && <small>Se trabaja en {t.equipo_real.codigo}</small>}
                </td>
                <td>
                  <b className="aero-grande">{t.orden_produccion.numero}</b>
                  <small>{detalleProducto(t.producto)}{t.arrastre ? " · Arrastre" : ""}</small>
                </td>
                <td className="num">{fmt(t.kg_habilitados)}</td>
                <td className="num">{fmt(t.kg_hechos)}</td>
                <td className="num"><b className="aero-grande">{fmt(t.kg_saldo)}</b></td>
                <td><Material material={t.material} /></td>
                <td>{t.destino ?? "—"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {cronograma && panel.maquinas_libres.length > 0 && (
        <p className="aero-nota">Máquinas libres: {panel.maquinas_libres.map(m => m.codigo).join(", ")}</p>
      )}

      {siguientes.length > 0 && (
        <>
          <h3>Siguientes trabajos de la semana (no habilitados)</h3>
          <div className="pid-scroll">
            <table className="aero-tabla" aria-label="Siguientes trabajos">
              <thead><tr><th>Máquina</th><th>ID</th><th>Producto</th><th className="num">Por habilitar kg</th></tr></thead>
              <tbody>
                {siguientes.map(s => (
                  <tr key={s.linea_id}>
                    <td>{s.equipo?.codigo ?? "—"}</td><td><b>{s.orden_produccion.numero}</b></td>
                    <td>{detalleProducto(s.producto)}</td><td className="num">{fmt(s.kg_habilitable)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}

      {completados.length > 0 && (
        <>
          <h3>Completados esta semana</h3>
          <div className="pid-scroll">
            <table className="aero-tabla" aria-label="Trabajos completados">
              <thead><tr><th>Jornada</th><th>Máquina</th><th>ID</th><th className="num">Hecho kg</th></tr></thead>
              <tbody>
                {completados.map(c => (
                  <tr key={c.id}>
                    <td>{c.jornada}</td><td>{(c.equipo_real ?? c.equipo)?.codigo ?? "—"}</td>
                    <td><b>{c.orden_produccion.numero}</b></td><td className="num">{fmt(c.kg_hechos)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
      <p className="aero-nota">* Material del ID en toda el área: si está en varias máquinas, lo comparten. Según lo registrado en el sistema.</p>
    </>
  );
}

function Material({ material: m }: { material: MaterialPanel }) {
  const kg = [
    num(m.kg_disponibles) > 0 && `${fmt(m.kg_disponibles)} kg en el área`,
    num(m.kg_en_transito) > 0 && `${fmt(m.kg_en_transito)} kg en camino`,
  ].filter(Boolean).join(" · ");
  return (
    <>
      <span className={`aero-estado ${m.estado}`}>{m.estado_label}</span>
      {kg && <small>{kg}</small>}
    </>
  );
}
