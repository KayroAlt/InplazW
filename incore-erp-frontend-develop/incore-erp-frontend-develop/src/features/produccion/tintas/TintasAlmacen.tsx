/** Tintas: entregar lo que pide Flexografía, anotar lo que entra y recibir lo que devuelve. */
import { useState, type FormEvent } from "react";

import { LoadingState } from "@/components/ui/States";
import { useAbiertoALaVista } from "@/hooks/usePosicion";
import { alEnviar, useEnvio } from "../materiales/envio";
import { coincide, fechaHora, leerKilos, leerNumero } from "../materiales/materiales.model";
import { Aviso, Campo } from "../materiales/partes";
import { Botones, CampoKg, Falla, Hecho, MasOpciones, PedirPorQue } from "../materiales/piezas";
import { Ventana } from "../programacion/components/Reportes";
import { fmt, num } from "../programacion/programacion.model";
import { kgTexto } from "../programacion/trabajos-dia.model";
import { Motivos } from "../registro/Motivos";
import { TablaDevoluciones, TablaPedidos } from "./partes";
import { tintasApi, useAccionTintas, useTintasAlmacen } from "./tintas.api";
import type { Articulo, DevolucionTintas, FichaArticulo, MovimientoTintas, PedidoTintas, TipoArticulo } from "./tintas.types";
import "./tintas.css";

const CLASES = [["alcohol", "Alcohol"], ["solvente", "Solvente"], ["acetato", "Acetato"]] as const;

function FormArticulo({ articulo, onCerrar }: { articulo: Articulo | null; onCerrar: () => void }) {
  const accion = useAccionTintas();
  const [tipo, setTipo] = useState<TipoArticulo>(articulo?.tipo ?? "tinta");
  const [ficha, setFicha] = useState<FichaArticulo>({
    codigo: articulo?.codigo ?? "", nombre: articulo?.nombre ?? "", color: articulo?.color ?? "", clase: articulo?.clase ?? "",
    proveedor: articulo?.proveedor ?? "", activo: articulo?.activo ?? true,
  });
  const [saldo, setSaldo] = useState("");
  const poner = (campo: keyof FichaArticulo) => (e: { target: { value: string } }) => setFicha({ ...ficha, [campo]: e.target.value });
  const tinta = tipo === "tinta";
  const inicial = saldo.trim() ? leerNumero(saldo, 2) : 0;
  const incompleta = !ficha.nombre.trim() || (tinta ? !ficha.color.trim() : !ficha.clase) || inicial === null;
  const guardar = (e: FormEvent) => {
    e.preventDefault();
    accion.mutate(() => (articulo ? tintasApi.editarArticulo(articulo.clave, ficha) : tintasApi.crearArticulo(tipo, ficha, String(inicial))), { onSuccess: onCerrar });
  };
  return (
    <Ventana abierta onCerrar={onCerrar} titulo={articulo ? `Editar ${articulo.codigo}` : "Nueva tinta o solvente"}>
      <form className="mat-form" onSubmit={guardar}>
        <Aviso error={accion.error} />
        <div className="eje-campos">
          {!articulo && (
            <Campo label="Tipo">
              <select className="pid-select" value={tipo} onChange={e => { setTipo(e.target.value as TipoArticulo); setFicha({ ...ficha, clase: "" }); }}>
                <option value="tinta">Tinta</option><option value="solvente">Solvente</option>
              </select>
            </Campo>
          )}
          <Campo label="Nombre"><input className="pid-input" maxLength={150} value={ficha.nombre} onChange={poner("nombre")} /></Campo>
          {tinta ? (
            <>
              <Campo label="Color"><input className="pid-input" maxLength={100} value={ficha.color} onChange={poner("color")} /></Campo>
              <Campo label="Tipo de tinta (opcional)"><input className="pid-input" maxLength={100} value={ficha.clase} onChange={poner("clase")} /></Campo>
            </>
          ) : (
            <Campo label="Clase">
              <select className="pid-select" value={ficha.clase} onChange={poner("clase")}>
                <option value="">Elegir…</option>
                {CLASES.map(([valor, label]) => <option key={valor} value={valor}>{label}</option>)}
              </select>
            </Campo>
          )}
          <Campo label={articulo ? "Código" : "Código (vacío = automático)"}><input className="pid-input" maxLength={50} value={ficha.codigo} onChange={poner("codigo")} /></Campo>
          <Campo label="Proveedor (opcional)"><input className="pid-input" maxLength={150} value={ficha.proveedor} onChange={poner("proveedor")} /></Campo>
          {!articulo && <Campo label="Saldo actual (kg)"><input className="pid-input" inputMode="decimal" value={saldo} onChange={e => setSaldo(e.target.value)} /></Campo>}
        </div>
        {tinta && <p className="prg-note">Con el mismo nombre de color que usa la OT, el pedido de Flexografía la propone sola.</p>}
        {articulo && <label className="pid-check"><input type="checkbox" checked={ficha.activo} onChange={e => setFicha({ ...ficha, activo: e.target.checked })} /> Activo</label>}
        <button type="submit" className="pid-btn blue" disabled={incompleta || accion.isPending}>Guardar</button>
      </form>
    </Ventana>
  );
}

