import { useMemo, useState } from "react";
import { ArrowLeft, GripVertical, Plus } from "lucide-react";

import { RiskSignal } from "../../pedidos-ids/RiskSignal";
import { fmt, fmtPct, num } from "../programacion.model";
import { ARRASTRE_IDS } from "./ProgramaTrabajo";
import type { IdPendiente, Maquina } from "../programacion.types";

const normalizar = (s: string) => s.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();

interface IdsPendientesProps {
  pendientes: IdPendiente[];
  cargando: boolean;
  editando: boolean;
  enBorrador: Set<number>;
  seleccion: Set<number>;
  onSeleccion: (seleccion: Set<number>) => void;
  maquinas: Maquina[];
  maquinaDestino: number | null;
  onMaquinaDestino: (id: number) => void;
  onAgregar: (ids: IdPendiente[], equipoId: number) => void;
  hoy: string;
}

function riesgo(p: IdPendiente, hoy: string) {
  const fecha = p.pedido?.fecha_entrega?.slice(0, 10);
  if (!fecha) return { tono: "none" as const, label: "Sin fecha de entrega" };
  const dias = Math.round((new Date(`${fecha}T00:00:00`).getTime() - new Date(`${hoy}T00:00:00`).getTime()) / 86400000);
  if (dias < 0) return { tono: "late" as const, label: `Entrega vencida hace ${-dias} d` };
  if (dias <= 1) return { tono: "red" as const, label: `Entrega en ${dias} d` };
  if (dias <= 3) return { tono: "yellow" as const, label: `Entrega en ${dias} d` };
  return { tono: "green" as const, label: `Entrega en ${dias} d` };
}

