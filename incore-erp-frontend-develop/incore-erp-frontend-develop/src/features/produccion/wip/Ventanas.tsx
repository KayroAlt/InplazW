/** Ventanas de una entrega, entre áreas o a Almacenes: emitirla, recibirla, devolverla o aclarar lo que faltó. */
import { useState, type FormEvent } from "react";

import { useAccionEjecucion } from "../ejecucion/ejecucion.hooks";
import { leerCantidad } from "../ejecucion/ejecucion.model";
import type { Respuesta } from "../ejecucion/ejecucion.types";
import { Aviso, Campo } from "../materiales/partes";
import { Ventana } from "../programacion/components/Reportes";
import { fmt, num } from "../programacion/programacion.model";
import "../materiales/materiales.css";
import "./wip.css";
import { ElegirBobinas } from "./Bobinas";
import { useEleccion } from "./eleccion";
import { useEntregas, wipApi } from "./wip.api";
import { leerBultos, sumaBobinas, textoBobinas } from "./wip.model";
import type { Bobina, Entrega, Listo } from "./wip.types";

const kg = (n: number | string) => `${fmt(n, 2)} kg`;
const editable = (n: string) => String(num(n)).replace(".", ",");

interface Cierre {
  onCerrar: () => void;
  onHecho: (mensaje: string) => void;
}

function useEnvio({ onCerrar, onHecho }: Cierre) {
  const accion = useAccionEjecucion();
  // mutateAsync avisa aunque el formulario ya no esté: al refrescar los datos puede haber desaparecido.
  const enviar = (fn: () => Promise<Respuesta>) => {
    accion.mutateAsync(fn).then(r => { onHecho(r.mensaje); onCerrar(); }, () => { /* lo muestra accion.error */ });
  };
  return { accion, enviar };
}

/** Entre áreas se eligen las bobinas anotadas; a Almacenes, o si no hay, se entrega por kilos. */
export function FormEntregar({ listo, ...cierre }: { listo: Listo } & Cierre) {
  const entreAreas = listo.destino !== "Almacenes";
  const q = useEntregas(entreAreas);
  const [porKilos, setPorKilos] = useState(false);
  if (entreAreas && q.isLoading) return <p className="reg-nota">Buscando las bobinas…</p>;
  const bobinas = (entreAreas && q.data?.listos.find(l => l.operacion === listo.operacion && l.area_origen == null && !l.sin_procesar)?.bobinas) || [];
  const sueltos = Math.round((num(listo.kg) - sumaBobinas(bobinas)) * 100) / 100;
  if (!bobinas.length) return <PorKilos listo={listo} {...cierre} />;
  return (
    <>
      {porKilos
        ? <PorKilos listo={{ ...listo, kg: sueltos.toFixed(2) }} {...cierre} />
        : <PorBobinas key={bobinas.map(b => b.id).join()} listo={listo} bobinas={bobinas} {...cierre} />}
      {(sueltos > 0 || porKilos) && <button type="button" className="reg-enlace" onClick={() => setPorKilos(!porKilos)}>{porKilos ? "Elegir bobinas" : `Entregar los ${kg(sueltos)} que no tienen bobina anotada`}</button>}
    </>
  );
}

function PorBobinas({ listo, bobinas, ...cierre }: { listo: Listo; bobinas: Bobina[] } & Cierre) {
  const { accion, enviar } = useEnvio(cierre);
  const eleccion = useEleccion(bobinas);
  const { elegidas, resto } = eleccion;
  const [calidad, setCalidad] = useState("");
  const [observaciones, setObservaciones] = useState("");
  const alEnviar = (e: FormEvent) => {
    e.preventDefault();
    enviar(() => wipApi.entregar({
      operacion: listo.operacion, kg: eleccion.kg.toFixed(2), calidad_por: listo.requiere_visto_bueno ? calidad.trim() : "", observaciones: observaciones.trim(),
      bultos: elegidas.length, bobinas: elegidas.map(b => b.id),
    }));
  };
  return (
    <form className="mat-form" onSubmit={alEnviar}>
      <Aviso error={accion.error} />
      <ElegirBobinas eleccion={eleccion} pregunta="¿Qué bobinas pasan?" origen={listo.origen} />
      {resto.length > 0 && <p>{resto.length > 1 ? "Se quedan" : "Se queda"} en {listo.origen}: {textoBobinas(resto, listo.origen).toLowerCase()}, {kg(sumaBobinas(resto))}.</p>}
      <DatosDeEntrega listo={listo} calidad={calidad} setCalidad={setCalidad} observaciones={observaciones} setObservaciones={setObservaciones} />
      <button type="submit" className="pid-btn blue" disabled={!elegidas.length || (listo.requiere_visto_bueno && !calidad.trim()) || accion.isPending}>Confirmar entrega</button>
    </form>
  );
}

