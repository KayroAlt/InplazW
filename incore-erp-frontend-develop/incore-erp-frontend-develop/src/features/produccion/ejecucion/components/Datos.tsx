/** Lo que se consulta de vez en cuando: máquinas, kg y todo lo anotado en cada etapa. */
import { Link } from "react-router-dom";

import { fmt, fmtPct } from "../../programacion/programacion.model";
import { DESPERDICIO, mayuscula } from "../../registro/registro.model";
import { fechaHora } from "../ejecucion.model";
import type { IdEjecucionDetalle, OperacionDetalle } from "../ejecucion.types";
import { SelectMaquina } from "./SelectMaquina";

const ESTADO = { pendiente: "Pendiente", en_proceso: "En proceso", completada: "Terminada" } as const;
const TONO = { pendiente: "neutral", en_proceso: "en_curso", completada: "finalizado" } as const;

function DatosEtapa({ operacion: o, avance, elige, ocupado, onMaquina }: {
  operacion: OperacionDetalle;
  avance: number | null;
  elige: boolean;
  ocupado: boolean;
  onMaquina: (operacion: number, equipo: number) => void;
}) {
  const hecho = [
    o.kg_producidos !== null && `${fmt(o.kg_producidos, 2)} kg`,
    o.unidades_producidas && `${fmt(o.unidades_producidas, 0)} unid.`,
  ].filter(Boolean).join(" · ") || "—";
  const datos: Array<[string, string]> = [
    ["Máquina", o.equipo.codigo],
    ["Hecho", hecho],
    [mayuscula(DESPERDICIO), `${fmt(o.kg_merma, 2)} kg`],
    ["Recibido", o.wip.recibido === null ? "" : `${fmt(o.wip.recibido, 2)} kg`],
    ["Mezcla sin usar", o.mezcla?.disponible ? `${fmt(o.mezcla.disponible, 2)} kg` : ""],
    ["Entregado", `${fmt(o.wip.entregado, 2)} kg`],
    ["Avance", fmtPct(avance)],
  ];
  return (
    <article className="eje-etapa" aria-label={`Datos de ${o.etapa}`}>
      <header><h3>{o.numero}. {o.etapa}</h3><span className={`pid-badge ${TONO[o.estado]}`}>{ESTADO[o.estado]}</span></header>
      {elige && <SelectMaquina operacion={o} ocupado={ocupado} onCambiar={onMaquina} />}
      <dl className="reg-datos">{datos.filter(([, v]) => v).map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}</dl>
      {o.calidad_final?.resultado === "aprobado" && <p className="reg-nota">Calidad aprobada por {o.calidad_final.usuario} el {fechaHora(o.calidad_final.fecha)}{o.calidad_final.observaciones && `: ${o.calidad_final.observaciones}`}</p>}
      {o.motivo_cierre && <p className="reg-nota">Motivo al terminar: {o.motivo_cierre}</p>}
      {o.reaperturas.slice(o.paso === "producir" || o.paso === "calidad" ? 1 : 0).map(r => (
        <p key={r.id} className="reg-nota">Reabierta por {r.usuario} el {fechaHora(r.fecha)}: {r.motivo}. Rechazo de Calidad: {r.rechazo || "sin detalle"}</p>
      ))}
      {(o.resultados.length > 0 || o.mermas.length > 0) && (
        <details className="reg-mas">
          <summary>Todo lo anotado ({o.resultados.length + o.mermas.length})</summary>
          <div className="pid-scroll">
            <table className="pid-table" aria-label={`Registros de ${o.etapa}`}>
              <thead><tr><th className="left">Fecha</th><th className="left">Lote / tipo</th><th>Cantidad</th><th>Peso kg</th></tr></thead>
              <tbody>
                {o.resultados.map(r => (
                  <tr key={`r${r.id}`} title={r.observaciones || undefined}>
                    <td className="left">{fechaHora(r.fecha)}</td>
                    <td className="left">{r.lote}{r.bobinas ? ` · ${r.bobinas} bobina(s)` : ""}</td>
                    <td>{fmt(r.cantidad, 2)} {r.unidad}</td>
                    <td>{fmt(r.peso_kg ?? (r.unidad === "kg" ? r.cantidad : null), 2)}</td>
                  </tr>
                ))}
                {o.mermas.map(m => (
                  <tr key={`m${m.id}`} title={m.observaciones || undefined}>
                    <td className="left">{fechaHora(m.fecha)}</td>
                    <td className="left">{mayuscula(DESPERDICIO)} · {m.clasificacion}</td>
                    <td>{fmt(m.cantidad, 2)} {m.unidad}</td>
                    <td>{m.unidad === "kg" ? fmt(m.cantidad, 2) : "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </details>
      )}
    </article>
  );
}

export function Datos({ id: d, ocupado, onMaquina }: { id: IdEjecucionDetalle; ocupado: boolean; onMaquina: (operacion: number, equipo: number) => void }) {
  const unidad = d.producto?.unidad || "unid.";
  return (
    <details className="pid-card reg-plegado eje-ficha">
      <summary><span>Ver más datos</span></summary>
      <dl className="reg-datos">
        <div><dt>Pedido</dt><dd>{d.pedido?.numero ?? "—"}</dd></div>
        <div><dt>Objetivo</dt><dd>{fmt(d.objetivo, 2)} {unidad}{d.kg_objetivo && unidad !== "kg" ? ` · ${fmt(d.kg_objetivo)} kg` : ""}</dd></div>
        <div><dt>Avance del ID</dt><dd>{fmtPct(d.avance_id)}</dd></div>
        {d.producto?.material && <div><dt>Material</dt><dd>{d.producto.material.toUpperCase()}</dd></div>}
      </dl>
      {d.operaciones.map((o, i) => (
        <DatosEtapa
          key={o.id}
          operacion={o}
          avance={d.fases?.[i]?.avance ?? null}
          // Al aprobar y al iniciar, la máquina se elige arriba.
          elige={d.puede_gestionar && o.estado === "pendiente" && o.alternativas.length > 1 && d.paso !== "aprobar" && o.paso !== "iniciar"}
          ocupado={ocupado}
          onMaquina={onMaquina}
        />
      ))}
      <p className="eje-enlaces">
        {d.pedido && <Link className="pid-link" to={`/produccion/pedidos-ids/${d.pedido.id}`}>Ver el pedido</Link>}
        <Link className="pid-link" to={`/produccion/wip?vista=kardex&id=${d.orden_produccion.id}`}>Kardex del ID</Link>
      </p>
    </details>
  );
}
