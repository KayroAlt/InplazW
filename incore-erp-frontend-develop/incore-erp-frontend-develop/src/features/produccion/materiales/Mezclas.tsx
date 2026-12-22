/** Fórmulas reutilizables: materias primas en porcentajes que suman 100. */
import { useState, type FormEvent } from "react";
import { Plus, X } from "lucide-react";

import { LoadingState } from "@/components/ui/States";
import { Ventana } from "../programacion/components/Reportes";
import { fmt } from "../programacion/programacion.model";
import { materialesApi, useAccion, useMaterias, useMezclas } from "./materiales.api";
import { coincide, leerNumero, sufijo, sumaPorcentajes } from "./materiales.model";
import type { Mezcla } from "./materiales.types";
import { Aviso, Campo } from "./partes";

function FormMezcla({ mezcla, copia, onCerrar }: { mezcla: Mezcla | null; copia: boolean; onCerrar: () => void }) {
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
        <Campo label="Nombre">
          <input className="pid-input" maxLength={150} placeholder="BD NEGRO C/REP" value={nombre} onChange={e => setNombre(e.target.value)} />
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

export function Mezclas() {
  const q = useMezclas();
  const [busqueda, setBusqueda] = useState("");
  const [abierta, setAbierta] = useState<{ mezcla: Mezcla | null; copia: boolean } | null>(null);
  if (q.isLoading) return <LoadingState message="Cargando mezclas…" />;
  const mezclas = q.data?.mezclas ?? [];
  const veCostos = q.data?.puede_ver_costos;
  const visibles = mezclas
    .filter(m => coincide(busqueda, m.codigo, m.nombre_completo, ...m.componentes.map(c => c.nombre)))
    .sort((a, b) => b.usos - a.usos || a.codigo.localeCompare(b.codigo));

  return (
    <section aria-label="Mezclas">
      <Aviso error={q.error} />
      <div className="eje-filtros">
        <input className="pid-input" type="search" placeholder="Buscar mezcla, código o componente" aria-label="Buscar mezcla" value={busqueda} onChange={e => setBusqueda(e.target.value)} />
        {q.data?.puede_gestionar && <button type="button" className="pid-btn blue" onClick={() => setAbierta({ mezcla: null, copia: false })}><Plus /> Nueva mezcla</button>}
      </div>
      <div className="pid-card prg-card pid-scroll">
        <table className="pid-table prg-table">
          <thead>
            <tr><th className="left">Código</th><th className="left">Mezcla</th><th className="left">Fórmula</th>{veCostos && <th>Bs/kg</th>}<th>Saldo kg</th><th>Preparadas</th><th>Kg preparados</th><th /></tr>
          </thead>
          <tbody>
            {visibles.length === 0 && <tr><td colSpan={8} className="pid-empty">{mezclas.length ? "Ninguna coincide con la búsqueda." : "Todavía no hay mezclas. Registra primero las materias primas."}</td></tr>}
            {visibles.map(m => (
              <tr key={m.id} className="pid-row">
                <td className="left"><b>{m.codigo}</b></td>
                <td className="prg-prod">
                  <b>{m.nombre_completo}</b>
                  {!m.activo && <span className="pid-badge neutral">Inactiva</span>}
                  {m.sin_categoria.length > 0 && <span className="mat-falta">R/MB provisional: falta la categoría de {m.sin_categoria.join(", ")}</span>}
                </td>
                <td className="left mat-componentes">{m.componentes.map(c => <span key={c.materia_prima}><b>{fmt(c.porcentaje, Number(c.porcentaje) % 1 ? 3 : 0)} %</b> {c.nombre}</span>)}</td>
                {veCostos && <td>{fmt(m.costo_kg, 4)}</td>}
                <td>{fmt(m.kg_disponibles, 3)}</td>
                <td>{m.usos}</td>
                <td>{fmt(m.kg_preparados, 3)}</td>
                <td>
                  {q.data?.puede_gestionar && (
                    <div className="prg-actions">
                      <button type="button" className="pid-btn mini" aria-label={`Editar ${m.codigo}`} onClick={() => setAbierta({ mezcla: m, copia: false })}>Editar</button>
                      <button type="button" className="pid-btn mini" aria-label={`Variante de ${m.codigo}`} onClick={() => setAbierta({ mezcla: m, copia: true })}>Variante</button>
                    </div>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {abierta && <FormMezcla {...abierta} onCerrar={() => setAbierta(null)} />}
    </section>
  );
}
