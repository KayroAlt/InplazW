/** Almacenes: entrega los pedidos de Flexografía, recibe el sobrante y lleva las existencias de tintas y solventes. */
import { useState, type FormEvent } from "react";
import { Plus } from "lucide-react";

import { LoadingState } from "@/components/ui/States";
import { coincide, fechaHora, leerNumero } from "../materiales/materiales.model";
import { Aviso, Campo, PedirMotivo } from "../materiales/partes";
import { Ventana } from "../programacion/components/Reportes";
import { fmt, num } from "../programacion/programacion.model";
import { FormCantidad, FormCantidades, TablaDevoluciones, TablaPedidos } from "./partes";
import { tintasApi, useAccionTintas, useTintasAlmacen } from "./tintas.api";
import { cantidad } from "./tintas.model";
import type { Articulo, DevolucionTintas, FichaArticulo, PedidoTintas, TipoArticulo } from "./tintas.types";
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

type Abierto =
  | { tipo: "entregar" | "anular" | "anular-entrega"; pedido: PedidoTintas }
  | { tipo: "recibir"; devolucion: DevolucionTintas }
  | { tipo: "ficha"; articulo: Articulo | null }
  | { tipo: "ingreso" | "ajuste"; articulo: Articulo };

const ABIERTOS = ["pendiente", "entregado"];
/** Primero lo que espera a Almacenes, después lo que está en tránsito. */
const orden = (p: PedidoTintas) => (ABIERTOS.includes(p.estado) ? ABIERTOS.indexOf(p.estado) : ABIERTOS.length);