/** Tintas y solventes se llevan con dos decimales. */
const leer = (texto: string) => {
  const n = leerKilos(texto);
  return n !== null && Math.abs(n * 100 - Math.round(n * 100)) < 1e-6 ? n : null;
};
const con = (n: string | number, unidad: string) => `${kgTexto(n)} ${unidad}`;

interface EnTarjeta {
  onHecho: (mensaje: string) => void;
  onCerrar: () => void;
}

function Entregar({ pedido: p, saldos, onHecho, onCerrar }: EnTarjeta & { pedido: PedidoTintas; saldos: Map<string, number> }) {
  const envio = useEnvio(onHecho, useAccionTintas);
  // Un mismo solvente puede ir en varias cámaras: lo que hay se reparte en orden.
  const [textos, setTextos] = useState<Record<number, string>>(() => {
    const libre = new Map(saldos);
    return Object.fromEntries(p.lineas.map(l => {
      const hay = Math.max(libre.get(l.articulo.clave) ?? 0, 0);
      const cantidad = Math.min(num(l.pedida), hay);
      libre.set(l.articulo.clave, hay - cantidad);
      return [l.id, kgTexto(cantidad)];
    }));
  });
  const lineas = p.lineas.map(l => ({ ...l, valor: leer(textos[l.id]) }));
  const menos = lineas.some(l => l.valor !== null && l.valor < num(l.pedida));
  const entregar = (motivo: string) => {
    const usado = new Map<string, number>();
    for (const l of lineas) {
      const { clave, nombre, unidad } = l.articulo;
      if (l.valor === null) return envio.setError(`Revisa la cantidad de ${nombre}.`);
      if (l.valor > num(l.pedida)) return envio.setError(`Solo pidieron ${con(l.pedida, unidad)} de ${nombre}.`);
      usado.set(clave, (usado.get(clave) ?? 0) + l.valor);
      const hay = saldos.get(clave) ?? 0;
      if ((usado.get(clave) ?? 0) > hay + 0.001) return envio.setError(`Solo hay ${con(hay, unidad)} de ${nombre}.`);
    }
    envio.enviar(
      () => tintasApi.entregar(p.id, lineas.map(l => ({ linea: l.id, cantidad: String(l.valor) })), motivo),
      `Entregado a ${p.maquina} para ${p.orden_produccion.numero}. Falta que Flexografía confirme.`,
    );
  };
  return (
    <div className="mat-formulario">
      <h3>¿Cuánto entregas?</h3>
      {lineas.map(l => (
        <CampoKg key={l.id} label={`${l.articulo.nombre}, cámara ${l.camara} (hay ${kgTexto(saldos.get(l.articulo.clave) ?? 0)})`} unidad={l.articulo.unidad} valor={textos[l.id]}
          onChange={v => { setTextos({ ...textos, [l.id]: v }); envio.setError(""); }} />
      ))}
      <Falla texto={envio.error} />
      {menos && <span className="mat-pregunta">¿Por qué entregas menos?</span>}
      {menos
        ? <Motivos opciones={["No hay más"]} confirmar="Entregar" ocupado={envio.ocupado} onEnviar={entregar} />
        : <button type="button" className="reg-boton verde" disabled={envio.ocupado} onClick={() => entregar("")}>{envio.ocupado ? "Guardando…" : "Entregar"}</button>}
      <button type="button" className="reg-enlace mat-izq" onClick={onCerrar}>Cerrar</button>
    </div>
  );
}

