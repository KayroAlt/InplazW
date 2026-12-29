/** Mezclas por preparar: cuántos kg, y cada carga de hasta 250 kg con sus materiales para marcar y su peso. */
import { useState } from "react";

import { num } from "../programacion/programacion.model";
import { lista } from "../programacion/trabajos-dia.model";
import { alEnviar, errorKg, useEnvio } from "./envio";
import { materialesApi } from "./materiales.api";
import { CAPACIDAD_KG, describirCargas, dividirEnCargas, kilos, leerKilos } from "./materiales.model";
import type { Mezcla } from "./materiales.types";
import { abrirReceta, botonReceta, paraTexto, type Abierto, type CargaReceta, type RecetaPorPreparar } from "./mezclas-hoy.model";
import { Botones, CampoKg, Falla, Nota, PedirPorQue } from "./piezas";
import { TablaReparto } from "./Reparto";

/** Una carga que se aleja más de esto de lo previsto casi siempre es un peso mal escrito. */
const DIFERENCIA_RARA = 0.2;

function Cuantos({ receta: r, mezcla, fecha, veCostos, onHecho, onCerrar }: {
  receta: RecetaPorPreparar;
  mezcla: Mezcla | undefined;
  fecha: string;
  veCostos: boolean;
  onHecho: (mensaje: string) => void;
  onCerrar: () => void;
}) {
  const envio = useEnvio(onHecho);
  const [texto, setTexto] = useState(kilos(r.sinCargas));
  const kg = leerKilos(texto);
  const error = errorKg(kg, r.sinCargas);
  const cargas = error || kg === null ? [] : dividirEnCargas(kg);
  const guardar = () => {
    if (error) return envio.setError(error);
    envio.enviar(() => materialesApi.crearOrdenes(fecha, [{ mezcla: r.mezcla, kg: String(kg) }]), "");
  };
  return (
    <form className="mat-formulario" onSubmit={alEnviar(guardar)}>
      <h3>¿Cuántos kg preparas?</h3>
      <CampoKg label="Kg de mezcla" foco valor={texto} onChange={v => { setTexto(v); envio.setError(""); }} />
      {cargas.length > 0 && <p className="reg-nota">Se hace en {describirCargas(cargas)}.</p>}
      {mezcla && cargas.length > 0 && (
        <details className="reg-mas">
          <summary>Ver cuánto va de cada material</summary>
          <TablaReparto filas={mezcla.componentes} cargas={cargas.map((c, i) => ({ titulo: `Carga ${i + 1}`, kg: c }))} veCostos={veCostos} />
        </details>
      )}
      <Falla texto={envio.error} />
      <Botones texto="Empezar" ocupado={envio.ocupado} onCerrar={onCerrar} />
    </form>
  );
}

