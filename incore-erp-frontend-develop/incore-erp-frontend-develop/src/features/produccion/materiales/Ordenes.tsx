/** Órdenes de preparada: qué falta para la cola de Extrusión y cómo se reparte en cargas de 250 kg. */
import { useState } from "react";

import { LoadingState } from "@/components/ui/States";
import { fmt, num } from "../programacion/programacion.model";
import { materialesApi, useAccion, useMaterias, useMezclas, useNecesidades, useOrdenes } from "./materiales.api";
import { ESTADO_ORDEN, costoMezcla, describirCargas, dividirEnCargas, faltantes, fechaCorta, leerNumero, repartir } from "./materiales.model";
import type { Mezcla, Necesidades, OrdenPreparada } from "./materiales.types";
import { Aviso, Campo, PedirMotivo } from "./partes";

const kg = (n: number | string | null) => fmt(n, 3);

function TablaNecesidades({ datos, mezclas, gestiona, enCarrito, onAnadir }: {
  datos: Necesidades;
  mezclas: Mezcla[];
  gestiona: boolean;
  enCarrito: Set<number>;
  onAnadir: (mezcla: number, kg: string) => void;
}) {
  const accion = useAccion();
  const nombre = (id: number) => mezclas.find(m => m.id === id)?.nombre_completo ?? "—";
  return (
    <section className="pid-card prg-card mat-bloque" aria-label="Necesidades de la cola">
      <div className="prg-card-head"><h2>Lo que pide la cola de Extrusión</h2></div>
      <Aviso error={accion.error} />
      {datos.ids.length === 0 ? (
        <p className="pid-empty">No hay trabajos habilitados en Extrusión hasta esta fecha. Habilítalos en la Cola de producción.</p>
      ) : (
        <>
          <div className="pid-scroll">
            <table className="pid-table prg-table">
              <thead><tr><th className="left">ID / pedido</th><th className="left">Producto</th><th className="left">Mezcla</th><th>Kg por procesar</th><th>Kg ya entregados</th><th>Kg por suministrar</th></tr></thead>
              <tbody>
                {datos.ids.map(i => (
                  <tr key={i.orden_produccion.id} className="pid-row">
                    <td className="left prg-idcell"><b>{i.orden_produccion.numero}</b>{i.pedido?.numero}</td>
                    <td className="prg-prod"><b>{i.producto?.nombre ?? "Producto"}</b>{[i.producto?.material, i.producto?.medida].filter(Boolean).join(" · ")}</td>
                    <td className="left">
                      {gestiona ? (
                        <select
                          className="pid-select mat-select"
                          aria-label={`Mezcla de ${i.orden_produccion.numero}`}
                          disabled={accion.isPending}
                          value={i.mezcla ?? ""}
                          onChange={e => { const elegida = Number(e.target.value); accion.mutate(() => materialesApi.asignar(i.orden_produccion.id, elegida)); }}
                        >
                          <option value="" disabled>Elegir mezcla…</option>
                          {mezclas.filter(m => m.activo || m.id === i.mezcla).map(m => <option key={m.id} value={m.id}>{m.codigo} · {m.nombre_completo}</option>)}
                        </select>
                      ) : i.mezcla ? nombre(i.mezcla) : "Sin elegir"}
                    </td>
                    <td>{kg(i.kg_por_procesar)}</td><td>{kg(i.kg_entregados)}</td><td><b>{kg(i.kg_por_suministrar)}</b></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {datos.mezclas.length > 0 && (
            <div className="pid-scroll mat-bloque">
              <table className="pid-table prg-table">
                <thead><tr><th className="left">Mezcla</th><th>Por suministrar</th><th>Saldo disponible</th><th>Preparadas pendientes</th><th>Por preparar</th><th /></tr></thead>
                <tbody>
                  {datos.mezclas.map(m => (
                    <tr key={m.mezcla} className="pid-row">
                      <td className="left"><b>{nombre(m.mezcla)}</b></td>
                      <td>{kg(m.kg_por_suministrar)}</td><td>{kg(m.kg_disponibles)}</td><td>{kg(m.kg_pendientes)}</td><td><b>{kg(m.kg_por_preparar)}</b></td>
                      <td>
                        {num(m.kg_por_preparar) <= 0 ? <span className="pid-badge finalizado">Cubierto</span>
                          : gestiona && <button type="button" className="pid-btn mini blue" disabled={enCarrito.has(m.mezcla)} onClick={() => onAnadir(m.mezcla, String(Number(m.kg_por_preparar)))}>{enCarrito.has(m.mezcla) ? "Añadida" : "Añadir"}</button>}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </>
      )}
    </section>
  );
}

/** Reparto por carga: una columna por preparada, como en la hoja del prototipo. */
export function TablaReparto({ filas, cargas, veCostos }: {
  filas: Array<{ nombre: string; porcentaje: string; costo_kg: string | null }>;
  cargas: Array<{ titulo: string; kg: number }>;
  veCostos: boolean;
}) {
  const porcentajes = filas.map(f => num(f.porcentaje));
  const columnas = cargas.map(c => repartir(c.kg, porcentajes));
  const total = cargas.reduce((s, c) => s + c.kg, 0);
  const costo = costoMezcla(filas);
  return (
    <div className="pid-scroll">
      <table className="pid-table prg-table mat-reparto">
        <thead><tr><th className="left">Materia prima</th><th>%</th><th>Cantidad total kg</th>{veCostos && <><th>Bs/kg</th><th>Total Bs</th></>}{cargas.map(c => <th key={c.titulo}>{c.titulo}</th>)}</tr></thead>
        <tbody>
          {filas.map((f, i) => {
            const suma = columnas.reduce((s, c) => s + c[i], 0);
            return (
              <tr key={f.nombre}>
                <td className="left">{f.nombre}</td><td>{fmt(f.porcentaje, num(f.porcentaje) % 1 ? 3 : 0)}%</td><td className="mat-total">{kg(suma)}</td>
                {veCostos && <><td>{fmt(f.costo_kg, 4)}</td><td>{f.costo_kg === null ? "—" : fmt(suma * num(f.costo_kg), 2)}</td></>}
                {columnas.map((c, j) => <td key={cargas[j].titulo}>{kg(c[i])}</td>)}
              </tr>
            );
          })}
        </tbody>
        <tfoot>
          <tr className="prg-total">
            <td className="left">TOTAL</td><td>100%</td><td>{kg(total)}</td>
            {veCostos && <><td>{fmt(costo, 4)}</td><td>{costo === null ? "—" : fmt(total * costo, 2)}</td></>}
            {cargas.map(c => <td key={c.titulo}>{kg(c.kg)}</td>)}
          </tr>
        </tfoot>
      </table>
    </div>
  );
}

function ListaOrdenes({ ordenes, gestiona, veCostos, onEjecutar }: { ordenes: OrdenPreparada[]; gestiona: boolean; veCostos: boolean; onEjecutar: (id: number) => void }) {
  const accion = useAccion();
  const [abierta, setAbierta] = useState<number | null>(null);
  const [anular, setAnular] = useState<OrdenPreparada | null>(null);
  const orden = ordenes.find(o => o.id === abierta);
  return (
    <section className="pid-card prg-card mat-bloque" aria-label="Órdenes de mezclado">
      <div className="prg-card-head"><h2>Órdenes de mezclado</h2></div>
      <div className="pid-scroll">
        <table className="pid-table prg-table">
          <thead><tr><th className="left">Orden</th><th className="left">Fecha</th><th className="left">Mezcla</th><th>Kg previstos</th><th>Kg reales</th><th>Cargas</th><th className="left">Estado</th><th /></tr></thead>
          <tbody>
            {ordenes.length === 0 && <tr><td colSpan={8} className="pid-empty">Todavía no hay órdenes.</td></tr>}
            {ordenes.map(o => {
              const pendientes = o.preparadas.filter(p => p.estado === "pendiente").length;
              return (
                <tr key={o.id} className={`pid-row${o.id === abierta ? " open" : ""}`}>
                  <td className="left"><button type="button" className="pid-link" aria-expanded={o.id === abierta} onClick={() => setAbierta(o.id === abierta ? null : o.id)}>{o.numero}</button></td>
                  <td className="left">{fechaCorta(o.fecha_programada)}</td>
                  <td className="prg-prod"><b>{o.mezcla.nombre_completo}</b>{o.motivo_anulacion && `Anulada: ${o.motivo_anulacion}`}</td>
                  <td>{kg(o.kg_previstos)}</td><td>{kg(o.kg_reales)}</td><td>{o.preparadas.length}</td>
                  <td className="left"><span className={`pid-badge ${ESTADO_ORDEN[o.estado].tono}`}>{ESTADO_ORDEN[o.estado].label}</span></td>
                  <td>
                    {gestiona && pendientes > 0 && (
                      <div className="prg-actions">
                        <button type="button" className="pid-btn mini blue" aria-label={`Ejecutar ${o.numero}`} onClick={() => onEjecutar(o.id)}>Ejecutar</button>
                        <button type="button" className="pid-btn mini danger" aria-label={`Anular ${o.numero}`} onClick={() => { accion.reset(); setAnular(o); }}>Anular</button>
                      </div>
                    )}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      {orden && <div className="mat-bloque"><TablaReparto filas={orden.materiales} cargas={orden.preparadas.map(p => ({ titulo: p.codigo, kg: num(p.kg_previstos) }))} veCostos={veCostos} /></div>}
      {anular && (
        <PedirMotivo
          titulo={`Anular ${anular.numero}`}
          detalle="Se anulan solo las cargas sin finalizar. Lo ya preparado se conserva en el kardex."
          ocupado={accion.isPending}
          error={accion.error}
          onCerrar={() => setAnular(null)}
          onConfirmar={motivo => accion.mutate(() => materialesApi.anularOrden(anular.id, motivo), { onSuccess: () => setAnular(null) })}
        />
      )}
    </section>
  );
}

export function Ordenes({ onEjecutar }: { onEjecutar: (id: number) => void }) {
  const [fecha, setFecha] = useState("");
  const [carrito, setCarrito] = useState<Array<{ mezcla: number; kg: string }>>([]);
  const necesidades = useNecesidades(fecha);
  const mezclas = useMezclas();
  const ordenes = useOrdenes();
  const materias = useMaterias();
  const accion = useAccion();
  const [guardadas, setGuardadas] = useState("");

  if (necesidades.isLoading || mezclas.isLoading || ordenes.isLoading) return <LoadingState message="Cargando órdenes de preparada…" />;
  const catalogo = mezclas.data?.mezclas ?? [];
  const gestiona = Boolean(ordenes.data?.puede_gestionar);
  const veCostos = Boolean(ordenes.data?.puede_ver_costos);
  const hoy = necesidades.data?.hoy ?? "";
  const faltante = (id: number) => num(necesidades.data?.mezclas.find(m => m.mezcla === id)?.kg_por_preparar);
  const lineas = carrito.map(l => {
    const cantidad = leerNumero(l.kg);
    const error = !cantidad ? "Escribe los kg." : cantidad > faltante(l.mezcla) ? `Supera lo que falta preparar: ${kg(faltante(l.mezcla))} kg.` : "";
    return { ...l, cantidad, error, datos: catalogo.find(m => m.id === l.mezcla) };
  });
  const pedido = new Map<number, number>();
  for (const l of lineas) for (const c of l.datos?.componentes ?? []) {
    pedido.set(c.materia_prima, (pedido.get(c.materia_prima) ?? 0) + ((l.cantidad ?? 0) * num(c.porcentaje)) / 100);
  }
  const falta = faltantes(materias.data?.materias_primas ?? [], pedido);

  const guardar = () =>
    accion.mutate(async () => {
      const r = await materialesApi.crearOrdenes(fecha || hoy, lineas.map(l => ({ mezcla: l.mezcla, kg: String(l.cantidad) })));
      setGuardadas(r.ordenes.map(o => o.numero).join(", "));
      setCarrito([]);
    });

  return (
    <>
      <Aviso error={necesidades.error ?? mezclas.error ?? ordenes.error} />
      <div className="eje-filtros">
        <Campo label="Fecha programada">
          <input className="pid-input" type="date" min={hoy} value={fecha || hoy} onChange={e => setFecha(e.target.value)} />
        </Campo>
      </div>
      {necesidades.data && (
        <TablaNecesidades
          datos={necesidades.data}
          mezclas={catalogo}
          gestiona={gestiona}
          enCarrito={new Set(carrito.map(l => l.mezcla))}
          onAnadir={(mezcla, cantidad) => { setGuardadas(""); setCarrito([...carrito, { mezcla, kg: cantidad }]); }}
        />
      )}
      {guardadas && <div className="pid-banner ok" role="status">Se guardó: {guardadas}. Todavía no se ejecutó ninguna preparada.</div>}
      {gestiona && (carrito.length > 0 || accion.error) && (
        <section className="pid-card prg-card mat-bloque" aria-label="Lo que vamos a preparar">
          <div className="prg-card-head"><h2>Lo que vamos a preparar</h2></div>
          <Aviso error={accion.error} />
          {lineas.map((l, i) => {
            const cargas = l.cantidad ? dividirEnCargas(l.cantidad) : [];
            const nombre = l.datos?.nombre_completo ?? "Mezcla";
            return (
              <article key={l.mezcla} className="mat-linea">
                <header>
                  <div><b>{nombre}</b><small>{describirCargas(cargas, n => fmt(n, n % 1 ? 3 : 0)) || "—"}</small></div>
                  <Campo label="Cantidad kg">
                    <input className="pid-input" inputMode="decimal" aria-label={`Kg de ${nombre}`} value={l.kg} onChange={e => setCarrito(carrito.map((x, j) => (j === i ? { ...x, kg: e.target.value } : x)))} />
                  </Campo>
                  <button type="button" className="pid-btn danger" aria-label={`Quitar ${nombre}`} onClick={() => setCarrito(carrito.filter((_, j) => j !== i))}>Quitar</button>
                </header>
                {l.error && <p className="eje-error">{l.error}</p>}
                {/* Con un dedazo de más, no se dibujan cientos de columnas. */}
                {l.datos && cargas.length > 0 && cargas.length <= 40 && <TablaReparto filas={l.datos.componentes} cargas={cargas.map((c, j) => ({ titulo: `Prep. ${j + 1}`, kg: c }))} veCostos={veCostos} />}
              </article>
            );
          })}
          {falta.length > 0 && <div className="pid-banner" role="note">No alcanza el stock de materia prima. Faltan: {falta.map(f => `${f.materia.nombre}, ${kg(f.kg)} kg`).join("; ")}.</div>}
          <button type="button" className="pid-btn blue" disabled={!lineas.length || lineas.some(l => l.error) || accion.isPending} onClick={guardar}>Guardar órdenes</button>
        </section>
      )}
      <ListaOrdenes ordenes={ordenes.data?.ordenes ?? []} gestiona={gestiona} veCostos={veCostos} onEjecutar={onEjecutar} />
    </>
  );
}
