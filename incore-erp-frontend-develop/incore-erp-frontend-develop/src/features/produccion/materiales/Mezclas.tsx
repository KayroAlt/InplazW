/** Tres niveles: material general, composiciones (porcentajes que suman 100) y componentes. */
import { useState, type FormEvent } from "react";
import { ChevronDown, ChevronRight, Plus, X } from "lucide-react";

import { LoadingState } from "@/components/ui/States";
import { Ventana } from "../programacion/components/Reportes";
import { fmt, num } from "../programacion/programacion.model";
import { materialesApi, useAccion, useMaterias, useMezclas } from "./materiales.api";
import { POLITICAS, coincide, leerNumero, sufijo, sumaPorcentajes } from "./materiales.model";
import type { MaterialGeneral, Mezcla, PoliticaCosto } from "./materiales.types";
import { Aviso, Campo } from "./partes";

function FormMezcla({ mezcla, copia, generales, onCerrar }: { mezcla: Mezcla | null; copia: boolean; generales: MaterialGeneral[]; onCerrar: () => void }) {
  const accion = useAccion();
  const { data, isLoading } = useMaterias();
  const [nombre, setNombre] = useState(mezcla?.nombre ?? "");
  const [activo, setActivo] = useState(copia ? true : (mezcla?.activo ?? true));
  const [filas, setFilas] = useState(() =>
    mezcla?.componentes.map(c => ({ materia: String(c.materia_prima), porcentaje: String(Number(c.porcentaje)) })) ?? [{ materia: "", porcentaje: "" }]);
  const materias = data?.materias_primas ?? [];
  const usadas = new Set(filas.map(f => f.materia));
  const suma = sumaPorcentajes(filas.map(f => f.porcentaje));
  const completa = filas.length > 0 && filas.every(f => f.materia && (leerNumero(f.porcentaje) ?? 0) > 0) && suma === 100;
  const editar = (i: number, cambio: Partial<(typeof filas)[number]>) => setFilas(filas.map((f, j) => (j === i ? { ...f, ...cambio } : f)));

  const guardar = (e: FormEvent) => {
    e.preventDefault();
    const datos = {
      nombre: nombre.trim(),
      activo,
      componentes: filas.map(f => ({ materia_prima: Number(f.materia), porcentaje: String(leerNumero(f.porcentaje)) })),
    };
    accion.mutate(() => (mezcla && !copia ? materialesApi.editarMezcla(mezcla.id, datos) : materialesApi.crearMezcla(datos)), { onSuccess: onCerrar });
  };

  return (
    <Ventana abierta onCerrar={onCerrar} titulo={mezcla && !copia ? `Editar ${mezcla.codigo}` : copia ? "Nueva variante" : "Nueva mezcla"} subtitulo="Las órdenes ya creadas conservan la fórmula con la que se crearon">
      <form className="mat-form" onSubmit={guardar}>
        <Aviso error={accion.error} />
        <datalist id="mat-generales">{generales.map(g => <option key={g.id} value={g.nombre} />)}</datalist>
        <Campo label="Material general (material, color y si lleva reprocesado)">
          <input className="pid-input" list="mat-generales" maxLength={150} placeholder="BD NEGRO C/REP" value={nombre} onChange={e => setNombre(e.target.value)} />
        </Campo>
        <p className="mat-nombre">Se mostrará como <b>{nombre.trim() || "…"} {sufijo(filas.map(f => ({ materia: materias.find(m => String(m.id) === f.materia), porcentaje: f.porcentaje })))}</b></p>
        <table className="pid-table mat-formula">
          <thead><tr><th className="left">Materia prima</th><th className="num">%</th><th /></tr></thead>
          <tbody>
            {filas.map((f, i) => (
              <tr key={i}>
                <td className="left">
                  <select className="pid-select" aria-label={`Materia prima ${i + 1}`} disabled={isLoading} value={f.materia} onChange={e => editar(i, { materia: e.target.value })}>
                    <option value="">Elegir…</option>
                    {materias.filter(m => String(m.id) === f.materia || (m.activo && !usadas.has(String(m.id)))).map(m => (
                      <option key={m.id} value={m.id}>{m.codigo} · {m.nombre}</option>
                    ))}
                  </select>
                </td>
                <td className="num"><input className="pid-input" inputMode="decimal" aria-label={`Porcentaje ${i + 1}`} value={f.porcentaje} onChange={e => editar(i, { porcentaje: e.target.value })} /></td>
                <td><button type="button" className="prg-icon-btn" aria-label={`Quitar materia prima ${i + 1}`} disabled={filas.length === 1} onClick={() => setFilas(filas.filter((_, j) => j !== i))}><X /></button></td>
              </tr>
            ))}
          </tbody>
          <tfoot><tr className="prg-total"><td className="left">Total</td><td className={`num ${suma === 100 ? "prg-good" : "mat-falta"}`}>{fmt(suma, 3)} %</td><td /></tr></tfoot>
        </table>
        <button type="button" className="pid-btn mini" onClick={() => setFilas([...filas, { materia: "", porcentaje: "" }])}><Plus /> Añadir materia prima</button>
        {mezcla && !copia && <label className="pid-check"><input type="checkbox" checked={activo} onChange={e => setActivo(e.target.checked)} /> Activa</label>}
        <button type="submit" className="pid-btn blue" disabled={!nombre.trim() || !completa || accion.isPending}>Guardar mezcla</button>
      </form>
    </Ventana>
  );
}

