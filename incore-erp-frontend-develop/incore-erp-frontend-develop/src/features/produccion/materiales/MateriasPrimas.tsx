/** Materias primas: cuánto hay de cada una, qué reponer y anotar lo que entra. */
import { useMemo, useState } from "react";

import { LoadingState } from "@/components/ui/States";
import { useAbiertoALaVista } from "@/hooks/usePosicion";
import { fmt, num } from "../programacion/programacion.model";
import { kgTexto, lista } from "../programacion/trabajos-dia.model";
import { useMaterias } from "./materiales.api";
import { coincide, disponible, estadoStock, kilos } from "./materiales.model";
import type { MateriaPrima } from "./materiales.types";
import { Contar, Entro, FormCosto, FormMateria, Importar, Movimientos } from "./MateriaForms";
import { Aviso } from "./partes";
import { Hecho, MasOpciones } from "./piezas";

const TODAS = "Todas";
const REPONER = "Por reponer";
const POR_PAGINA = 30;
/** Hasta estos tipos se eligen con botones; con más, de una lista. */
const TIPOS_A_LA_VISTA = 4;

type Ventana = { tipo: "ficha" | "precio" | "movimientos"; materia: MateriaPrima | null } | { tipo: "importar" };
type OpcionMateria = "nueva" | "importar" | "tabla";

/** «MATERIA PRIMA» → «Materia prima» */
const legible = (texto: string) => texto.charAt(0).toUpperCase() + texto.slice(1).toLowerCase();

function Tabla({ materias, veCostos, cambiaCostos, gestiona, onVentana }: {
  materias: MateriaPrima[];
  veCostos: boolean;
  cambiaCostos: boolean;
  gestiona: boolean;
  onVentana: (ventana: Ventana) => void;
}) {
  const sinPrecio = materias.filter(m => m.activo && m.costo_kg === null).length;
  return (
    <section className="pid-card prg-card" aria-label="Todas en una tabla">
      {veCostos && sinPrecio > 0 && <div className="pid-banner">{sinPrecio} materias primas en uso no tienen precio. El costo de sus recetas se muestra con «—» hasta anotarlo.</div>}
      <div className="pid-scroll">
        <table className="pid-table prg-table">
          <thead>
            <tr>
              <th className="left">Código</th><th className="left">Materia prima</th><th className="left">Categoría</th><th className="left">Color</th><th className="left">Marca / proveedor</th>
              <th>Hay kg</th><th title="Lo que se llevarán las cargas que faltan preparar">Para las cargas kg</th><th>Queda kg</th>{veCostos && <><th>Bs/kg</th><th>Valor Bs</th></>}<th />
            </tr>
          </thead>
          <tbody>
            {materias.map(m => {
              const libre = disponible(m);
              return (
                <tr key={m.id} className="pid-row">
                  <td className="left">{m.codigo}</td>
                  <td className="prg-prod"><b>{m.nombre}</b>{!m.activo && "Ya no se usa"}</td>
                  <td className="left">{m.categoria || <span className="mat-falta">Sin definir</span>}</td>
                  <td className="left">{m.color || "—"}</td>
                  <td className="left">{[m.marca, m.proveedor].filter(Boolean).join(" / ") || "—"}</td>
                  <td><b className={num(m.saldo_kg) < 0 ? "mat-falta" : undefined}>{m.saldo_kg === null ? "—" : kilos(m.saldo_kg)}</b></td>
                  <td>{num(m.comprometido_kg) ? kilos(m.comprometido_kg) : "—"}</td>
                  <td className={libre !== null && libre < 0 ? "mat-falta" : undefined}>{libre === null ? "—" : kilos(libre)}</td>
                  {veCostos && <><td>{fmt(m.costo_kg, 4)}</td><td>{m.costo_kg === null || m.saldo_kg === null ? "—" : fmt(num(m.saldo_kg) * num(m.costo_kg), 2)}</td></>}
                  <td>
                    <div className="prg-actions">
                      {gestiona && <button type="button" className="pid-btn mini" aria-label={`Ficha de ${m.codigo}`} onClick={() => onVentana({ tipo: "ficha", materia: m })}>Ficha</button>}
                      {cambiaCostos && <button type="button" className="pid-btn mini" aria-label={`Precio de ${m.codigo}`} onClick={() => onVentana({ tipo: "precio", materia: m })}>Precio</button>}
                    </div>
                  </td>
                </tr>
              );
            })}
          </tbody>
          <tfoot>
            <tr className="prg-total">
              <td className="left" colSpan={5}>TOTAL</td><td>{kilos(materias.reduce((s, m) => s + num(m.saldo_kg), 0))}</td><td /><td />
              {veCostos && <><td /><td>{fmt(materias.reduce((s, m) => s + num(m.saldo_kg) * num(m.costo_kg), 0), 2)}</td></>}<td />
            </tr>
          </tfoot>
        </table>
      </div>
    </section>
  );
}