function Pesar({ actual, total, faltan, onHecho, onCerrar, onAnular }: {
  actual: CargaReceta;
  total: number;
  /** Cargas sin terminar, contando esta. */
  faltan: number;
  onHecho: (mensaje: string, sigue: boolean) => void;
  onCerrar: () => void;
  onAnular: () => void;
}) {
  const { orden, carga, posicion } = actual;
  const otra = faltan > 1;
  const envio = useEnvio(mensaje => onHecho(mensaje, otra));
  const marcar = useEnvio(() => undefined);
  /** Lo que se acaba de tocar, mientras se guarda. */
  const [tocados, setTocados] = useState<Record<number, boolean>>({});
  const [texto, setTexto] = useState("");
  const [nota, setNota] = useState("");
  const listo = (id: number) => tocados[id] ?? carga.alistados.includes(id);
  const previsto = num(carga.kg_previstos);
  const kg = leerKilos(texto);

  const tocar = (id: number, valor: boolean) => {
    envio.setError("");
    setTocados(t => ({ ...t, [id]: valor }));
    marcar.enviar(() => materialesApi.alistar(carga.id, id, valor).catch(e => {
      setTocados(t => ({ ...t, [id]: !valor }));
      throw e;
    }), "");
  };
  const guardar = () => {
    const sinMarcar = orden.materiales.filter(m => !listo(m.id));
    if (sinMarcar.length) return envio.setError(`Falta marcar ${lista(sinMarcar.map(m => m.nombre))}.`);
    if (!kg) return envio.setError("Escribe cuánto pesó.");
    if (kg > CAPACIDAD_KG) return envio.setError(`Lo máximo por carga es ${CAPACIDAD_KG} kg.`);
    envio.enviar(
      () => materialesApi.finalizar(carga.id, String(kg), nota.trim()),
      // Sin decir el número de la siguiente: al completarse una orden, las cargas que quedan se vuelven a numerar.
      otra ? `Carga guardada. ${faltan === 2 ? "Falta 1 más" : `Faltan ${faltan - 1} más`}.` : `Terminaste ${orden.mezcla.nombre_completo}. Ya se puede entregar.`,
    );
  };
  const diferencia = kg && kg <= CAPACIDAD_KG ? kg - previsto : 0;
  const rara = Math.abs(diferencia) > previsto * DIFERENCIA_RARA;
  return (
    <form className="mat-formulario" onSubmit={alEnviar(guardar)}>
      <h3>Carga {posicion} de {total}: {kilos(previsto)} kg</h3>
      <p className="reg-nota">Marca cada material cuando lo eches.</p>
      <div className="mat-materiales">
        {orden.materiales.map((m, i) => (
          <label key={m.id} className={`mat-material${listo(m.id) ? " listo" : ""}`}>
            <input type="checkbox" checked={listo(m.id)} disabled={envio.ocupado} onChange={e => tocar(m.id, e.target.checked)} />
            <span>{m.nombre}{m.color && <small>{m.color}</small>}</span>
            <b>{kilos(carga.kg_materiales[i])} kg</b>
          </label>
        ))}
      </div>
      <CampoKg label="¿Cuánto pesó en total?" valor={texto} onChange={v => { setTexto(v); envio.setError(""); }} />
      <p className={rara ? "mat-corto" : "reg-nota"} role={rara ? "note" : undefined}>
        {rara
          ? `Lo previsto era ${kilos(previsto)} kg y escribiste ${kilos(kg ?? 0)}. Revisa el peso antes de guardar.`
          : Math.abs(diferencia) >= 0.001
          ? `Son ${kilos(Math.abs(diferencia))} kg ${diferencia > 0 ? "más" : "menos"} de lo previsto. Se guarda así.`
          : `Lo previsto es ${kilos(previsto)} kg. Lo máximo por carga es ${CAPACIDAD_KG} kg.`}
      </p>
      <Nota valor={nota} onChange={setNota} />
      <Falla texto={envio.error || marcar.error} />
      <Botones texto={otra ? "Listo, siguiente carga" : "Terminar esta mezcla"} ocupado={envio.ocupado || marcar.ocupado} onCerrar={onCerrar} cerrar="Seguir después" />
      <button type="button" className="reg-enlace mat-izq" onClick={onAnular}>No preparar lo que falta</button>
    </form>
  );
}

function Anular({ receta: r, onHecho, onCerrar }: { receta: RecetaPorPreparar; onHecho: (mensaje: string) => void; onCerrar: () => void }) {
  const envio = useEnvio(onHecho);
  const ordenes = [...new Set(r.cargas.filter(c => c.carga.estado === "pendiente").map(c => c.orden.id))];
  return (
    <PedirPorQue titulo="No preparar las cargas que faltan" nota="Lo que ya preparaste se queda." opciones={["Cambió el plan", "Falta materia prima"]} boton="Quitar las que faltan" envio={envio} onCerrar={onCerrar}
      onEnviar={motivo => envio.enviar(async () => { for (const id of ordenes) await materialesApi.anularOrden(id, motivo); }, `Se quitaron las cargas que faltaban de ${r.nombre}.`)} />
  );
}

