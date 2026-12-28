/** Formularios y ventanas de una materia prima: entradas, conteo, ficha, precio, historial e importación desde Excel. */
import { useState, type FormEvent } from "react";

import { LoadingState } from "@/components/ui/States";
import { Ventana } from "../programacion/components/Reportes";
import { fmt, num } from "../programacion/programacion.model";
import { alEnviar, useEnvio } from "./envio";
import { materialesApi, useAccion, useMovimientosMateria } from "./materiales.api";
import { fechaHora, kilos, leerKilos, leerNumero, redondear } from "./materiales.model";
import type { FichaMateria, MateriaPrima, ResultadoImportacion } from "./materiales.types";
import { Aviso, Campo } from "./partes";
import { Botones, CampoKg, Falla, PedirPorQue } from "./piezas";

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
  { campo: "inventario_minimo", label: "Mínimo que debe haber (kg)", numero: true },
  { campo: "inventario_maximo", label: "Máximo que debe haber (kg)", numero: true },
];
const CATEGORIAS = ["VIRGEN", "RECICLADO", "MASTERBATCH"];
const kg = (n: number | string | null) => (n === null ? "—" : kilos(n));

export function FormMateria({ materia, onCerrar }: { materia: MateriaPrima | null; onCerrar: () => void }) {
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
    <Ventana abierta onCerrar={onCerrar} titulo={materia ? `Editar ${materia.codigo}` : "Nueva materia prima"} subtitulo="Con la categoría se arma el nombre de las recetas: R es reciclado y MB es masterbatch">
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

export function Entro({ materia: m, cambiaCostos, onHecho, onCerrar }: { materia: MateriaPrima; cambiaCostos: boolean; onHecho: (mensaje: string) => void; onCerrar: () => void }) {
  const envio = useEnvio(onHecho);
  const [cantidad, setCantidad] = useState("");
  const [precio, setPrecio] = useState("");
  const [factura, setFactura] = useState("");
  const entra = leerKilos(cantidad);
  const costo = precio.trim() ? leerNumero(precio, 4) : null;
  const guardar = () => {
    if (!entra) return envio.setError("Escribe cuántos kg entraron.");
    if (precio.trim() && costo === null) return envio.setError("Revisa el precio: hasta 4 decimales y sin punto de miles.");
    envio.enviar(
      () => materialesApi.ingresarMateria(m.id, String(entra), costo === null ? null : String(costo), factura.trim()),
      `Listo: ahora hay ${kilos(num(m.saldo_kg) + entra)} kg de ${m.nombre}.`,
    );
  };
  return (
    <form className="mat-formulario" onSubmit={alEnviar(guardar)}>
      <h3>Entró {m.nombre}</h3>
      <CampoKg label="¿Cuántos kg entraron?" foco valor={cantidad} onChange={v => { setCantidad(v); envio.setError(""); }} />
      {cambiaCostos && (
        <>
          <CampoKg label="Precio por kg, si lo sabes" unidad="Bs" valor={precio} onChange={v => { setPrecio(v); envio.setError(""); }} />
          <p className="reg-nota">Con el precio se vuelve a calcular el costo por kg: el promedio entre lo que había y lo que entra.</p>
        </>
      )}
      <Campo label="Factura o nota, si tienes"><input className="pid-input" maxLength={255} value={factura} onChange={e => setFactura(e.target.value)} /></Campo>
      <Falla texto={envio.error} />
      <Botones texto="Guardar" ocupado={envio.ocupado} onCerrar={onCerrar} />
    </form>
  );
}

export function Contar({ materia: m, onHecho, onCerrar }: { materia: MateriaPrima; onHecho: (mensaje: string) => void; onCerrar: () => void }) {
  const envio = useEnvio(onHecho);
  const [cantidad, setCantidad] = useState("");
  const contado = leerKilos(cantidad);
  const cambio = contado === null || m.saldo_kg === null ? 0 : redondear(contado - num(m.saldo_kg));
  const guardar = (motivo: string) => {
    if (contado === null) return envio.setError("Escribe cuántos kg contaste.");
    envio.enviar(() => materialesApi.contarMateria(m.id, String(contado), motivo), `Listo: hay ${kilos(contado)} kg de ${m.nombre}.`);
  };
  const campo = <CampoKg label="Kg que contaste" foco valor={cantidad} onChange={v => { setCantidad(v); envio.setError(""); }} />;
  // La primera vez no hay nada que corregir: no se pide motivo.
  if (m.saldo_kg === null) {
    return (
      <form className="mat-formulario" onSubmit={alEnviar(() => guardar("Saldo inicial"))}>
        <h3>¿Cuánto hay?</h3>
        {campo}
        <Falla texto={envio.error} />
        <Botones texto="Guardar" ocupado={envio.ocupado} onCerrar={onCerrar} />
      </form>
    );
  }
  return (
    <PedirPorQue titulo="Corregir cantidad" opciones={["Se contó todo", "Error al anotar"]} boton="Guardar" envio={envio} onEnviar={guardar} onCerrar={onCerrar}>
      {campo}
      {cambio !== 0 && <p className="reg-nota">Son {kilos(Math.abs(cambio))} kg {cambio > 0 ? "más" : "menos"} de lo que dice el sistema.</p>}
    </PedirPorQue>
  );
}

export function Movimientos({ materia, veCostos, onCerrar }: { materia: MateriaPrima; veCostos: boolean; onCerrar: () => void }) {
  const q = useMovimientosMateria(materia.id);
  const filas = q.data?.movimientos ?? [];
  return (
    <Ventana abierta ancha onCerrar={onCerrar} titulo={`Entradas y salidas de ${materia.nombre}`} subtitulo={q.data && q.data.total > filas.length ? `Los ${filas.length} más recientes de ${q.data.total}` : materia.codigo}>
      <Aviso error={q.error} />
      {q.isLoading ? <LoadingState message="Cargando entradas y salidas…" /> : (
        <div className="pid-scroll">
          <table className="pid-table prg-table">
            <thead><tr><th className="left">Fecha</th><th className="left">Movimiento</th><th>Entrada kg</th><th>Salida kg</th>{veCostos && <th>Precio Bs/kg</th>}<th>Saldo kg</th></tr></thead>
            <tbody>
              {filas.length === 0 && <tr><td colSpan={6} className="pid-empty">Todavía no hay entradas ni salidas.</td></tr>}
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

export function FormCosto({ materia, onCerrar }: { materia: MateriaPrima; onCerrar: () => void }) {
  const accion = useAccion();
  const [costo, setCosto] = useState(materia.costo_kg ? String(Number(materia.costo_kg)) : "");
  const valor = costo.trim() ? leerNumero(costo, 4) : null;
  const invalido = Boolean(costo.trim()) && valor === null;
  const guardar = (e: FormEvent) => {
    e.preventDefault();
    accion.mutate(() => materialesApi.cambiarCosto(materia.id, valor === null ? null : String(valor)), { onSuccess: onCerrar });
  };
  return (
    <Ventana abierta onCerrar={onCerrar} titulo={`Precio de ${materia.nombre}`} subtitulo={materia.codigo}>
      <form className="mat-form" onSubmit={guardar}>
        <Aviso error={accion.error} />
        <Campo label="Precio por kg (Bs)">
          <input className="pid-input" inputMode="decimal" value={costo} onChange={e => setCosto(e.target.value)} />
        </Campo>
        <p className="prg-note">Se usa en las mezclas nuevas. Las que no tenían precio se completan con este valor; las demás no cambian.</p>
        {invalido && <p className="eje-error">Escribe un número con hasta 4 decimales, sin separador de miles.</p>}
        <button type="submit" className="pid-btn blue" disabled={invalido || accion.isPending}>Guardar precio</button>
      </form>
    </Ventana>
  );
}

export function Importar({ onCerrar }: { onCerrar: () => void }) {
  const accion = useAccion();
  const [archivo, setArchivo] = useState<File | null>(null);
  const [resultado, setResultado] = useState<ResultadoImportacion | null>(null);
  const enviar = (elegido: File, simular: boolean) =>
    accion.mutate(async () => setResultado(await materialesApi.importar(elegido, simular)));
  const total = resultado ? resultado.nuevas + resultado.actualizadas : 0;
  const mezclas = resultado ? resultado.mezclas_nuevas + resultado.mezclas_actualizadas : 0;

  return (
    <Ventana abierta onCerrar={onCerrar} titulo="Importar materias primas y recetas" subtitulo="Excel .xlsx con las columnas CODIGO y DESCRIPCION; las demás son opcionales. Si trae las hojas de composiciones y componentes, también entran las recetas">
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
              {mezclas > 0 && ` Recetas: ${resultado.mezclas_nuevas} nuevas y ${resultado.mezclas_actualizadas} que ya existen.`}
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
            Importar {total} materias primas{mezclas ? ` y ${mezclas} recetas` : ""}
          </button>
        )}
      </div>
    </Ventana>
  );
}
