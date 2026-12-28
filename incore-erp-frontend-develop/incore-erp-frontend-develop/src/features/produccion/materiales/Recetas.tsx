/** Recetas: qué lleva cada mezcla. Se agrupan por material general; cada receta suma 100 %. */
import { useState, type FormEvent } from "react";

import { LoadingState } from "@/components/ui/States";
import { useAbiertoALaVista } from "@/hooks/usePosicion";
import { Ventana } from "../programacion/components/Reportes";
import { fmt, num } from "../programacion/programacion.model";
import { Barra } from "../registro/Barra";
import { alEnviar, useEnvio } from "./envio";
import { materialesApi, useAccion, useMaterias, useMezclas } from "./materiales.api";
import { POLITICAS, coincide, kilos, leerNumero, redondear, sufijo, sumaPorcentajes } from "./materiales.model";
import type { MaterialGeneral, Mezcla, PoliticaCosto } from "./materiales.types";
import { Aviso, Campo } from "./partes";
import { Botones, Buscador, CampoKg, Falla, Hecho, MasOpciones } from "./piezas";

function FormReceta({ receta, copia, generales, onHecho, onCerrar }: {
  /** null: nueva. */
  receta: Mezcla | null;
  copia: boolean;
  generales: MaterialGeneral[];
  onHecho: (mensaje: string, general: string) => void;
  onCerrar: () => void;
}) {
  const [nombre, setNombre] = useState(receta?.nombre ?? "");
  const envio = useEnvio(mensaje => onHecho(mensaje, nombre.trim()));
  const { data } = useMaterias();
  const [enUso, setEnUso] = useState(copia ? true : (receta?.activo ?? true));
  const [filas, setFilas] = useState(() => receta?.componentes.map(c => ({ materia: c.materia_prima, nombre: c.nombre, porcentaje: String(Number(c.porcentaje)).replace(".", ",") })) ?? []);
  const materias = data?.materias_primas ?? [];
  const suma = sumaPorcentajes(filas.map(f => f.porcentaje));
  const editar = receta !== null && !copia;
  const poner = (i: number, porcentaje: string) => { setFilas(filas.map((f, j) => (j === i ? { ...f, porcentaje } : f))); envio.setError(""); };

  const guardar = () => {
    if (!nombre.trim()) return envio.setError("Escribe el material y el color.");
    if (!filas.length) return envio.setError("Añade al menos una materia prima.");
    const mala = filas.find(f => !leerNumero(f.porcentaje));
    if (mala) return envio.setError(`Revisa el porcentaje de ${mala.nombre}.`);
    if (suma !== 100) return envio.setError("Los porcentajes deben sumar 100%.");
    const datos = { nombre: nombre.trim(), activo: enUso, componentes: filas.map(f => ({ materia_prima: f.materia, porcentaje: String(leerNumero(f.porcentaje)) })) };
    envio.enviar(() => (editar ? materialesApi.editarMezcla(receta.id, datos) : materialesApi.crearMezcla(datos)), `Receta guardada: ${datos.nombre}.`);
  };

  return (
    <form className="mat-formulario" aria-label={editar ? "Cambiar la receta" : "Nueva receta"} onSubmit={alEnviar(guardar)}>
      <h3>{editar ? "Cambiar la receta" : copia ? "Crear una parecida" : "Nueva receta"}</h3>
      <datalist id="mat-generales">{generales.map(g => <option key={g.id} value={g.nombre} />)}</datalist>
      <Campo label="Material y color"><input className="pid-input" list="mat-generales" maxLength={150} placeholder="BD NEGRO C/REP" value={nombre} onChange={e => { setNombre(e.target.value); envio.setError(""); }} /></Campo>
      {filas.map((f, i) => (
        <div key={f.materia} className="mat-fila-receta">
          <CampoKg label={f.nombre} unidad="%" valor={f.porcentaje} onChange={v => poner(i, v)} />
          <button type="button" className="reg-enlace" aria-label={`Quitar ${f.nombre}`} onClick={() => setFilas(filas.filter(x => x !== f))}>Quitar</button>
        </div>
      ))}
      {filas.length > 0 && (
        <p className={`mat-suma${suma === 100 ? " bien" : ""}`} role="status">
          {suma === 100 ? "Suma 100%. Está completa." : `Suma ${kilos(suma)}%. ${suma < 100 ? "Falta" : "Sobra"} ${kilos(Math.abs(redondear(100 - suma)))}%.`}
        </p>
      )}
      <details className="reg-mas" open={!filas.length || undefined}>
        <summary>Añadir materia prima</summary>
        <Buscador label="Materia prima" opciones={materias.filter(m => m.activo && !filas.some(f => f.materia === m.id)).map(m => ({ id: m.id, texto: m.nombre, detalle: [m.codigo, m.color].filter(Boolean).join(" · ") }))}
          onElegir={id => {
            const m = materias.find(x => x.id === id);
            if (m) setFilas([...filas, { materia: id, nombre: m.nombre, porcentaje: "" }]);
            envio.setError("");
          }} />
      </details>
      <p className="reg-nota">Se llamará <b>{nombre.trim() || "…"} {sufijo(filas.map(f => ({ materia: materias.find(m => m.id === f.materia), porcentaje: f.porcentaje })))}</b>. Lo que ya se preparó no cambia.</p>
      {editar && <label className="reg-check"><input type="checkbox" checked={enUso} onChange={e => setEnUso(e.target.checked)} /> Se sigue usando</label>}
      <Falla texto={envio.error} />
      <Botones texto="Guardar receta" ocupado={envio.ocupado} onCerrar={onCerrar} />
    </form>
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
    <Ventana abierta onCerrar={onCerrar} titulo={`Cambiar el nombre de ${general.nombre}`} subtitulo="Cambia en todas sus recetas. Lo que ya se preparó conserva el nombre anterior">
      <form className="mat-form" onSubmit={guardar}>
        <Aviso error={accion.error} />
        <Campo label="Material y color"><input className="pid-input" maxLength={150} value={nombre} onChange={e => setNombre(e.target.value)} /></Campo>
        <button type="submit" className="pid-btn blue" disabled={!nombre.trim() || nombre.trim() === general.nombre || accion.isPending}>Guardar nombre</button>
      </form>
    </Ventana>
  );
}