export function IdsPendientes({
  pendientes, cargando, editando, enBorrador, seleccion, onSeleccion, maquinas, maquinaDestino, onMaquinaDestino, onAgregar, hoy,
}: IdsPendientesProps) {
  const [busqueda, setBusqueda] = useState("");
  const filas = useMemo(() => {
    const q = normalizar(busqueda.trim());
    if (!q) return pendientes;
    return pendientes.filter(p => normalizar([
      p.orden_produccion.numero, p.pedido?.numero, p.pedido?.cliente, p.producto?.nombre, p.producto?.medida, p.producto?.material,
    ].filter(Boolean).join(" ")).includes(q));
  }, [pendientes, busqueda]);

  const elegidos = pendientes.filter(p => seleccion.has(p.orden_produccion.id));
  const kgElegidos = elegidos.reduce((s, p) => s + num(p.arrastre?.kg_saldo ?? p.kg_libre ?? p.kg_saldo_area), 0);
  const toggle = (id: number) => {
    const n = new Set(seleccion);
    if (n.has(id)) n.delete(id);
    else n.add(id);
    onSeleccion(n);
  };

  return (
    <section className="pid-card prg-card" aria-label="ID pendientes">
      <div className="prg-card-head">
        <h2>ID pendientes</h2>
        <small className="pid-date-today">{pendientes.length} ID con saldo</small>
      </div>
      <input
        className="pid-input prg-pend-search"
        type="search"
        placeholder="Buscar ID, cliente, producto, medida o material"
        aria-label="Buscar ID pendiente"
        value={busqueda}
        onChange={e => setBusqueda(e.target.value)}
      />
      <div className="prg-pend-scroll">
        <table className="pid-table prg-pend">
          <thead>
            <tr>
              {editando && <th>Sel.</th>}
              <th className="left">ID / pedido</th>
              <th className="left">Producto / cliente</th>
              <th className="num">Saldo kg</th>
              <th className="num">Bs ID</th>
              <th>Av.</th>
              {editando && <th />}
            </tr>
          </thead>
          <tbody>
            {cargando && <tr><td colSpan={7} className="pid-empty">Cargando…</td></tr>}
            {!cargando && filas.length === 0 && (
              <tr><td colSpan={7} className="pid-empty">{pendientes.length ? "Sin coincidencias." : "No hay IDs con saldo en esta área."}</td></tr>
            )}
            {filas.map(p => {
              const id = p.orden_produccion.id;
              const yaEsta = enBorrador.has(id);
              const r = riesgo(p, hoy);
              const avance = p.avance_id ?? 0;
              return (
                <tr
                  key={id}
                  className={`pid-row${yaEsta ? " in-plan" : ""}${editando && !yaEsta ? " prg-draggable" : ""}`}
                  draggable={editando && !yaEsta ? true : undefined}
                  title={editando && !yaEsta ? "Arrastra a una máquina del programa" : undefined}
                  onDragStart={editando && !yaEsta ? e => {
                    // Si el ID está marcado se arrastra toda la selección; si no, solo ese ID.
                    const ids = seleccion.has(id) ? [...seleccion].filter(x => !enBorrador.has(x)) : [id];
                    e.dataTransfer.setData("text/plain", `${ARRASTRE_IDS}${ids.join(",")}`);
                    e.dataTransfer.effectAllowed = "copy";
                  } : undefined}
                >
                  {editando && (
                    <td>
                      <input
                        type="checkbox"
                        aria-label={`Seleccionar ${p.orden_produccion.numero}`}
                        disabled={yaEsta}
                        checked={seleccion.has(id)}
                        onChange={() => toggle(id)}
                      />
                    </td>
                  )}
                  <td className="left">
                    <span className="pid-number">{editando && !yaEsta && <GripVertical className="prg-grip-icon" aria-hidden="true" />}<RiskSignal riesgo={r.tono} label={r.label} size="sm" /><b className="pid-link">{p.orden_produccion.numero}</b></span>
                    <small style={{ display: "block", color: "var(--pid-muted-2)" }}>{p.pedido?.numero ?? "—"}</small>
                    {p.ruta_origen === "comercial" && (
                      <span className="prg-chip draft" title={`Sin ruta de producción creada. Ruta prevista: ${p.ruta.join(" → ")}`}>Ruta prevista</span>
                    )}
                  </td>
                  <td className="prg-prod">
                    <b>{p.producto?.nombre ?? "Producto"}</b>
                    {p.pedido?.cliente}<br />
                    {p.arrastre && (
                      <span
                        className="prg-chip prg-chip-saldo"
                        title={`Semana ${p.arrastre.semana_iso}: se programaron ${fmt(p.arrastre.kg_plan)} kg y se hicieron ${fmt(p.arrastre.kg_procesados)} kg${num(p.arrastre.kg_no_conformes) > 0 ? `, ${fmt(p.arrastre.kg_no_conformes)} kg rechazados por Calidad` : ""}`}
                      >
                        Ya estaba en el N° {p.arrastre.cronograma.numero} · {num(p.arrastre.kg_procesados) > 0 ? "faltan" : "sin empezar,"} {fmt(p.arrastre.kg_saldo)} kg
                      </span>
                    )}
                    {[p.producto?.medida, p.producto?.material?.toUpperCase()].filter(Boolean).join(" · ") || "—"}
                  </td>
                  <td className="saldo">
                    <b>{fmt(p.kg_saldo_area)}</b>
                    Libre {fmt(p.kg_libre)}<br />
                    Obj. {fmt(p.kg_objetivo)} · Prod. {fmt(p.kg_hechos_area)}
                  </td>
                  <td className="num">{p.importe_bs ? fmt(p.importe_bs, 2) : "—"}</td>
                  <td>
                    <span className="prg-mini-bar" style={{ ["--pct" as string]: `${Math.min(100, avance)}%` }}>{fmtPct(avance)}</span>
                  </td>
                  {editando && (
                    <td>
                      <button
                        type="button"
                        className="prg-assign"
                        disabled={yaEsta || maquinaDestino === null}
                        title={yaEsta ? "Ya está en el programa" : "Añadir a la máquina seleccionada"}
                        aria-label={`Añadir ${p.orden_produccion.numero}`}
                        onClick={() => maquinaDestino !== null && onAgregar([p], maquinaDestino)}
                      >
                        <Plus />
                      </button>
                    </td>
                  )}
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      {editando ? (
        <div className="prg-pend-foot">
          <span>{elegidos.length} ID · {fmt(kgElegidos, 3)} kg</span>
          <span className="prg-row">
            <select
              className="pid-select"
              aria-label="Máquina destino"
              value={maquinaDestino ?? ""}
              onChange={e => onMaquinaDestino(Number(e.target.value))}
            >
              {maquinas.map(m => <option key={m.id} value={m.id}>{m.codigo}</option>)}
            </select>
            <button
              type="button"
              className="pid-btn blue"
              disabled={!elegidos.length || maquinaDestino === null}
              onClick={() => maquinaDestino !== null && onAgregar(elegidos, maquinaDestino)}
            >
              <ArrowLeft /> Asignar selección
            </button>
          </span>
        </div>
      ) : null}
      <p className="prg-note">
        {editando ? "Arrastra un ID (o los marcados) a una máquina, márcalos y pulsa ←, o usa + para añadir uno. " : ""}
        Saldo = objetivo − conforme en el área. Libre = saldo aún no comprometido en otros cronogramas.
        «Ruta prevista»: el ID aún no tiene ruta de producción creada; se usa la del tipo de producto.
      </p>
    </section>
  );
}
