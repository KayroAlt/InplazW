/** Ventanas de una entrega: emitirla, confirmar lo recibido o devolverla. */
import { useState, type FormEvent } from "react";

import { useAccionEjecucion } from "../ejecucion/ejecucion.hooks";
import { leerCantidad } from "../ejecucion/ejecucion.model";
import type { Respuesta } from "../ejecucion/ejecucion.types";
import { Aviso, Campo } from "../materiales/partes";
import { Ventana } from "../programacion/components/Reportes";
import { fmt, num } from "../programacion/programacion.model";
import "../materiales/materiales.css";
import { wipApi } from "./wip.api";
import type { Entrega, Listo } from "./wip.types";

const kg = (n: number | string) => `${fmt(n, 2)} kg`;
const editable = (n: string) => String(num(n)).replace(".", ",");

interface Cierre {
  onCerrar: () => void;
  onHecho: (mensaje: string) => void;
}

function useEnvio({ onCerrar, onHecho }: Cierre) {
  const accion = useAccionEjecucion();
  const enviar = (fn: () => Promise<Respuesta>) =>
    accion.mutate(fn, { onSuccess: r => { onHecho(r.mensaje); onCerrar(); } });
  return { accion, enviar };
}

export function VentanaEntregar({ listo, ...cierre }: { listo: Listo } & Cierre) {
  const { accion, enviar } = useEnvio(cierre);
  const maximo = num(listo.kg);
  const [cantidad, setCantidad] = useState(editable(listo.kg));
  const [calidad, setCalidad] = useState("");
  const [observaciones, setObservaciones] = useState("");
  const valor = leerCantidad(cantidad);
  const excede = valor !== null && valor > maximo;
  const falta = valor === null || excede || (listo.requiere_visto_bueno && !calidad.trim());

  const alEnviar = (e: FormEvent) => {
    e.preventDefault();
    enviar(() => wipApi.entregar({
      operacion: listo.operacion, kg: valor!.toFixed(2), calidad_por: calidad.trim(), observaciones: observaciones.trim(),
    }));
  };

  return (
    <Ventana abierta onCerrar={cierre.onCerrar} titulo={`Entregar ${listo.orden_produccion.numero}`} subtitulo={`${listo.origen} → ${listo.destino} · ${kg(listo.kg)} listos`}>
      <form className="mat-form" onSubmit={alEnviar}>
        <Aviso error={accion.error} />
        <Campo label="Kg por entregar"><input className="pid-input" inputMode="decimal" value={cantidad} onChange={e => setCantidad(e.target.value)} /></Campo>
        {excede && <p className="eje-error" role="alert">Máximo: {kg(listo.kg)}.</p>}
        {listo.requiere_visto_bueno
          ? <Campo label="Visto bueno de Calidad (nombre)"><input className="pid-input" maxLength={150} value={calidad} onChange={e => setCalidad(e.target.value)} /></Campo>
          : <p>La calidad final de {listo.origen} ya está aprobada.</p>}
        <Campo label="Observaciones (opcional)"><input className="pid-input" maxLength={255} value={observaciones} onChange={e => setObservaciones(e.target.value)} /></Campo>
        <p>Quedan en tránsito hasta que {listo.destino} los confirme.</p>
        <button type="submit" className="pid-btn blue" disabled={falta || accion.isPending}>Confirmar entrega</button>
      </form>
    </Ventana>
  );
}

export function VentanaRecibir({ entrega, ...cierre }: { entrega: Entrega } & Cierre) {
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
    <Ventana abierta onCerrar={cierre.onCerrar} titulo={`Recibir ${entrega.numero}`} subtitulo={`${entrega.orden_produccion.numero} · ${entrega.origen} → ${entrega.destino} · ${kg(entrega.kg)} entregados`}>
      <form className="mat-form" onSubmit={alEnviar}>
        <Aviso error={accion.error} />
        <Campo label="Kg recibidos"><input className="pid-input" inputMode="decimal" value={cantidad} onChange={e => setCantidad(e.target.value)} /></Campo>
        {excede && <p className="eje-error" role="alert">Se entregaron {kg(entrega.kg)}. Si llegó de más, devuelve la entrega para que la corrijan.</p>}
        {menos && (
          <Campo label={`Motivo de la diferencia (${kg(enviados - valor)} menos)`}>
            <input className="pid-input" maxLength={255} value={motivo} onChange={e => setMotivo(e.target.value)} />
          </Campo>
        )}
        <button type="submit" className="pid-btn blue" disabled={valor === null || excede || (menos && !motivo.trim()) || accion.isPending}>Confirmar recepción</button>
      </form>
    </Ventana>
  );
}

export function VentanaDevolver({ entrega, ...cierre }: { entrega: Entrega } & Cierre) {
  const { accion, enviar } = useEnvio(cierre);
  const [motivo, setMotivo] = useState("");

  return (
    <Ventana abierta onCerrar={cierre.onCerrar} titulo={`Devolver ${entrega.numero}`} subtitulo={`${entrega.orden_produccion.numero} · ${entrega.origen} → ${entrega.destino}`}>
      <form className="mat-form" onSubmit={e => { e.preventDefault(); enviar(() => wipApi.devolver(entrega.id, motivo.trim())); }}>
        <Aviso error={accion.error} />
        <p>Los {kg(entrega.kg)} vuelven a {entrega.origen} y quedan otra vez listos para entregar.</p>
        <Campo label="Motivo"><input className="pid-input" maxLength={255} value={motivo} onChange={e => setMotivo(e.target.value)} /></Campo>
        <button type="submit" className="pid-btn danger" disabled={!motivo.trim() || accion.isPending}>Confirmar devolución</button>
      </form>
    </Ventana>
  );
}
