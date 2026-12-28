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
import { wipApi } from "./wip.api";
import type { Entrega, Listo, ListoArea } from "./wip.types";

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

const claveDe = (l: Listo) => `${l.operacion}-${l.area_origen ?? ""}-${l.sin_procesar ? "s" : ""}`;

export function FormEntregar({ listo, ...cierre }: { listo: Listo } & Cierre) {
  const { accion, enviar } = useEnvio(cierre);
  const maximo = listo.kg === null ? null : num(listo.kg);
  const [cantidad, setCantidad] = useState(listo.kg === null ? "" : editable(listo.kg));
  const [merma, setMerma] = useState("");
  const [calidad, setCalidad] = useState("");
  const [observaciones, setObservaciones] = useState("");
  const [motivo, setMotivo] = useState("");
  /** Vacío: lo que sigue en la ruta. */
  const [area, setArea] = useState("");
  const destinos = listo.destinos ?? [];
  const otra = destinos.find(d => String(d.id) === area);
  const destino = otra?.nombre ?? listo.destino;
  const dePaso = listo.area_origen != null;
  const valor = leerCantidad(cantidad);
  const kgMerma = merma.trim() ? leerCantidad(merma) : 0;
  const total = valor === null || kgMerma === null ? null : Math.round((valor + kgMerma) * 100) / 100;
  const excede = total !== null && maximo !== null && total > maximo;
  // Calidad libera lo que avanza en la ruta; moverlo a otra área solo pide el motivo.
  const pideCalidad = !otra && listo.requiere_visto_bueno;
  const falta = total === null || excede || !destino || (pideCalidad && !calidad.trim()) || (otra && !motivo.trim());

  const alEnviar = (e: FormEvent) => {
    e.preventDefault();
    enviar(() => wipApi.entregar({
      operacion: listo.operacion, kg: valor!.toFixed(2), calidad_por: pideCalidad ? calidad.trim() : "", observaciones: observaciones.trim(),
      ...(otra && { destino: otra.id, motivo: motivo.trim() }),
      ...(listo.area_origen != null && { area_origen: listo.area_origen }),
      ...(listo.sin_procesar && { sin_procesar: true }),
      ...(kgMerma && { kg_merma: kgMerma.toFixed(2) }),
    }));
  };

  return (
    <form className="mat-form" onSubmit={alEnviar}>
      <Aviso error={accion.error} />
      {destinos.length > 0 && (
        <Campo label="Área de destino">
          <select className="pid-select" value={area} onChange={e => setArea(e.target.value)}>
            <option value="" disabled={!listo.destino}>{listo.destino ? `${listo.destino} (sigue en la ruta)` : "Elegir área…"}</option>
            {destinos.map(d => <option key={d.id} value={d.id}>{d.nombre} (fuera de la ruta)</option>)}
          </select>
        </Campo>
      )}
      {otra && <Campo label={`Por qué va a ${otra.nombre}`}><input className="pid-input" maxLength={255} placeholder="Ej.: bobina mal enrollada" value={motivo} onChange={e => setMotivo(e.target.value)} /></Campo>}
      <Campo label="Kg por entregar"><input className="pid-input" inputMode="decimal" value={cantidad} onChange={e => setCantidad(e.target.value)} /></Campo>
      {dePaso && <Campo label={`Merma en ${listo.origen}, en kg (opcional)`}><input className="pid-input" inputMode="decimal" value={merma} onChange={e => setMerma(e.target.value)} /></Campo>}
      {listo.kg === null && <p>El producto no tiene peso por unidad: escribe los kg que marque la balanza.</p>}
      {excede && <p className="eje-error" role="alert">Máximo: {kg(maximo)}{kgMerma ? ", contando la merma" : ""}.</p>}
      {!excede && total !== null && maximo !== null && total < maximo && <p>Quedan {kg(maximo - total)} para otra entrega.</p>}
      {pideCalidad && <Campo label="Visto bueno de Calidad (nombre)"><input className="pid-input" maxLength={150} value={calidad} onChange={e => setCalidad(e.target.value)} /></Campo>}
      {!otra && !listo.requiere_visto_bueno && !listo.sin_procesar && destino && !dePaso && <p>La calidad final de {listo.origen} ya está aprobada.</p>}
      <Campo label="Observaciones (opcional)"><input className="pid-input" maxLength={255} value={observaciones} onChange={e => setObservaciones(e.target.value)} /></Campo>
      {destino && <p>Quedan en tránsito hasta que {destino} los confirme.</p>}
      <button type="submit" className="pid-btn blue" disabled={Boolean(falta) || accion.isPending}>Confirmar entrega</button>
    </form>
  );
}