function DatosDeEntrega({ listo, calidad, setCalidad, observaciones, setObservaciones }: {
  listo: Listo; calidad: string; setCalidad: (v: string) => void; observaciones: string; setObservaciones: (v: string) => void;
}) {
  return (
    <>
      {listo.requiere_visto_bueno
        ? <Campo label="Visto bueno de Calidad (nombre)"><input className="pid-input" maxLength={150} value={calidad} onChange={e => setCalidad(e.target.value)} /></Campo>
        : <p>La calidad final de {listo.origen} ya está aprobada.</p>}
      <Campo label="Observaciones (opcional)"><input className="pid-input" maxLength={255} value={observaciones} onChange={e => setObservaciones(e.target.value)} /></Campo>
      <p>Quedan en tránsito hasta que {listo.destino} los confirme.</p>
    </>
  );
}

function PorKilos({ listo, ...cierre }: { listo: Listo } & Cierre) {
  const { accion, enviar } = useEnvio(cierre);
  const maximo = listo.kg === null ? null : num(listo.kg);
  const [cantidad, setCantidad] = useState(listo.kg === null ? "" : editable(listo.kg));
  const [bultos, setBultos] = useState("");
  const [calidad, setCalidad] = useState("");
  const [observaciones, setObservaciones] = useState("");
  const valor = leerCantidad(cantidad);
  const cuantos = bultos.trim() ? leerBultos(bultos) : undefined;
  const excede = valor !== null && maximo !== null && valor > maximo;
  const falta = valor === null || excede || cuantos === null || (listo.requiere_visto_bueno && !calidad.trim());

  const alEnviar = (e: FormEvent) => {
    e.preventDefault();
    enviar(() => wipApi.entregar({
      operacion: listo.operacion, kg: valor!.toFixed(2), calidad_por: listo.requiere_visto_bueno ? calidad.trim() : "", observaciones: observaciones.trim(),
      ...(cuantos && { bultos: cuantos }),
    }));
  };

  return (
    <form className="mat-form" onSubmit={alEnviar}>
      <Aviso error={accion.error} />
      <Campo label="Kg por entregar"><input className="pid-input" inputMode="decimal" value={cantidad} onChange={e => setCantidad(e.target.value)} /></Campo>
      {listo.kg === null && <p>El producto no tiene peso por unidad: escribe los kg que marque la balanza.</p>}
      {excede && <p className="eje-error" role="alert">Máximo: {kg(maximo)}.</p>}
      {!excede && valor !== null && maximo !== null && valor < maximo && <p>Quedan {kg(maximo - valor)} para otra entrega.</p>}
      {listo.destino !== "Almacenes" && <Campo label="Cuántos rollos (opcional)"><input className="pid-input" inputMode="numeric" value={bultos} onChange={e => setBultos(e.target.value)} /></Campo>}
      {cuantos === null && <p className="eje-error" role="alert">Escribe los rollos con un número entero.</p>}
      <DatosDeEntrega listo={listo} calidad={calidad} setCalidad={setCalidad} observaciones={observaciones} setObservaciones={setObservaciones} />
      <button type="submit" className="pid-btn blue" disabled={falta || accion.isPending}>Confirmar entrega</button>
    </form>
  );
}

export function VentanaEntregar({ listo, ...cierre }: { listo: Listo } & Cierre) {
  return (
    <Ventana abierta onCerrar={cierre.onCerrar} titulo={`Entregar ${listo.orden_produccion.numero}`} subtitulo={`${listo.origen} → ${listo.destino} · ${listo.kg === null ? "se pesa al entregar" : `${kg(listo.kg)} listos`}`}>
      <FormEntregar listo={listo} {...cierre} />
    </Ventana>
  );
}

