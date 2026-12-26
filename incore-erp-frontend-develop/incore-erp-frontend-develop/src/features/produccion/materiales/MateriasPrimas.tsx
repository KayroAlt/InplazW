/** Materias primas: stock en kg, ingresos, conteos, ficha, costo por kg e importación desde Excel. */
import { useMemo, useState, type FormEvent } from "react";
import { Plus, Upload } from "lucide-react";

import { LoadingState } from "@/components/ui/States";
import { Ventana } from "../programacion/components/Reportes";
import { fmt, num } from "../programacion/programacion.model";
import { materialesApi, useAccion, useMaterias, useMovimientosMateria } from "./materiales.api";
import { coincide, disponible, estadoStock, fechaHora, leerNumero } from "./materiales.model";
import type { FichaMateria, MateriaPrima, ResultadoImportacion } from "./materiales.types";
import { Aviso, Campo } from "./partes";

type CampoTexto = Exclude<keyof FichaMateria, "activo">;
const CAMPOS: Array<{ campo: CampoTexto; label: string; numero?: boolean; lista?: string }> = [
  { campo: "codigo", label: "Código" },
  { campo: "nombre", label: "Descripción" },
  { campo: "categoria", label: "Categoría", lista: "mat-categorias" },
  { campo: "subcategoria", label: "Subcategoría" },
  { campo: "color", label: "Color" },
  { campo: "marca", label: "Marca" },
  { campo: "proveedor", label: "Proveedor" },
  { campo: "unidad_medida", label: "Unidad de medida" },
  { campo: "unidad_compra", label: "Unidad de compra" },
  { campo: "unidad_venta", label: "Unidad de venta" },
  { campo: "granel", label: "Granel" },
  { campo: "cantidad_referencia", label: "Cantidad del Excel", numero: true },
  { campo: "inventario_minimo", label: "Stock mínimo (kg)", numero: true },
  { campo: "inventario_maximo", label: "Stock máximo (kg)", numero: true },
];
const CATEGORIAS = ["VIRGEN", "RECICLADO", "MASTERBATCH"];
const kg = (n: number | string | null) => fmt(n, 3);

function FormMateria({ materia, onCerrar }: { materia: MateriaPrima | null; onCerrar: () => void }) {
  const accion = useAccion();
  const [valores, setValores] = useState<Record<CampoTexto, string>>(() =>
    Object.fromEntries(CAMPOS.map(c => {
      const valor = materia?.[c.campo] ?? (c.campo === "unidad_medida" && !materia ? "kg" : "");
      return [c.campo, c.numero && valor ? String(Number(valor)) : valor];
    })) as Record<CampoTexto, string>);
  const [activo, setActivo] = useState(materia?.activo ?? true);
  const invalidos = CAMPOS.filter(c => c.numero && valores[c.campo].trim() && leerNumero(valores[c.campo]) === null);

  const guardar = (e: FormEvent) => {
    e.preventDefault();
    const ficha = Object.fromEntries(CAMPOS.map(({ campo, numero }) => {
      const texto = valores[campo].trim();
      return [campo, numero ? (texto ? String(leerNumero(texto)) : null) : texto];
    })) as unknown as FichaMateria;
    ficha.activo = activo;
    accion.mutate(() => (materia ? materialesApi.editarMateria(materia.id, ficha) : materialesApi.crearMateria(ficha)), { onSuccess: onCerrar });
  };

  return (
    <Ventana abierta onCerrar={onCerrar} titulo={materia ? `Editar ${materia.codigo}` : "Nueva materia prima"} subtitulo="La categoría define el sufijo R (reciclado) y MB (masterbatch) de las mezclas">
      <form className="mat-form" onSubmit={guardar}>
        <Aviso error={accion.error} />
        <datalist id="mat-categorias">{CATEGORIAS.map(c => <option key={c} value={c} />)}</datalist>
        <div className="eje-campos">
          {CAMPOS.map(c => (
            <Campo key={c.campo} label={c.label}>
              <input className="pid-input" list={c.lista} inputMode={c.numero ? "decimal" : undefined} value={valores[c.campo]} onChange={e => setValores({ ...valores, [c.campo]: e.target.value })} />
            </Campo>
          ))}
        </div>
        <label className="pid-check"><input type="checkbox" checked={activo} onChange={e => setActivo(e.target.checked)} /> Activa</label>
        {invalidos.length > 0 && <p className="eje-error">Número no válido: {invalidos.map(c => c.label).join(", ")}.</p>}
        <button type="submit" className="pid-btn blue" disabled={!valores.codigo.trim() || !valores.nombre.trim() || invalidos.length > 0 || accion.isPending}>Guardar</button>
      </form>
    </Ventana>
  );
}