function QuitarPedido({ pedido: p, onHecho, onCerrar }: EnTarjeta & { pedido: PedidoTintas }) {
  const envio = useEnvio(onHecho, useAccionTintas);
  return p.estado === "pendiente" ? (
    <PedirPorQue titulo="No atender este pedido" opciones={["Ya no se necesita", "Se pidió por error"]} boton="Quitar el pedido" envio={envio} onCerrar={onCerrar}
      onEnviar={motivo => envio.enviar(() => tintasApi.anular(p.id, motivo), `Se quitó el pedido ${p.numero}.`)} />
  ) : (
    <PedirPorQue titulo="Quitar esta entrega" nota="Lo entregado vuelve a lo que hay y el pedido queda otra vez por entregar." opciones={["Me equivoqué de cantidad", "Me equivoqué de trabajo"]} boton="Quitar la entrega" envio={envio} onCerrar={onCerrar}
      onEnviar={motivo => envio.enviar(() => tintasApi.anularEntrega(p.id, motivo), `Se quitó la entrega de ${p.numero}.`)} />
  );
}

function RecibirDevolucion({ devolucion: d, onHecho, onCerrar }: EnTarjeta & { devolucion: DevolucionTintas }) {
  const envio = useEnvio(onHecho, useAccionTintas);
  const [texto, setTexto] = useState(kgTexto(d.cantidad));
  const valor = leer(texto);
  const menos = valor !== null && valor < num(d.cantidad);
  const recibir = (motivo: string) => {
    if (valor === null) return envio.setError("Escribe cuánto volvió.");
    if (valor > num(d.cantidad)) return envio.setError(`Como máximo ${con(d.cantidad, d.articulo.unidad)}.`);
    envio.enviar(() => tintasApi.recibirDevolucion(d.id, String(valor), motivo), `Volvieron ${con(valor, d.articulo.unidad)} de ${d.articulo.nombre}.`);
  };
  return (
    <div className="mat-formulario">
      <CampoKg label="¿Cuánto volvió?" foco unidad={d.articulo.unidad} valor={texto} onChange={v => { setTexto(v); envio.setError(""); }} />
      <Falla texto={envio.error} />
      {menos && <span className="mat-pregunta">¿Por qué volvió menos?</span>}
      {menos
        ? <Motivos opciones={["Se derramó", "La balanza marca distinto"]} confirmar="Confirmar" ocupado={envio.ocupado} onEnviar={recibir} />
        : <button type="button" className="reg-boton verde" disabled={envio.ocupado} onClick={() => recibir("")}>{envio.ocupado ? "Guardando…" : "Confirmar"}</button>}
      <button type="button" className="reg-enlace mat-izq" onClick={onCerrar}>Cerrar</button>
    </div>
  );
}