export function TintasAlmacen() {
  const q = useTintasAlmacen();
  const accion = useAccionTintas();
  const [abierto, setAbierto] = useState<Abierto | null>(null);
  const [busqueda, setBusqueda] = useState("");
  const [cerrados, setCerrados] = useState(false);
  const d = q.data;
  if (!d) return q.error ? <Aviso error={q.error} /> : <LoadingState message="Cargando tintas y solventes…" />;

  const cerrar = () => { setAbierto(null); accion.reset(); };
  const entrega = d.puede_entregar;
  const pedidos = d.pedidos.filter(p => cerrados || ABIERTOS.includes(p.estado)).sort((a, b) => orden(a) - orden(b) || b.id - a.id);
  const devoluciones = d.devoluciones.filter(x => cerrados || x.estado === "pendiente");
  const articulos = d.articulos.filter(a => coincide(busqueda, a.codigo, a.nombre, a.color, a.proveedor));

  return (
    <>
      <Aviso error={q.error} />
      <section className="pid-card prg-card" aria-label="Pedidos de Flexografía">
        <div className="prg-card-head">
          <h2>Pedidos de Flexografía</h2>
          <label className="pid-check"><input type="checkbox" checked={cerrados} onChange={e => setCerrados(e.target.checked)} /> Ver también lo cerrado</label>
        </div>
        <TablaPedidos conTrabajo pedidos={pedidos} vacio="No hay pedidos por entregar." acciones={p => entrega && (
          <>
            {p.estado === "pendiente" && <button type="button" className="pid-btn mini blue" aria-label={`Entregar ${p.numero}`} onClick={() => setAbierto({ tipo: "entregar", pedido: p })}>Entregar</button>}
            {p.estado === "pendiente" && <button type="button" className="pid-btn mini" aria-label={`Anular ${p.numero}`} onClick={() => setAbierto({ tipo: "anular", pedido: p })}>Anular</button>}
            {p.estado === "entregado" && <button type="button" className="pid-btn mini" aria-label={`Corregir entrega de ${p.numero}`} onClick={() => setAbierto({ tipo: "anular-entrega", pedido: p })}>Corregir entrega</button>}
          </>
        )} />
      </section>

      {devoluciones.length > 0 && (
        <section className="pid-card prg-card mat-bloque" aria-label="Devoluciones de Flexografía">
          <div className="prg-card-head"><h2>Devoluciones de Flexografía</h2></div>
          <TablaDevoluciones conTrabajo devoluciones={devoluciones} acciones={x => entrega && x.estado === "pendiente" && (
            <button type="button" className="pid-btn mini blue" aria-label={`Recibir ${x.numero}`} onClick={() => setAbierto({ tipo: "recibir", devolucion: x })}>Recibir</button>
          )} />
        </section>
      )}

      <section className="pid-card prg-card mat-bloque" aria-label="Existencias">
        <div className="prg-card-head">
          <h2>Existencias</h2>
          <div className="prg-row">
            <input className="pid-input" type="search" placeholder="Buscar" aria-label="Buscar tinta o solvente" value={busqueda} onChange={e => setBusqueda(e.target.value)} />
            {entrega && <button type="button" className="pid-btn blue" onClick={() => setAbierto({ tipo: "ficha", articulo: null })}><Plus /> Tinta o solvente</button>}
          </div>
        </div>
        <div className="pid-scroll">
          <table className="pid-table prg-table" aria-label="Existencias de tintas y solventes">
            <thead><tr><th className="left">Código</th><th className="left">Nombre</th><th className="left">Tipo</th><th className="left">Proveedor</th><th>Saldo</th><th /></tr></thead>
            <tbody>
              {articulos.length === 0 && <tr><td colSpan={6} className="pid-empty">{d.articulos.length ? "Ninguno coincide con la búsqueda." : "Registra las tintas y los solventes con su saldo actual para que Flexografía pueda pedirlos."}</td></tr>}
              {articulos.map(a => (
                <tr key={a.clave} className="pid-row">
                  <td className="left">{a.codigo}</td>
                  <td className="prg-prod"><b>{a.nombre}</b>{[a.color, !a.activo && "Inactivo"].filter(Boolean).join(" · ")}</td>
                  <td className="left">{[a.tipo === "tinta" && "Tinta", a.clase_label].filter(Boolean).join(" ")}</td>
                  <td className="left">{a.proveedor || "—"}</td>
                  <td><b className={num(a.saldo) > 0 ? undefined : "mat-falta"}>{cantidad(a.saldo, a)}</b></td>
                  <td>{entrega && (
                    <div className="prg-actions">
                      <button type="button" className="pid-btn mini" aria-label={`Ingreso de ${a.nombre}`} onClick={() => setAbierto({ tipo: "ingreso", articulo: a })}>Ingreso</button>
                      <button type="button" className="pid-btn mini" aria-label={`Ajustar ${a.nombre}`} onClick={() => setAbierto({ tipo: "ajuste", articulo: a })}>Ajustar</button>
                      <button type="button" className="pid-btn mini" aria-label={`Editar ${a.nombre}`} onClick={() => setAbierto({ tipo: "ficha", articulo: a })}>Editar</button>
                    </div>
                  )}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {d.movimientos.length > 0 && (
          <details className="eje-registros">
            <summary>Últimos movimientos ({d.movimientos.length})</summary>
            <div className="pid-scroll">
              <table className="pid-table prg-table" aria-label="Movimientos de tintas y solventes">
                <thead><tr><th className="left">Fecha</th><th className="left">Artículo</th><th className="left">Movimiento</th><th className="left">ID</th><th>Cantidad</th><th className="left">Usuario</th></tr></thead>
                <tbody>
                  {d.movimientos.map(m => (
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
          </details>
        )}
      </section>

      {abierto?.tipo === "entregar" && (
        <FormCantidades pedido={abierto.pedido} titulo={`Entregar ${abierto.pedido.numero}`} boton="Entregar a Flexografía" campo="pedida"
          saldos={new Map(d.articulos.map(a => [a.clave, num(a.saldo)]))}
          onEnviar={(lineas, motivo) => tintasApi.entregar(abierto.pedido.id, lineas, motivo)} onCerrar={cerrar} />
      )}
      {abierto?.tipo === "anular" && (
        <PedirMotivo titulo={`Anular ${abierto.pedido.numero}`} detalle="El pedido no se atenderá." ocupado={accion.isPending} error={accion.error}
          onConfirmar={motivo => accion.mutate(() => tintasApi.anular(abierto.pedido.id, motivo), { onSuccess: cerrar })} onCerrar={cerrar} />
      )}
      {abierto?.tipo === "anular-entrega" && (
        <PedirMotivo titulo={`Corregir la entrega de ${abierto.pedido.numero}`} detalle="Lo entregado vuelve al saldo y el pedido queda otra vez por entregar." ocupado={accion.isPending} error={accion.error}
          onConfirmar={motivo => accion.mutate(() => tintasApi.anularEntrega(abierto.pedido.id, motivo), { onSuccess: cerrar })} onCerrar={cerrar} />
      )}
      {abierto?.tipo === "recibir" && (
        <FormCantidad titulo={`Recibir ${abierto.devolucion.numero}`} subtitulo={`${abierto.devolucion.articulo.nombre} · devuelto ${cantidad(abierto.devolucion.cantidad, abierto.devolucion.articulo)}`}
          label={`Cantidad recibida (${abierto.devolucion.articulo.unidad})`} inicial={abierto.devolucion.cantidad} minimo={0} maximo={num(abierto.devolucion.cantidad)}
          texto={{ label: "Motivo de la diferencia", exige: "si-falta" }} boton="Confirmar recepción"
          onEnviar={(kg, motivo) => tintasApi.recibirDevolucion(abierto.devolucion.id, kg, motivo)} onCerrar={cerrar} />
      )}
      {abierto?.tipo === "ingreso" && (
        <FormCantidad titulo={`Ingreso de ${abierto.articulo.nombre}`} subtitulo={`Saldo actual: ${cantidad(abierto.articulo.saldo, abierto.articulo)}`}
          label={`Cantidad que ingresa (${abierto.articulo.unidad})`} texto={{ label: "Observaciones (opcional)", exige: "nunca" }} boton="Registrar ingreso"
          onEnviar={(kg, nota) => tintasApi.ingresar(abierto.articulo.clave, kg, nota)} onCerrar={cerrar} />
      )}
      {abierto?.tipo === "ajuste" && (
        <FormCantidad titulo={`Ajustar ${abierto.articulo.nombre}`} subtitulo={`Saldo actual: ${cantidad(abierto.articulo.saldo, abierto.articulo)}`}
          label={`Cantidad contada (${abierto.articulo.unidad})`} minimo={0} texto={{ label: "Motivo", exige: "siempre" }} boton="Guardar saldo"
          onEnviar={(kg, motivo) => tintasApi.ajustar(abierto.articulo.clave, kg, motivo)} onCerrar={cerrar} />
      )}
      {abierto?.tipo === "ficha" && <FormArticulo articulo={abierto.articulo} onCerrar={cerrar} />}
    </>
  );
}