export function FormRecibir({ entrega, ...cierre }: { entrega: Entrega } & Cierre) {
  const { accion, enviar } = useEnvio(cierre);
  const enviados = num(entrega.kg);
  const eleccion = useEleccion(entrega.bobinas ?? []);
  const { elegidas, resto } = eleccion;
  const [cantidad, setCantidad] = useState(editable(entrega.kg));
  const [motivo, setMotivo] = useState("");
  const valor = leerCantidad(cantidad);
  const excede = valor !== null && valor > enviados;
  const menos = valor !== null && valor < enviados;

  const alEnviar = (e: FormEvent) => {
    e.preventDefault();
    enviar(() => wipApi.recibir(entrega.id, valor!.toFixed(2), menos ? motivo.trim() : "", resto.length ? elegidas.map(b => b.id) : undefined));
  };

  return (
    <form className="mat-form" onSubmit={alEnviar}>
      <Aviso error={accion.error} />
      {eleccion.bobinas.length > 0 && (
        <ElegirBobinas
          eleccion={eleccion} pregunta="Quita la marca a lo que no llegó" origen={entrega.origen}
          onCambio={nuevas => setCantidad(nuevas.length === eleccion.bobinas.length ? editable(entrega.kg) : editable(String(Math.min(sumaBobinas(nuevas), enviados))))}
        />
      )}
      <Campo label="Kg recibidos"><input className="pid-input" inputMode="decimal" value={cantidad} onChange={e => setCantidad(e.target.value)} /></Campo>
      {excede && <p className="eje-error" role="alert">Se entregaron {kg(entrega.kg)}. Si llegó de más, devuelve la entrega para que la corrijan.</p>}
      {menos && (
        <Campo label={`Motivo de la diferencia (${kg(enviados - valor)} menos)`}>
          <input className="pid-input" maxLength={255} value={motivo} onChange={e => setMotivo(e.target.value)} />
        </Campo>
      )}
      {menos && entrega.es_nepa && <p>El avance sube con lo recibido. La diferencia queda por aclarar.</p>}
      <button type="submit" className="pid-btn blue" disabled={valor === null || valor <= 0 || excede || (resto.length > 0 && !menos) || (menos && !motivo.trim()) || accion.isPending}>Confirmar recepción</button>
    </form>
  );
}

export function VentanaRecibir({ entrega, ...cierre }: { entrega: Entrega } & Cierre) {
  return (
    <Ventana abierta onCerrar={cierre.onCerrar} titulo={`Recibir ${entrega.numero}`} subtitulo={`${entrega.orden_produccion.numero} · ${entrega.origen} → ${entrega.destino} · ${kg(entrega.kg)} entregados`}>
      <FormRecibir entrega={entrega} {...cierre} />
    </Ventana>
  );
}

export function VentanaDevolver({ entrega, ...cierre }: { entrega: Entrega } & Cierre) {
  const { accion, enviar } = useEnvio(cierre);
  const [motivo, setMotivo] = useState("");
  const verbo = entrega.es_nepa ? "Rechazar" : "Devolver";

  return (
    <Ventana abierta onCerrar={cierre.onCerrar} titulo={`${verbo} ${entrega.numero}`} subtitulo={`${entrega.orden_produccion.numero} · ${entrega.origen} → ${entrega.destino}`}>
      <form className="mat-form" onSubmit={e => { e.preventDefault(); enviar(() => wipApi.devolver(entrega.id, motivo.trim())); }}>
        <Aviso error={accion.error} />
        <p>Los {kg(entrega.kg)} vuelven a {entrega.origen} y quedan otra vez listos para entregar.</p>
        <Campo label="Motivo"><input className="pid-input" maxLength={255} value={motivo} onChange={e => setMotivo(e.target.value)} /></Campo>
        <button type="submit" className="pid-btn danger" disabled={!motivo.trim() || accion.isPending}>Confirmar {entrega.es_nepa ? "rechazo" : "devolución"}</button>
      </form>
    </Ventana>
  );
}

/** Qué pasó con los kg que Almacenes no recibió. */
export function VentanaAclarar({ entrega, ...cierre }: { entrega: Entrega } & Cierre) {
  const { accion, enviar } = useEnvio(cierre);
  const [resultado, setResultado] = useState<"retornada" | "baja" | null>(null);
  const [nota, setNota] = useState("");
  const falta = kg(entrega.kg_diferencia ?? 0);
  const opciones = [
    ["retornada", `Están en ${entrega.origen}`, "Vuelven a quedar listos para entregar."],
    ["baja", "No van a aparecer", "Pérdida o error de peso. Se dan de baja y no cuentan en el avance."],
  ] as const;

  return (
    <Ventana abierta onCerrar={cierre.onCerrar} titulo={`Aclarar ${falta} de ${entrega.numero}`} subtitulo={`${entrega.orden_produccion.numero} · ${kg(entrega.kg)} entregados · ${kg(entrega.kg_recibidos ?? 0)} recibidos`}>
      <form className="mat-form" onSubmit={e => { e.preventDefault(); enviar(() => wipApi.aclarar(entrega.id, resultado!, nota.trim())); }}>
        <Aviso error={accion.error} />
        <p>Motivo anotado al recibir: {entrega.motivo}</p>
        <fieldset className="wip-opciones">
          <legend>¿Dónde están los {falta}?</legend>
          {opciones.map(([valor, titulo, detalle]) => (
            <label key={valor}>
              <input type="radio" name="resultado" checked={resultado === valor} onChange={() => setResultado(valor)} />
              <span><b>{titulo}</b><small>{detalle}</small></span>
            </label>
          ))}
        </fieldset>
        <Campo label="Explicación"><input className="pid-input" maxLength={255} value={nota} onChange={e => setNota(e.target.value)} /></Campo>
        <button type="submit" className="pid-btn blue" disabled={!resultado || !nota.trim() || accion.isPending}>Guardar</button>
      </form>
    </Ventana>
  );
}