function FormIngreso({ materia, cambiaCostos, onCerrar }: { materia: MateriaPrima; cambiaCostos: boolean; onCerrar: () => void }) {
  const accion = useAccion();
  const [cantidad, setCantidad] = useState("");
  const [precio, setPrecio] = useState("");
  const [observaciones, setObservaciones] = useState("");
  const kilos = leerNumero(cantidad);
  const costo = precio.trim() ? leerNumero(precio, 4) : null;
  const precioInvalido = Boolean(precio.trim()) && costo === null;
  const guardar = (e: FormEvent) => {
    e.preventDefault();
    accion.mutate(() => materialesApi.ingresarMateria(materia.id, String(kilos), costo === null ? null : String(costo), observaciones.trim()), { onSuccess: onCerrar });
  };
  return (
    <Ventana abierta onCerrar={onCerrar} titulo={`Ingreso de ${materia.nombre}`} subtitulo={`Stock actual: ${materia.saldo_kg === null ? "sin contar" : `${kg(materia.saldo_kg)} kg`}`}>
      <form className="mat-form" onSubmit={guardar}>
        <Aviso error={accion.error} />
        <Campo label="Cantidad que entra (kg)"><input className="pid-input" inputMode="decimal" value={cantidad} onChange={e => setCantidad(e.target.value)} /></Campo>
        {cambiaCostos && <Campo label="Precio (Bs/kg), si se conoce"><input className="pid-input" inputMode="decimal" value={precio} onChange={e => setPrecio(e.target.value)} /></Campo>}
        <Campo label="Factura u observación"><input className="pid-input" maxLength={255} value={observaciones} onChange={e => setObservaciones(e.target.value)} /></Campo>
        {cambiaCostos && <p className="prg-note">Con precio, el costo por kg se recalcula como promedio ponderado entre lo que había y lo que entra.</p>}
        {precioInvalido && <p className="eje-error">Escribe el precio con hasta 4 decimales, sin separador de miles.</p>}
        <button type="submit" className="pid-btn blue" disabled={!kilos || precioInvalido || accion.isPending}>Guardar ingreso</button>
      </form>
    </Ventana>
  );
}

function FormConteo({ materia, onCerrar }: { materia: MateriaPrima; onCerrar: () => void }) {
  const accion = useAccion();
  const [cantidad, setCantidad] = useState("");
  const [motivo, setMotivo] = useState(materia.saldo_kg === null ? "Saldo inicial" : "");
  const contado = leerNumero(cantidad);
  const cambio = contado === null || materia.saldo_kg === null ? null : contado - num(materia.saldo_kg);
  const guardar = (e: FormEvent) => {
    e.preventDefault();
    accion.mutate(() => materialesApi.contarMateria(materia.id, String(contado), motivo.trim()), { onSuccess: onCerrar });
  };
  return (
    <Ventana abierta onCerrar={onCerrar} titulo={`Contar ${materia.nombre}`} subtitulo={`Stock actual: ${materia.saldo_kg === null ? "sin contar" : `${kg(materia.saldo_kg)} kg`}`}>
      <form className="mat-form" onSubmit={guardar}>
        <Aviso error={accion.error} />
        <Campo label="Cantidad contada (kg)"><input className="pid-input" inputMode="decimal" value={cantidad} onChange={e => setCantidad(e.target.value)} /></Campo>
        <Campo label="Motivo"><input className="pid-input" maxLength={255} value={motivo} onChange={e => setMotivo(e.target.value)} /></Campo>
        {cambio !== null && <p className="prg-note">El stock cambia en {cambio > 0 ? "+" : ""}{kg(cambio)} kg.</p>}
        <button type="submit" className="pid-btn blue" disabled={contado === null || !motivo.trim() || accion.isPending}>Guardar conteo</button>
      </form>
    </Ventana>
  );
}