export function PorPreparar({ recetas, mezclas, fecha, gestiona, veCostos, abierto, onAbrir, onHecho }: {
  recetas: RecetaPorPreparar[];
  mezclas: Mezcla[];
  /** Último día que se prepara. */
  fecha: string;
  gestiona: boolean;
  veCostos: boolean;
  abierto: Abierto | null;
  onAbrir: (abierto: Abierto | null) => void;
  /** Con `abrir`, sigue en ese formulario. */
  onHecho: (mensaje: string, abrir?: Abierto) => void;
}) {
  if (!recetas.length) return <p className="pid-empty">No falta preparar ninguna mezcla.</p>;
  return recetas.map(r => {
    const id = String(r.mezcla);
    const tipo = abierto?.id === id ? abierto.tipo : null;
    const cerrar = () => onAbrir(null);
    const pesar: Abierto = { tipo: "carga", id };
    const empezada = r.cargas.some(c => c.carga.estado === "finalizada" || c.carga.alistados.length > 0);
    const enFormulario = tipo === "preparar" || tipo === "carga" || tipo === "anular";
    return (
      <article key={id} className={`pid-card reg-tarjeta mat-tarjeta${enFormulario ? " sel" : ""}`} aria-label={r.nombre}>
        <div className="dia-fila">
          <div><b className="mat-nombre">{r.nombre}</b></div>
          <span className={`pid-badge ${empezada ? "en_curso" : "pendiente"}`}>{empezada ? "Preparando" : "Por empezar"}</span>
        </div>
        <span className="mat-detalle">{paraTexto(r)}</span>
        {r.siguiente && (
          <div className="mat-cargas">
            {r.cargas.map(c => (
              <span key={c.carga.id} className={c.carga.estado === "finalizada" ? "lista" : c === r.siguiente ? "sigue" : ""}>
                Carga {c.posicion} · {c.carga.estado === "finalizada" ? `${kilos(c.carga.kg_reales ?? 0)} kg lista` : `${kilos(c.carga.kg_previstos)} kg`}
              </span>
            ))}
          </div>
        )}
        {r.cortos.length > 0 && (
          <p className="mat-corto" role="note">
            No alcanza: {lista(r.cortos.map(c => `${c.nombre} (hay ${kilos(c.hay)} kg y faltan ${kilos(c.falta)})`))}. Puedes preparar igual y anotar la entrada después.
          </p>
        )}
        {gestiona && !enFormulario && (
          <div className="mat-enlaces">
            <button type="button" className="reg-boton verde mat-boton" aria-label={`${botonReceta(r)} de ${r.nombre}`} onClick={() => onAbrir(abrirReceta(r))}>{botonReceta(r)}</button>
            {r.siguiente && r.sinCargas > 0 && <button type="button" className="reg-enlace" onClick={() => onAbrir({ tipo: "preparar", id })}>Añadir {kilos(r.sinCargas)} kg que faltan</button>}
          </div>
        )}
        {gestiona && tipo === "preparar" && r.sinCargas > 0 && (
          <Cuantos receta={r} mezcla={mezclas.find(m => m.id === r.mezcla)} fecha={fecha} veCostos={veCostos} onCerrar={cerrar} onHecho={mensaje => onHecho(mensaje, pesar)} />
        )}
        {gestiona && tipo === "carga" && r.siguiente && (
          <Pesar key={r.siguiente.carga.id} actual={r.siguiente} total={r.cargas.length} faltan={r.cargas.filter(c => c.carga.estado === "pendiente").length} onCerrar={cerrar} onAnular={() => onAbrir({ tipo: "anular", id })}
            onHecho={(mensaje, sigue) => onHecho(mensaje, sigue ? pesar : undefined)} />
        )}
        {gestiona && tipo === "anular" && <Anular receta={r} onHecho={onHecho} onCerrar={cerrar} />}
      </article>
    );
  });
}