export function VentanaEntregar({ listo, ...cierre }: { listo: Listo } & Cierre) {
  const ruta = listo.destino ? `${listo.origen} → ${listo.destino}` : listo.origen;
  return (
    <Ventana abierta onCerrar={cierre.onCerrar} titulo={`Entregar ${listo.orden_produccion.numero}`} subtitulo={`${ruta} · ${listo.kg === null ? "se pesa al entregar" : `${kg(listo.kg)} listos`}`}>
      <FormEntregar listo={listo} {...cierre} />
    </Ventana>
  );
}

/** Mueve a otra área lo que la ruta no pide mover: producto terminado o material sin trabajar. */
export function VentanaMover({ otros, ...cierre }: { otros: ListoArea[] } & Cierre) {
  const [clave, setClave] = useState("");
  const elegido = otros.find(l => claveDe(l) === clave);
  return (
    <Ventana abierta onCerrar={cierre.onCerrar} titulo="Mover material a otra área" subtitulo="Para un caso fuera de la ruta, como refilar una bobina mal enrollada">
      <div className="mat-form">
        <Campo label="Material">
          <select className="pid-select" value={clave} onChange={e => setClave(e.target.value)}>
            <option value="" disabled>Elegir material…</option>
            {otros.map(l => <option key={claveDe(l)} value={claveDe(l)}>{l.orden_produccion.numero} · {l.origen} · {l.sin_procesar ? "sin trabajar" : "terminado"} · {kg(l.kg ?? 0)}</option>)}
          </select>
        </Campo>
      </div>
      {elegido && <div className="mat-bloque"><FormEntregar key={clave} listo={elegido} {...cierre} /></div>}
    </Ventana>
  );
}

export function VentanaMerma({ listo, ...cierre }: { listo: Listo } & Cierre) {
  const { accion, enviar } = useEnvio(cierre);
  const [cantidad, setCantidad] = useState("");
  const [motivo, setMotivo] = useState("");
  const valor = leerCantidad(cantidad);
  const excede = valor !== null && valor > num(listo.kg);

  const alEnviar = (e: FormEvent) => {
    e.preventDefault();
    enviar(() => wipApi.mermaDePaso({
      operacion: listo.operacion, area_origen: listo.area_origen!, sin_procesar: Boolean(listo.sin_procesar), kg: valor!.toFixed(2), motivo: motivo.trim(),
    }));
  };

  return (
    <Ventana abierta onCerrar={cierre.onCerrar} titulo={`Merma de ${listo.orden_produccion.numero} en ${listo.origen}`} subtitulo={`${kg(listo.kg ?? 0)} en el área`}>
      <form className="mat-form" onSubmit={alEnviar}>
        <Aviso error={accion.error} />
        <Campo label="Kg de merma"><input className="pid-input" inputMode="decimal" value={cantidad} onChange={e => setCantidad(e.target.value)} /></Campo>
        {excede && <p className="eje-error" role="alert">Máximo: {kg(listo.kg ?? 0)}.</p>}
        <Campo label="Motivo"><input className="pid-input" maxLength={255} value={motivo} onChange={e => setMotivo(e.target.value)} /></Campo>
        <p>Se dan de baja y no se pueden recuperar.</p>
        <button type="submit" className="pid-btn danger" disabled={valor === null || excede || !motivo.trim() || accion.isPending}>Registrar merma</button>
      </form>
    </Ventana>
  );
}

export function FormRecibir({ entrega, ...cierre }: { entrega: Entrega } & Cierre) {
  const { accion, enviar } = useEnvio(cierre);
  const enviados = num(entrega.kg);
  const [cantidad, setCantidad] = useState(editable(entrega.kg));
  const [motivo, setMotivo] = useState("");
  const valor = leerCantidad(cantidad);
  const excede = valor !== null && valor > enviados;
  const menos = valor !== null && valor < enviados;

  const alEnviar = (e: FormEvent) => {
    e.preventDefault();
    enviar(() => wipApi.recibir(entrega.id, valor!.toFixed(2), menos ? motivo.trim() : ""));
  };

  return (
    <form className="mat-form" onSubmit={alEnviar}>
      <Aviso error={accion.error} />
      <Campo label="Kg recibidos"><input className="pid-input" inputMode="decimal" value={cantidad} onChange={e => setCantidad(e.target.value)} /></Campo>
      {excede && <p className="eje-error" role="alert">Se entregaron {kg(entrega.kg)}. Si llegó de más, devuelve la entrega para que la corrijan.</p>}
      {menos && (
        <Campo label={`Motivo de la diferencia (${kg(enviados - valor)} menos)`}>
          <input className="pid-input" maxLength={255} value={motivo} onChange={e => setMotivo(e.target.value)} />
        </Campo>
      )}
      {menos && entrega.es_nepa && <p>El avance sube con lo recibido. La diferencia queda por aclarar.</p>}
      <button type="submit" className="pid-btn blue" disabled={valor === null || excede || (menos && !motivo.trim()) || accion.isPending}>Confirmar recepción</button>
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