export function MateriasPrimas() {
  const q = useMaterias();
  const [busqueda, setBusqueda] = useState("");
  const [filtro, setFiltro] = useState(TODAS);
  const [visibles, setVisibles] = useState(POR_PAGINA);
  const [abierta, setAbierta] = useState<{ tipo: "entro" | "contar"; id: number } | null>(null);
  const [ventana, setVentana] = useState<Ventana | null>(null);
  const [aviso, setAviso] = useState("");
  const [opcion, setOpcion] = useState<OpcionMateria | null>(null);
  useAbiertoALaVista(abierta, ".mat-tarjeta.sel");
  const materias = useMemo(() => q.data?.materias_primas ?? [], [q.data]);
  const tipos = useMemo(() => [...new Set(materias.map(m => m.categoria).filter(Boolean))].sort(), [materias]);

  if (q.isLoading) return <LoadingState message="Cargando materias primas…" />;
  if (!q.data) return <Aviso error={q.error} />;
  const { puede_gestionar: gestiona, puede_ver_costos: veCostos, puede_cambiar_costos: cambiaCostos } = q.data;
  const porReponer = materias.filter(m => estadoStock(m).reponer);
  const halladas = materias
    .filter(m => (filtro === TODAS || (filtro === REPONER ? estadoStock(m).reponer : m.categoria === filtro)) && coincide(busqueda, m.codigo, m.nombre, m.color, m.marca, m.proveedor, m.categoria))
    .sort((a, b) => Number(b.activo) - Number(a.activo) || Number(estadoStock(b).reponer) - Number(estadoStock(a).reponer) || a.nombre.localeCompare(b.nombre));
  const filtrar = (nuevo: string) => { setFiltro(nuevo); setVisibles(POR_PAGINA); setAbierta(null); };
  const abrir = (tipo: "entro" | "contar", id: number) => { setAviso(""); setAbierta({ tipo, id }); };
  const hecho = (mensaje: string) => { setAbierta(null); setAviso(mensaje); };
  const cerrar = () => setVentana(null);
  const boton = (texto: string, label = texto) => (
    <button key={texto} type="button" className={`reg-chip${filtro === texto ? " sel" : ""}`} aria-pressed={filtro === texto} onClick={() => filtrar(texto)}>{label}</button>
  );
  const elegir = (id: OpcionMateria | null) => {
    if (id === "nueva") return setVentana({ tipo: "ficha", materia: null });
    if (id === "importar") return setVentana({ tipo: "importar" });
    setOpcion(id);
  };

  return (
    <>
      <Aviso error={q.error} />
      <Hecho mensaje={aviso} />
      {porReponer.length > 0 && !abierta && (
        <section className="pid-card dia-sigue" aria-label="Qué sigue">
          <div className="dia-principal">
            <div>
              <h2>Hay que reponer {porReponer.length === 1 ? "1 materia prima" : `${porReponer.length} materias primas`}</h2>
              <p className="reg-nota">{porReponer.length > 6 ? `${porReponer.slice(0, 6).map(m => m.nombre).join(", ")} y ${porReponer.length - 6} más.` : `${lista(porReponer.map(m => m.nombre))}.`}</p>
            </div>
            <button type="button" className="reg-boton verde" onClick={() => filtrar(filtro === REPONER ? TODAS : REPONER)}>{filtro === REPONER ? "Ver todas" : "Ver cuáles"}</button>
          </div>
        </section>
      )}
      <div className="reg-chips mat-filtros">
        <input className="pid-input" type="search" placeholder="Buscar materia prima" aria-label="Buscar materia prima" value={busqueda} onChange={e => { setBusqueda(e.target.value); setVisibles(POR_PAGINA); }} />
        {boton(TODAS)}
        {boton(REPONER, `${REPONER} (${porReponer.length})`)}
        {tipos.length <= TIPOS_A_LA_VISTA ? tipos.map(t => boton(t, legible(t))) : (
          <select className="pid-select" aria-label="Categoría" value={tipos.includes(filtro) ? filtro : ""} onChange={e => filtrar(e.target.value || TODAS)}>
            <option value="">Categoría…</option>
            {tipos.map(t => <option key={t} value={t}>{legible(t)}</option>)}
          </select>
        )}
      </div>
      {halladas.length === 0 && <p className="pid-empty">{materias.length ? "Ninguna materia prima coincide." : "Todavía no hay materias primas. En «Más opciones» puedes importarlas de Excel o añadirlas."}</p>}
      <section className="mat-rejilla" aria-label="Materias primas">
        {halladas.slice(0, visibles).map(m => {
          const estado = estadoStock(m);
          const formulario = abierta?.id === m.id ? abierta.tipo : null;
          const para = num(m.comprometido_kg);
          return (
            <article key={m.id} className={`pid-card reg-tarjeta mat-tarjeta${formulario ? " sel" : ""}`} aria-label={m.nombre}>
              <div className="dia-fila">
                <div><b className="mat-nombre">{m.nombre}</b></div>
                <span className={`pid-badge ${estado.tono}`}>{estado.label}</span>
              </div>
              <div className="dia-fila">
                <div>
                  <b className={`mat-hay${num(m.saldo_kg) < 0 ? " mal" : ""}`}>{m.saldo_kg === null ? "Sin contar" : `${kgTexto(m.saldo_kg)} kg`}</b>
                  <small>
                    {[m.codigo, legible(m.categoria), m.color && legible(m.color), para > 0 && `${kgTexto(para)} kg son para las cargas que faltan`, estado.reponer && num(m.inventario_minimo) > 0 && `mínimo ${kilos(m.inventario_minimo ?? 0)} kg`].filter(Boolean).join(" · ")}
                  </small>
                </div>
                {gestiona && !formulario && m.activo && <button type="button" className="reg-boton mat-boton" aria-label={`Entró más ${m.nombre}`} onClick={() => abrir("entro", m.id)}>Entró más</button>}
              </div>
              {!formulario && (
                <div className="mat-enlaces">
                  {gestiona && <button type="button" className="reg-enlace" aria-label={`Corregir cantidad de ${m.nombre}`} onClick={() => abrir("contar", m.id)}>{m.saldo_kg === null ? "Anotar cuánto hay" : "Corregir cantidad"}</button>}
                  <button type="button" className="reg-enlace" aria-label={`Entradas y salidas de ${m.nombre}`} onClick={() => setVentana({ tipo: "movimientos", materia: m })}>Entradas y salidas</button>
                  {gestiona && <button type="button" className="reg-enlace" aria-label={`Ficha de ${m.nombre}`} onClick={() => setVentana({ tipo: "ficha", materia: m })}>Ficha</button>}
                </div>
              )}
              {formulario === "entro" && <Entro materia={m} cambiaCostos={cambiaCostos} onHecho={hecho} onCerrar={() => setAbierta(null)} />}
              {formulario === "contar" && <Contar materia={m} onHecho={hecho} onCerrar={() => setAbierta(null)} />}
            </article>
          );
        })}
      </section>
      {halladas.length > visibles && <button type="button" className="reg-boton" onClick={() => setVisibles(visibles + POR_PAGINA)}>Ver más ({halladas.length - visibles})</button>}

      <MasOpciones abierta={opcion} onAbrir={elegir} opciones={[
        ...(gestiona ? [{ id: "nueva" as const, label: "Añadir materia prima" }, { id: "importar" as const, label: "Importar Excel" }] : []),
        { id: "tabla", label: veCostos ? "Precios por kg y tabla completa" : "Ver todas en una tabla" },
      ]}>
        {opcion === "tabla" && <Tabla materias={halladas} veCostos={veCostos} cambiaCostos={cambiaCostos} gestiona={gestiona} onVentana={setVentana} />}
      </MasOpciones>

      {ventana?.tipo === "movimientos" && ventana.materia && <Movimientos materia={ventana.materia} veCostos={veCostos} onCerrar={cerrar} />}
      {ventana?.tipo === "ficha" && <FormMateria materia={ventana.materia} onCerrar={cerrar} />}
      {ventana?.tipo === "precio" && ventana.materia && <FormCosto materia={ventana.materia} onCerrar={cerrar} />}
      {ventana?.tipo === "importar" && <Importar onCerrar={cerrar} />}
    </>
  );
}