function FormGeneral({ general, onCerrar }: { general: MaterialGeneral; onCerrar: () => void }) {
  const accion = useAccion();
  const [nombre, setNombre] = useState(general.nombre);
  const guardar = (e: FormEvent) => {
    e.preventDefault();
    accion.mutate(() => materialesApi.renombrarGeneral(general.id, nombre.trim()), { onSuccess: onCerrar });
  };
  return (
    <Ventana abierta onCerrar={onCerrar} titulo={`Renombrar ${general.nombre}`} subtitulo="Cambia el nombre en todas sus composiciones; las órdenes ya creadas conservan el suyo">
      <form className="mat-form" onSubmit={guardar}>
        <Aviso error={accion.error} />
        <Campo label="Material general"><input className="pid-input" maxLength={150} value={nombre} onChange={e => setNombre(e.target.value)} /></Campo>
        <button type="submit" className="pid-btn blue" disabled={!nombre.trim() || nombre.trim() === general.nombre || accion.isPending}>Guardar nombre</button>
      </form>
    </Ventana>
  );
}

export function Mezclas() {
  const q = useMezclas();
  const accion = useAccion();
  const [busqueda, setBusqueda] = useState("");
  const [cerrados, setCerrados] = useState<Set<number>>(new Set());
  const [abierta, setAbierta] = useState<{ mezcla: Mezcla | null; copia: boolean } | null>(null);
  const [renombrar, setRenombrar] = useState<MaterialGeneral | null>(null);
  if (q.isLoading) return <LoadingState message="Cargando mezclas…" />;
  const mezclas = q.data?.mezclas ?? [];
  const { puede_ver_costos: veCostos, puede_cambiar_costos: cambiaCostos, puede_gestionar: gestiona } = q.data ?? {};
  const visibles = mezclas
    .filter(m => coincide(busqueda, m.codigo, m.nombre_completo, ...m.componentes.map(c => c.nombre)))
    .sort((a, b) => b.usos - a.usos || a.codigo.localeCompare(b.codigo));
  const grupos = (q.data?.generales ?? [])
    .map(general => ({ general, composiciones: visibles.filter(m => m.general === general.id) }))
    .filter(g => g.composiciones.length > 0);
  const alternar = (id: number) => setCerrados(previos => {
    const nuevos = new Set(previos);
    if (!nuevos.delete(id)) nuevos.add(id);
    return nuevos;
  });

  return (
    <section aria-label="Mezclas">
      <Aviso error={q.error ?? accion.error} />
      <div className="eje-filtros">
        <input className="pid-input" type="search" placeholder="Buscar material, código o componente" aria-label="Buscar mezcla" value={busqueda} onChange={e => setBusqueda(e.target.value)} />
        {gestiona && <button type="button" className="pid-btn blue" onClick={() => setAbierta({ mezcla: null, copia: false })}><Plus /> Nueva mezcla</button>}
      </div>
      <div className="pid-card prg-card pid-scroll">
        <table className="pid-table prg-table">
          <thead>
            <tr><th className="left">General / composición</th><th className="left">Componentes</th>{veCostos && <th>Bs/kg</th>}<th>Saldo kg</th><th>Preparadas</th><th>Kg preparados</th><th /></tr>
          </thead>
          {grupos.length === 0 && <tbody><tr><td colSpan={7} className="pid-empty">{mezclas.length ? "Ninguna coincide con la búsqueda." : "Todavía no hay mezclas. Registra primero las materias primas."}</td></tr></tbody>}
          {grupos.map(({ general: g, composiciones }) => {
            const abierto = !cerrados.has(g.id);
            const total = (campo: "kg_disponibles" | "usos" | "kg_preparados") => composiciones.reduce((s, m) => s + num(m[campo]), 0);
            return (
              <tbody key={g.id} aria-label={g.nombre}>
                <tr className="mat-general">
                  <td className="left">
                    <button type="button" className="pid-link" aria-expanded={abierto} onClick={() => alternar(g.id)}>{abierto ? <ChevronDown /> : <ChevronRight />} {g.nombre}</button>
                  </td>
                  <td className="left">
                    {composiciones.length} {composiciones.length === 1 ? "composición" : "composiciones"}
                    {veCostos && (
                      <label className="mat-politica">Costo oficial:{" "}
                        {cambiaCostos ? (
                          <select className="pid-select" aria-label={`Costo oficial de ${g.nombre}`} disabled={accion.isPending} value={g.politica_costo} onChange={e => { const politica = e.target.value as PoliticaCosto; accion.mutate(() => materialesApi.cambiarPolitica(g.id, politica)); }}>
                            {POLITICAS.map(p => <option key={p.id} value={p.id}>{p.label}{g.costos[p.id] === null ? "" : ` · ${fmt(g.costos[p.id], 2)}`}</option>)}
                          </select>
                        ) : POLITICAS.find(p => p.id === g.politica_costo)?.label}
                      </label>
                    )}
                  </td>
                  {veCostos && <td title={g.costo_oficial === null ? "Falta un costo para calcularlo" : undefined}>{fmt(g.costo_oficial, 4)}</td>}
                  <td>{fmt(total("kg_disponibles"), 3)}</td>
                  <td>{total("usos")}</td>
                  <td>{fmt(total("kg_preparados"), 3)}</td>
                  <td>{gestiona && <div className="prg-actions"><button type="button" className="pid-btn mini" aria-label={`Renombrar ${g.nombre}`} onClick={() => setRenombrar(g)}>Renombrar</button></div>}</td>
                </tr>
                {abierto && composiciones.map(m => (
                  <tr key={m.id} className="pid-row">
                    <td className="prg-prod mat-composicion">
                      <b>{m.nombre_completo}</b>{m.codigo}
                      {!m.activo && <> <span className="pid-badge neutral">Inactiva</span></>}
                      {m.sin_categoria.length > 0 && <span className="mat-falta"> R/MB provisional: falta la categoría de {m.sin_categoria.join(", ")}</span>}
                    </td>
                    <td className="left mat-componentes">
                      {m.componentes.map(c => (
                        <span key={c.materia_prima}><b>{fmt(c.porcentaje, Number(c.porcentaje) % 1 ? 3 : 0)} %</b> {c.nombre}{veCostos && <small> · {c.costo_kg === null ? "sin costo" : `${fmt(c.costo_kg, 2)} Bs/kg`}</small>}</span>
                      ))}
                    </td>
                    {veCostos && <td>{fmt(m.costo_kg, 4)}</td>}
                    <td>{fmt(m.kg_disponibles, 3)}</td>
                    <td>{m.usos}</td>
                    <td>{fmt(m.kg_preparados, 3)}</td>
                    <td>
                      {gestiona && (
                        <div className="prg-actions">
                          <button type="button" className="pid-btn mini" aria-label={`Editar ${m.codigo}`} onClick={() => setAbierta({ mezcla: m, copia: false })}>Editar</button>
                          <button type="button" className="pid-btn mini" aria-label={`Variante de ${m.codigo}`} onClick={() => setAbierta({ mezcla: m, copia: true })}>Variante</button>
                        </div>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            );
          })}
        </table>
      </div>
      {abierta && <FormMezcla {...abierta} generales={q.data?.generales ?? []} onCerrar={() => setAbierta(null)} />}
      {renombrar && <FormGeneral general={renombrar} onCerrar={() => setRenombrar(null)} />}
    </section>
  );
}