function Movimientos({ materia, veCostos, onCerrar }: { materia: MateriaPrima; veCostos: boolean; onCerrar: () => void }) {
  const q = useMovimientosMateria(materia.id);
  const filas = q.data?.movimientos ?? [];
  return (
    <Ventana abierta ancha onCerrar={onCerrar} titulo={`Movimientos de ${materia.nombre}`} subtitulo={q.data && q.data.total > filas.length ? `Los ${filas.length} más recientes de ${q.data.total}` : materia.codigo}>
      <Aviso error={q.error} />
      {q.isLoading ? <LoadingState message="Cargando movimientos…" /> : (
        <div className="pid-scroll">
          <table className="pid-table prg-table">
            <thead><tr><th className="left">Fecha</th><th className="left">Movimiento</th><th>Entrada kg</th><th>Salida kg</th>{veCostos && <th>Precio Bs/kg</th>}<th>Saldo kg</th></tr></thead>
            <tbody>
              {filas.length === 0 && <tr><td colSpan={6} className="pid-empty">Todavía no hay movimientos.</td></tr>}
              {filas.map(m => (
                <tr key={m.id} className="pid-row">
                  <td className="left">{fechaHora(m.fecha)}</td>
                  <td className="prg-prod"><b>{m.tipo_label}{m.preparada && ` ${m.preparada}`}</b>{[m.usuario, m.observaciones].filter(Boolean).join(" · ")}</td>
                  <td>{num(m.kg) > 0 ? kg(m.kg) : "—"}</td><td>{num(m.kg) < 0 ? kg(-num(m.kg)) : "—"}</td>
                  {veCostos && <td>{fmt(m.costo_kg, 4)}</td>}
                  <td><b className={num(m.saldo_kg) < 0 ? "mat-falta" : undefined}>{kg(m.saldo_kg)}</b></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Ventana>
  );
}

function FormCosto({ materia, onCerrar }: { materia: MateriaPrima; onCerrar: () => void }) {
  const accion = useAccion();
  const [costo, setCosto] = useState(materia.costo_kg ? String(Number(materia.costo_kg)) : "");
  const valor = costo.trim() ? leerNumero(costo, 4) : null;
  const invalido = Boolean(costo.trim()) && valor === null;
  const guardar = (e: FormEvent) => {
    e.preventDefault();
    accion.mutate(() => materialesApi.cambiarCosto(materia.id, valor === null ? null : String(valor)), { onSuccess: onCerrar });
  };
  return (
    <Ventana abierta onCerrar={onCerrar} titulo={`Costo de ${materia.nombre}`} subtitulo={materia.codigo}>
      <form className="mat-form" onSubmit={guardar}>
        <Aviso error={accion.error} />
        <Campo label="Costo (Bs/kg)">
          <input className="pid-input" inputMode="decimal" value={costo} onChange={e => setCosto(e.target.value)} />
        </Campo>
        <p className="prg-note">Se usa en las órdenes nuevas. Las órdenes que no tenían costo se completan con este valor; las ya valorizadas no cambian.</p>
        {invalido && <p className="eje-error">Escribe un número con hasta 4 decimales, sin separador de miles.</p>}
        <button type="submit" className="pid-btn blue" disabled={invalido || accion.isPending}>Guardar costo</button>
      </form>
    </Ventana>
  );
}

function Importar({ onCerrar }: { onCerrar: () => void }) {
  const accion = useAccion();
  const [archivo, setArchivo] = useState<File | null>(null);
  const [resultado, setResultado] = useState<ResultadoImportacion | null>(null);
  const enviar = (elegido: File, simular: boolean) =>
    accion.mutate(async () => setResultado(await materialesApi.importar(elegido, simular)));
  const total = resultado ? resultado.nuevas + resultado.actualizadas : 0;
  const mezclas = resultado ? resultado.mezclas_nuevas + resultado.mezclas_actualizadas : 0;

  return (
    <Ventana abierta onCerrar={onCerrar} titulo="Importar materias primas y mezclas" subtitulo="Excel .xlsx con las columnas CODIGO y DESCRIPCION; las demás son opcionales. Si trae las hojas de composiciones y componentes, también entran las mezclas">
      <div className="mat-form">
        <Aviso error={accion.error} />
        <Campo label="Archivo">
          <input
            type="file"
            className="mat-archivo"
            accept=".xlsx"
            onChange={e => {
              const elegido = e.target.files?.[0] ?? null;
              setArchivo(elegido);
              setResultado(null);
              if (elegido) enviar(elegido, true);
            }}
          />
        </Campo>
        {resultado && (
          <>
            <div className={`pid-banner${resultado.simulado ? "" : " ok"}`} role="status">
              {resultado.simulado ? "Se importarían" : "Importado:"} {resultado.nuevas} nuevas y {resultado.actualizadas} que ya existen{resultado.costos ? `, con ${resultado.costos} costos` : ""}.
              {resultado.stock > 0 && ` La cantidad entra como saldo inicial en ${resultado.stock}.`}
              {resultado.stock_conservado > 0 && ` ${resultado.stock_conservado} ya tienen movimientos y conservan su saldo.`}
              {resultado.stock_otra_unidad > 0 && ` ${resultado.stock_otra_unidad} no están en kilos: su cantidad no entra al stock.`}
              {mezclas > 0 && ` Mezclas: ${resultado.mezclas_nuevas} nuevas y ${resultado.mezclas_actualizadas} que ya existen.`}
              {resultado.costos_ignorados && " La columna COSTO no se importa: tu usuario no cambia costos."}
            </div>
            {resultado.errores.length > 0 && (
              <div className="pid-banner error">
                Filas con error, que no se importan: {resultado.errores.length}
                <ul className="mat-errores">{resultado.errores.map(e => <li key={e}>{e}</li>)}</ul>
              </div>
            )}
          </>
        )}
        {resultado?.simulado && archivo && (
          <button type="button" className="pid-btn blue" disabled={!(total || mezclas) || accion.isPending} onClick={() => enviar(archivo, false)}>
            Importar {total} materias primas{mezclas ? ` y ${mezclas} mezclas` : ""}
          </button>
        )}
      </div>
    </Ventana>
  );
}

export function MateriasPrimas() {
  const q = useMaterias();
  const [busqueda, setBusqueda] = useState("");
  const [categoria, setCategoria] = useState("");
  const [soloReponer, setSoloReponer] = useState(false);
  const [ventana, setVentana] = useState<{ tipo: "ficha" | "costo" | "ingreso" | "conteo" | "movimientos"; materia: MateriaPrima | null } | { tipo: "importar" } | null>(null);
  const materias = useMemo(() => q.data?.materias_primas ?? [], [q.data]);
  const categorias = useMemo(() => [...new Set(materias.map(m => m.categoria).filter(Boolean))].sort(), [materias]);
  const visibles = materias.filter(m => (!soloReponer || estadoStock(m).reponer) && (!categoria || m.categoria === categoria) && coincide(busqueda, m.codigo, m.nombre, m.color, m.marca, m.proveedor));
  const cerrar = () => setVentana(null);

  if (q.isLoading) return <LoadingState message="Cargando materias primas…" />;
  const { puede_gestionar: gestiona, puede_ver_costos: veCostos = false, puede_cambiar_costos: cambiaCostos = false } = q.data ?? {};
  const porReponer = materias.filter(m => estadoStock(m).reponer).length;
  const totalKg = visibles.reduce((s, m) => s + num(m.saldo_kg), 0);
  const totalBs = visibles.reduce((s, m) => s + num(m.saldo_kg) * num(m.costo_kg), 0);
  const sinCosto = materias.filter(m => m.activo && m.costo_kg === null).length;

  return (
    <section aria-label="Materias primas">
      <Aviso error={q.error} />
      <div className="eje-filtros">
        <input className="pid-input" type="search" placeholder="Buscar código, descripción, color, marca o proveedor" aria-label="Buscar materia prima" value={busqueda} onChange={e => setBusqueda(e.target.value)} />
        <select className="pid-select" aria-label="Categoría" value={categoria} onChange={e => setCategoria(e.target.value)}>
          <option value="">Todas las categorías</option>
          {categorias.map(c => <option key={c}>{c}</option>)}
        </select>
        <button type="button" className={`pid-btn${soloReponer ? " sel" : ""}`} aria-pressed={soloReponer} onClick={() => setSoloReponer(!soloReponer)}>Por reponer ({porReponer})</button>
        {gestiona && (
          <>
            <button type="button" className="pid-btn" onClick={() => setVentana({ tipo: "importar" })}><Upload /> Importar Excel</button>
            <button type="button" className="pid-btn blue" onClick={() => setVentana({ tipo: "ficha", materia: null })}><Plus /> Materia prima</button>
          </>
        )}
      </div>
      {veCostos && sinCosto > 0 && <div className="pid-banner">{sinCosto} materias primas activas sin costo. Sus mezclas se muestran con «—» hasta que se registre.</div>}
      <div className="pid-card prg-card pid-scroll">
        <table className="pid-table prg-table">
          <thead>
            <tr>
              <th className="left">Código</th><th className="left">Descripción</th><th className="left">Categoría</th><th className="left">Color</th>
              <th className="left">Marca / proveedor</th><th>Stock kg</th><th title="Lo que descontarán las preparadas pendientes">Por preparar kg</th><th>Disponible kg</th>
              {veCostos && <><th>Bs/kg</th><th>Valor Bs</th></>}<th className="left">Estado</th><th />
            </tr>
          </thead>
          <tbody>
            {visibles.length === 0 && (
              <tr><td colSpan={12} className="pid-empty">{materias.length ? "Ninguna coincide con el filtro." : "Todavía no hay materias primas. Impórtalas desde Excel o añádelas una por una."}</td></tr>
            )}
            {visibles.map(m => {
              const estado = estadoStock(m);
              const libre = disponible(m);
              return (
              <tr key={m.id} className="pid-row">
                <td className="left"><button type="button" className="pid-link" aria-label={`Movimientos de ${m.codigo}`} onClick={() => setVentana({ tipo: "movimientos", materia: m })}>{m.codigo}</button></td>
                <td className="prg-prod"><b>{m.nombre}</b></td>
                <td className="left">{m.categoria || <span className="mat-falta">Sin definir</span>}</td>
                <td className="left">{m.color || "—"}</td>
                <td className="left">{[m.marca, m.proveedor].filter(Boolean).join(" / ") || "—"}</td>
                <td><b className={num(m.saldo_kg) < 0 ? "mat-falta" : undefined}>{kg(m.saldo_kg)}</b></td>
                <td>{num(m.comprometido_kg) ? kg(m.comprometido_kg) : "—"}</td>
                <td className={libre !== null && libre < 0 ? "mat-falta" : undefined}>{kg(libre)}</td>
                {veCostos && <><td>{fmt(m.costo_kg, 4)}</td><td>{m.costo_kg === null || m.saldo_kg === null ? "—" : fmt(num(m.saldo_kg) * num(m.costo_kg), 2)}</td></>}
                <td className="left"><span className={`pid-badge ${estado.tono}`}>{estado.label}</span></td>
                <td>
                  <div className="prg-actions">
                    {gestiona && (
                      <>
                        <button type="button" className="pid-btn mini blue" aria-label={`Ingreso de ${m.codigo}`} onClick={() => setVentana({ tipo: "ingreso", materia: m })}>Ingreso</button>
                        <button type="button" className="pid-btn mini" aria-label={`Contar ${m.codigo}`} onClick={() => setVentana({ tipo: "conteo", materia: m })}>Contar</button>
                      </>
                    )}
                    {gestiona && <button type="button" className="pid-btn mini" aria-label={`Editar ${m.codigo}`} onClick={() => setVentana({ tipo: "ficha", materia: m })}>Editar</button>}
                    {cambiaCostos && <button type="button" className="pid-btn mini" aria-label={`Costo de ${m.codigo}`} onClick={() => setVentana({ tipo: "costo", materia: m })}>Costo</button>}
                  </div>
                </td>
              </tr>
              );
            })}
          </tbody>
          {visibles.length > 0 && (
            <tfoot>
              <tr className="prg-total">
                <td className="left" colSpan={5}>TOTAL</td><td>{kg(totalKg)}</td><td /><td />
                {veCostos && <><td /><td>{fmt(totalBs, 2)}</td></>}<td /><td />
              </tr>
            </tfoot>
          )}
        </table>
      </div>
      {ventana?.tipo === "ingreso" && ventana.materia && <FormIngreso materia={ventana.materia} cambiaCostos={cambiaCostos} onCerrar={cerrar} />}
      {ventana?.tipo === "conteo" && ventana.materia && <FormConteo materia={ventana.materia} onCerrar={cerrar} />}
      {ventana?.tipo === "movimientos" && ventana.materia && <Movimientos materia={ventana.materia} veCostos={veCostos} onCerrar={cerrar} />}
      {ventana?.tipo === "ficha" && <FormMateria materia={ventana.materia} onCerrar={cerrar} />}
      {ventana?.tipo === "costo" && ventana.materia && <FormCosto materia={ventana.materia} onCerrar={cerrar} />}
      {ventana?.tipo === "importar" && <Importar onCerrar={cerrar} />}
    </section>
  );
}