/** Un renglón por material general: su costo oficial y cómo se calcula, y su nombre. */
function TablaMateriales({ generales, mezclas, veCostos, cambiaCostos, gestiona }: {
  generales: MaterialGeneral[];
  mezclas: Mezcla[];
  veCostos: boolean;
  cambiaCostos: boolean;
  gestiona: boolean;
}) {
  const accion = useAccion();
  const [renombrar, setRenombrar] = useState<MaterialGeneral | null>(null);
  return (
    <section className="pid-card prg-card" aria-label="Materiales">
      <Aviso error={accion.error} />
      <div className="pid-scroll">
        <table className="pid-table prg-table">
          <thead><tr><th className="left">Material</th><th>Recetas</th><th>Kg listos</th><th>Kg preparados en total</th>{veCostos && <><th className="left">Costo oficial: qué valor se usa</th><th>Bs/kg</th></>}<th /></tr></thead>
          <tbody>
            {generales.map(g => {
              const propias = mezclas.filter(m => m.general === g.id);
              const total = (campo: "kg_disponibles" | "kg_preparados") => kilos(propias.reduce((s, m) => s + num(m[campo]), 0));
              return (
                <tr key={g.id} className="pid-row">
                  <td className="left"><b>{g.nombre}</b></td>
                  <td>{propias.length}</td><td>{total("kg_disponibles")}</td><td>{total("kg_preparados")}</td>
                  {veCostos && (
                    <>
                      <td className="left">
                        {cambiaCostos ? (
                          <select className="pid-select mat-politica" aria-label={`Costo oficial de ${g.nombre}`} disabled={accion.isPending} value={g.politica_costo} onChange={e => { const politica = e.target.value as PoliticaCosto; accion.mutate(() => materialesApi.cambiarPolitica(g.id, politica)); }}>
                            {POLITICAS.map(p => <option key={p.id} value={p.id}>{p.label}{g.costos[p.id] === null ? "" : ` · ${fmt(g.costos[p.id], 2)}`}</option>)}
                          </select>
                        ) : POLITICAS.find(p => p.id === g.politica_costo)?.label}
                      </td>
                      <td title={g.costo_oficial === null ? "Falta un precio para calcularlo" : undefined}><b>{fmt(g.costo_oficial, 4)}</b></td>
                    </>
                  )}
                  <td>{gestiona && <button type="button" className="pid-btn mini" aria-label={`Cambiar el nombre de ${g.nombre}`} onClick={() => setRenombrar(g)}>Cambiar nombre</button>}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      {renombrar && <FormGeneral general={renombrar} onCerrar={() => setRenombrar(null)} />}
    </section>
  );
}

function Receta({ receta: m, veCostos }: { receta: Mezcla; veCostos: boolean }) {
  return (
    <>
      <div className="dia-fila">
        <div><b className="mat-nombre">{m.nombre_completo}</b></div>
        {!m.activo && <span className="pid-badge neutral">Ya no se usa</span>}
      </div>
      {m.sin_categoria.length > 0 && <p className="mat-corto">El nombre puede cambiar: falta la categoría de {m.sin_categoria.join(", ")}.</p>}
      <ul className="mat-componentes">
        {m.componentes.map(c => (
          <li key={c.materia_prima}>
            <span><span>{c.nombre}{veCostos && <small> · {c.costo_kg === null ? "sin precio" : `Bs ${fmt(c.costo_kg, 2)}`}</small>}</span><b>{kilos(c.porcentaje)}%</b></span>
            <Barra avance={num(c.porcentaje)} />
          </li>
        ))}
      </ul>
      <p className="reg-nota">
        {num(m.kg_disponibles) > 0 ? `Hay ${kilos(m.kg_disponibles)} kg preparados` : "No hay nada preparado"}
        {veCostos && m.costo_kg !== null && ` · Bs ${fmt(m.costo_kg, 2)} por kg`} · {m.codigo}
        {m.usos > 0 && ` · usada en ${m.usos} ${m.usos === 1 ? "preparación" : "preparaciones"}`}
      </p>
    </>
  );
}

export function Recetas() {
  const q = useMezclas();
  const [busqueda, setBusqueda] = useState("");
  const [abiertos, setAbiertos] = useState<Set<string> | null>(null);
  const [formulario, setFormulario] = useState<{ receta: Mezcla | null; copia: boolean } | null>(null);
  const [aviso, setAviso] = useState("");
  const [opcion, setOpcion] = useState<"materiales" | null>(null);
  useAbiertoALaVista(formulario, ".mat-tarjeta.sel, .mat-receta.sel");
  if (q.isLoading) return <LoadingState message="Cargando recetas…" />;
  if (!q.data) return <Aviso error={q.error} />;

  const { mezclas, generales, puede_ver_costos: veCostos, puede_cambiar_costos: cambiaCostos, puede_gestionar: gestiona } = q.data;
  const visibles = mezclas
    .filter(m => coincide(busqueda, m.codigo, m.nombre_completo, ...m.componentes.map(c => c.nombre)))
    .sort((a, b) => Number(b.activo) - Number(a.activo) || b.usos - a.usos || a.codigo.localeCompare(b.codigo));
  const grupos = generales.map(general => ({ general, recetas: visibles.filter(m => m.general === general.id) })).filter(g => g.recetas.length > 0);
  // Mientras no se toque ninguno, se muestra abierto el primero.
  const estaAbierto = (nombre: string, i: number) => busqueda.trim() !== "" || (abiertos ? abiertos.has(nombre) : i === 0);
  const alternar = (nombre: string) => {
    const nuevos = new Set(grupos.filter((g, i) => estaAbierto(g.general.nombre, i)).map(g => g.general.nombre));
    if (!nuevos.delete(nombre)) nuevos.add(nombre);
    setAbiertos(nuevos);
  };
  const abrir = (receta: Mezcla | null, copia = false) => { setAviso(""); setFormulario({ receta, copia }); };
  const cerrar = () => setFormulario(null);
  const hecho = (mensaje: string, general: string) => {
    setAbiertos(new Set([...grupos.filter((g, i) => estaAbierto(g.general.nombre, i)).map(g => g.general.nombre), general]));
    setFormulario(null);
    setAviso(mensaje);
  };

  return (
    <>
      <Aviso error={q.error} />
      <Hecho mensaje={aviso} />
      {formulario?.receta === null ? (
        <section className="pid-card reg-tarjeta mat-tarjeta sel" aria-label="Nueva receta"><FormReceta {...formulario} generales={generales} onHecho={hecho} onCerrar={cerrar} /></section>
      ) : !formulario && (
        <section className="pid-card dia-sigue" aria-label="Recetas guardadas">
          <span className="reg-nota">Una receta dice qué lleva cada mezcla</span>
          <div className="dia-principal">
            <div>
              <h2>{mezclas.length === 1 ? "1 receta guardada" : `${mezclas.length} recetas guardadas`}</h2>
              <p className="reg-nota">Lo ya preparado no cambia si cambias una receta.</p>
            </div>
            {gestiona && <button type="button" className="reg-boton verde" onClick={() => abrir(null)}>Nueva receta</button>}
          </div>
        </section>
      )}
      {mezclas.length > 0 && <input className="pid-input mat-buscar" type="search" placeholder="Buscar receta o materia prima" aria-label="Buscar receta" value={busqueda} onChange={e => setBusqueda(e.target.value)} />}
      {grupos.length === 0 && <p className="pid-empty">{mezclas.length ? "Ninguna receta coincide." : "Todavía no hay recetas. Anota primero las materias primas."}</p>}
      {grupos.map(({ general: g, recetas }, i) => {
        const abierto = estaAbierto(g.nombre, i);
        return (
          <section key={g.id} className="pid-card reg-tarjeta mat-general" aria-label={g.nombre}>
            <button type="button" className="mat-abrir" aria-expanded={abierto} aria-label={g.nombre} onClick={() => alternar(g.nombre)}>
              <span><b>{g.nombre}</b><small>{recetas.length === 1 ? "1 receta" : `${recetas.length} recetas`}</small></span>
              <span className="mat-ver">{abierto ? "Cerrar" : "Ver"}</span>
            </button>
            {abierto && (
              <div className="mat-rejilla">
                {recetas.map(m => {
                  const editando = formulario?.receta?.id === m.id;
                  return (
                    <article key={m.id} className={`mat-receta${editando ? " sel" : ""}`} aria-label={m.nombre_completo}>
                      {editando ? <FormReceta key={String(formulario.copia)} {...formulario} generales={generales} onHecho={hecho} onCerrar={cerrar} /> : (
                        <>
                          <Receta receta={m} veCostos={veCostos} />
                          {gestiona && (
                            <div className="mat-enlaces">
                              <button type="button" className="reg-enlace" aria-label={`Cambiar ${m.nombre_completo}`} onClick={() => abrir(m)}>Cambiar</button>
                              <button type="button" className="reg-enlace" aria-label={`Crear una parecida a ${m.nombre_completo}`} onClick={() => abrir(m, true)}>Crear una parecida</button>
                            </div>
                          )}
                        </>
                      )}
                    </article>
                  );
                })}
              </div>
            )}
          </section>
        );
      })}
      <MasOpciones abierta={opcion} onAbrir={setOpcion} opciones={[{ id: "materiales", label: veCostos ? "Costo oficial y nombre de cada material" : "Kg y nombre de cada material" }]}>
        {opcion === "materiales" && <TablaMateriales generales={generales} mezclas={mezclas} veCostos={veCostos} cambiaCostos={cambiaCostos} gestiona={gestiona} />}
      </MasOpciones>
    </>
  );
}