function Entro({ articulo: a, onHecho, onCerrar }: EnTarjeta & { articulo: Articulo }) {
  const envio = useEnvio(onHecho, useAccionTintas);
  const [texto, setTexto] = useState("");
  const [nota, setNota] = useState("");
  const guardar = () => {
    const entra = leer(texto);
    if (!entra) return envio.setError("Escribe cuánto entró, hasta con dos decimales.");
    envio.enviar(() => tintasApi.ingresar(a.clave, String(entra), nota.trim()), `Listo: ahora hay ${con(num(a.saldo) + entra, a.unidad)} de ${a.nombre}.`);
  };
  return (
    <form className="mat-formulario" onSubmit={alEnviar(guardar)}>
      <CampoKg label="¿Cuánto entró?" foco unidad={a.unidad} valor={texto} onChange={v => { setTexto(v); envio.setError(""); }} />
      <Campo label="Factura o nota, si tienes"><input className="pid-input" maxLength={255} value={nota} onChange={e => setNota(e.target.value)} /></Campo>
      <Falla texto={envio.error} />
      <Botones texto="Guardar" ocupado={envio.ocupado} onCerrar={onCerrar} />
    </form>
  );
}

function Contar({ articulo: a, onHecho, onCerrar }: EnTarjeta & { articulo: Articulo }) {
  const envio = useEnvio(onHecho, useAccionTintas);
  const [texto, setTexto] = useState("");
  const guardar = (motivo: string) => {
    const contado = leer(texto);
    if (contado === null) return envio.setError("Escribe cuánto contaste, hasta con dos decimales.");
    envio.enviar(() => tintasApi.ajustar(a.clave, String(contado), motivo), `Listo: hay ${con(contado, a.unidad)} de ${a.nombre}.`);
  };
  return (
    <PedirPorQue titulo="Corregir cantidad" opciones={["Se contó todo", "Error al anotar"]} boton="Guardar" envio={envio} onEnviar={guardar} onCerrar={onCerrar}>
      <CampoKg label="Lo que contaste" foco unidad={a.unidad} valor={texto} onChange={v => { setTexto(v); envio.setError(""); }} />
    </PedirPorQue>
  );
}

function Movimientos({ movimientos }: { movimientos: MovimientoTintas[] }) {
  return (
    <section className="pid-card prg-card" aria-label="Entradas y salidas">
      <div className="pid-scroll">
        <table className="pid-table prg-table" aria-label="Movimientos de tintas y solventes">
          <thead><tr><th className="left">Fecha</th><th className="left">Tinta o solvente</th><th className="left">Qué pasó</th><th className="left">Trabajo</th><th>Cantidad</th><th className="left">Usuario</th></tr></thead>
          <tbody>
            {movimientos.length === 0 && <tr><td colSpan={6} className="pid-empty">Todavía no hay entradas ni salidas.</td></tr>}
            {movimientos.map(m => (
              <tr key={m.id} className="pid-row">
                <td className="left">{fechaHora(m.fecha)}</td>
                <td className="left">{m.articulo.nombre}</td>
                <td className="left">{m.motivo}{m.observaciones && <small className="mat-nota">{m.observaciones}</small>}</td>
                <td className="left">{m.orden ?? "—"}</td>
                <td>{num(m.cantidad) > 0 && "+"}{fmt(m.cantidad, 2)}</td>
                <td className="left">{m.usuario}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}

type Tipo = "entregar" | "quitar" | "recibir" | "entro" | "contar";
type OpcionTintas = "nueva" | "movimientos" | "devoluciones" | "pedidos";
const ABIERTOS = ["pendiente", "entregado"];

export function TintasAlmacen() {
  const q = useTintasAlmacen();
  const [abierta, setAbierta] = useState<{ tipo: Tipo; id: string } | null>(null);
  const [ficha, setFicha] = useState<{ articulo: Articulo | null } | null>(null);
  const [busqueda, setBusqueda] = useState("");
  const [aviso, setAviso] = useState("");
  const [opcion, setOpcion] = useState<OpcionTintas | null>(null);
  useAbiertoALaVista(abierta, ".mat-tarjeta.sel");
  const d = q.data;
  if (!d) return q.error ? <Aviso error={q.error} /> : <LoadingState message="Cargando tintas y solventes…" />;

  const almacen = d.puede_entregar;
  const saldos = new Map(d.articulos.map(a => [a.clave, num(a.saldo)]));
  const pedidos = d.pedidos.filter(p => ABIERTOS.includes(p.estado)).sort((a, b) => ABIERTOS.indexOf(a.estado) - ABIERTOS.indexOf(b.estado) || a.id - b.id);
  const devoluciones = d.devoluciones.filter(x => x.estado === "pendiente");
  const piden = new Map<string, number>();
  for (const p of pedidos) if (p.estado === "pendiente") for (const l of p.lineas) piden.set(l.articulo.clave, (piden.get(l.articulo.clave) ?? 0) + num(l.pedida));
  const falta = (a: Articulo) => (piden.get(a.clave) ?? 0) > num(a.saldo);
  const articulos = d.articulos.filter(a => coincide(busqueda, a.codigo, a.nombre, a.color, a.proveedor))
    .sort((a, b) => Number(b.activo) - Number(a.activo) || Number(falta(b)) - Number(falta(a)) || a.nombre.localeCompare(b.nombre));

  const abrir = (tipo: Tipo, id: string) => { setAviso(""); setAbierta({ tipo, id }); };
  const enTarjeta: EnTarjeta = { onHecho: mensaje => { setAbierta(null); setAviso(mensaje); }, onCerrar: () => setAbierta(null) };
  const tipoDe = (id: string) => (abierta?.id === id ? abierta.tipo : null);

  return (
    <>
      <Aviso error={q.error} />
      <Hecho mensaje={aviso} />
      <div className="mat-dos">
        <section aria-label="Lo que pide Flexografía">
          <h2>Lo que pide Flexografía</h2>
          {pedidos.length === 0 && <p className="pid-empty">No hay pedidos por entregar.</p>}
          {pedidos.map(p => {
            const id = `p${p.id}`;
            const tipo = tipoDe(id);
            const pendiente = p.estado === "pendiente";
            return (
              <article key={p.id} className={`pid-card reg-tarjeta mat-tarjeta${tipo ? " sel" : ""}`} aria-label={p.numero}>
                <div className="dia-fila">
                  <div><b className="mat-nombre">{p.orden_produccion.numero}</b> · {p.maquina}</div>
                  <span className={`pid-badge ${pendiente ? "pendiente" : "en_curso"}`}>{pendiente ? "Por entregar" : "Falta que confirmen"}</span>
                </div>
                {tipo !== "entregar" && (
                  <ul className="mat-lineas">
                    {p.lineas.map(l => <li key={l.id}><span>{l.articulo.nombre}<small> · cámara {l.camara}</small></span><b>{con(l.entregada ?? l.pedida, l.articulo.unidad)}</b></li>)}
                  </ul>
                )}
                {(p.observaciones || p.motivo_entrega) && <p className="reg-nota">{[p.observaciones, p.motivo_entrega].filter(Boolean).join(" · ")}</p>}
                {almacen && !tipo && (
                  <div className="mat-enlaces">
                    {pendiente && <button type="button" className="reg-boton verde mat-boton" aria-label={`Entregar ${p.numero}`} onClick={() => abrir("entregar", id)}>Entregar</button>}
                    <button type="button" className="reg-enlace" aria-label={`${pendiente ? "No atender" : "Quitar la entrega de"} ${p.numero}`} onClick={() => abrir("quitar", id)}>{pendiente ? "No atender" : "Quitar esta entrega"}</button>
                  </div>
                )}
                {tipo === "entregar" && <Entregar pedido={p} saldos={saldos} {...enTarjeta} />}
                {tipo === "quitar" && <QuitarPedido pedido={p} {...enTarjeta} />}
              </article>
            );
          })}
          {devoluciones.length > 0 && <h2>Lo que devuelve</h2>}
          {devoluciones.map(x => {
            const id = `d${x.id}`;
            const tipo = tipoDe(id);
            return (
              <article key={x.id} className={`pid-card reg-tarjeta mat-tarjeta${tipo ? " sel" : ""}`} aria-label={x.numero}>
                <div className="dia-fila">
                  <div><b className="mat-nombre">{x.articulo.nombre}</b> · {x.orden_produccion.numero}<small>{con(x.cantidad, x.articulo.unidad)} vuelven a Almacenes. {x.motivo}</small></div>
                  {almacen && !tipo && <button type="button" className="reg-boton mat-boton" aria-label={`Ya volvió ${x.numero}`} onClick={() => abrir("recibir", id)}>Ya volvió</button>}
                </div>
                {tipo === "recibir" && <RecibirDevolucion devolucion={x} {...enTarjeta} />}
              </article>
            );
          })}
        </section>

        <section aria-label="Lo que hay">
          <h2>Lo que hay</h2>
          {d.articulos.length > 8 && <input className="pid-input mat-buscar" type="search" placeholder="Buscar tinta o solvente" aria-label="Buscar tinta o solvente" value={busqueda} onChange={e => setBusqueda(e.target.value)} />}
          {articulos.length === 0 && <p className="pid-empty">{d.articulos.length ? "Ninguna coincide." : "Añade las tintas y los solventes en «Más opciones» para que Flexografía pueda pedirlos."}</p>}
          {articulos.map(a => {
            const tipo = tipoDe(a.clave);
            const pedida = piden.get(a.clave) ?? 0;
            return (
              <article key={a.clave} className={`pid-card reg-tarjeta mat-tarjeta${tipo ? " sel" : ""}`} aria-label={a.nombre}>
                <div className="dia-fila">
                  <div>
                    <b className="mat-nombre">{a.nombre}</b>
                    <small className={falta(a) ? "mat-mal" : undefined}>Hay {con(a.saldo, a.unidad)}{falta(a) && `, piden ${con(pedida, a.unidad)}`}</small>
                    {num(a.en_otro_almacen) > 0 && <small>Hay además {con(a.en_otro_almacen!, a.unidad)} en otro almacén: no se entregan desde aquí.</small>}
                    <small>{[a.codigo, a.clase_label, !a.activo && "Ya no se usa"].filter(Boolean).join(" · ")}</small>
                  </div>
                  {almacen && !tipo && a.activo && <button type="button" className="reg-boton mat-boton" aria-label={`Entró más ${a.nombre}`} onClick={() => abrir("entro", a.clave)}>Entró más</button>}
                </div>
                {almacen && !tipo && (
                  <div className="mat-enlaces">
                    <button type="button" className="reg-enlace" aria-label={`Corregir cantidad de ${a.nombre}`} onClick={() => abrir("contar", a.clave)}>Corregir cantidad</button>
                    <button type="button" className="reg-enlace" aria-label={`Ficha de ${a.nombre}`} onClick={() => setFicha({ articulo: a })}>Ficha</button>
                  </div>
                )}
                {tipo === "entro" && <Entro articulo={a} {...enTarjeta} />}
                {tipo === "contar" && <Contar articulo={a} {...enTarjeta} />}
              </article>
            );
          })}
        </section>
      </div>

      <MasOpciones<OpcionTintas> abierta={opcion} onAbrir={id => (id === "nueva" ? setFicha({ articulo: null }) : setOpcion(id))} opciones={[
        ...(almacen ? [{ id: "nueva" as const, label: "Añadir tinta o solvente" }] : []),
        { id: "movimientos", label: "Entradas y salidas" },
        { id: "devoluciones", label: "Lo que devolvió Flexografía" },
        { id: "pedidos", label: "Todos los pedidos" },
      ]}>
        {opcion === "movimientos" && <Movimientos movimientos={d.movimientos} />}
        {opcion === "devoluciones" && <section className="pid-card prg-card" aria-label="Devoluciones"><TablaDevoluciones conTrabajo devoluciones={d.devoluciones} acciones={() => null} /></section>}
        {opcion === "pedidos" && <section className="pid-card prg-card" aria-label="Todos los pedidos"><TablaPedidos conTrabajo pedidos={d.pedidos} vacio="Todavía no hay pedidos." acciones={() => null} /></section>}
      </MasOpciones>
      {ficha && <FormArticulo articulo={ficha.articulo} onCerrar={() => setFicha(null)} />}
    </>
  );
}
