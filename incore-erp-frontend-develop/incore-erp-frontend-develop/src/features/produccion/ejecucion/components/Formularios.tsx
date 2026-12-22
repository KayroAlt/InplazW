import { useState, type FormEvent, type ReactNode } from "react";
import { Plus, X } from "lucide-react";

import { fmt } from "../../programacion/programacion.model";
import { CLASIFICACIONES_MERMA, leerCantidad } from "../ejecucion.model";
import type { Operacion, RegistroMerma, RegistroProduccion, ResultadoCalidad, Unidad } from "../ejecucion.types";

function Campo({ label, children }: { label: string; children: ReactNode }) {
  return <label className="eje-campo"><span>{label}</span>{children}</label>;
}

function SelectUnidad({ value, onChange }: { value: Unidad; onChange: (u: Unidad) => void }) {
  return (
    <select className="pid-select" value={value} onChange={e => onChange(e.target.value as Unidad)}>
      <option value="kg">kg</option>
      <option value="unidad">unidades</option>
    </select>
  );
}

/** Extrusión se registra por bobinas; el resto de etapas, por cantidad en kg o unidades. */
export function FormProduccion({ operacion, ocupado, onEnviar }: {
  operacion: Operacion;
  ocupado: boolean;
  onEnviar: (datos: RegistroProduccion) => void;
}) {
  const porBobinas = operacion.clave === "extrusion";
  const [bobinas, setBobinas] = useState([""]);
  const [cantidad, setCantidad] = useState("");
  const [unidad, setUnidad] = useState<Unidad>(operacion.unidad_sugerida);
  const [peso, setPeso] = useState("");
  const [lote, setLote] = useState("");
  const [observaciones, setObservaciones] = useState("");
  const [error, setError] = useState("");

  const total = bobinas.reduce((s, b) => s + (leerCantidad(b) ?? 0), 0);

  const enviar = (e: FormEvent) => {
    e.preventDefault();
    const comun = { codigo_lote: lote.trim(), observaciones: observaciones.trim() };
    if (porBobinas) {
      const pesos = bobinas.filter(b => b.trim()).map(leerCantidad);
      if (!pesos.length || pesos.some(p => p === null)) return setError("Escribe el peso en kg de cada bobina.");
      setError("");
      return onEnviar({ ...comun, cantidad: total.toFixed(2), unidad_medida: "kg", bobinas: pesos.map(p => ({ peso: p!.toFixed(2) })) });
    }
    const n = leerCantidad(cantidad);
    if (n === null) return setError("Escribe una cantidad mayor que 0.");
    const kg = unidad === "unidad" && peso.trim() ? leerCantidad(peso) : null;
    if (unidad === "unidad" && kg === null && (peso.trim() || operacion.requiere_peso)) {
      return setError("Escribe el peso en kg de las unidades.");
    }
    setError("");
    onEnviar({ ...comun, cantidad: n.toFixed(2), unidad_medida: unidad, ...(kg !== null ? { peso_kg: kg.toFixed(2) } : {}) });
  };

  return (
    <form className="eje-form" aria-label="Registrar producción" onSubmit={enviar}>
      {porBobinas ? (
        <div className="eje-bobinas">
          {bobinas.map((b, i) => (
            <span key={i}>
              <Campo label={`Bobina ${i + 1} (kg)`}>
                <input className="pid-input" inputMode="decimal" value={b} onChange={e => setBobinas(bobinas.map((x, j) => (j === i ? e.target.value : x)))} />
              </Campo>
              {bobinas.length > 1 && (
                <button type="button" className="prg-icon-btn" aria-label={`Quitar bobina ${i + 1}`} onClick={() => setBobinas(bobinas.filter((_, j) => j !== i))}><X /></button>
              )}
            </span>
          ))}
          <button type="button" className="pid-btn mini" onClick={() => setBobinas([...bobinas, ""])}><Plus /> Bobina</button>
          <b>Total: {fmt(total, 2)} kg</b>
        </div>
      ) : (
        <div className="eje-campos">
          <Campo label="Cantidad"><input className="pid-input" inputMode="decimal" value={cantidad} onChange={e => setCantidad(e.target.value)} /></Campo>
          <Campo label="Unidad"><SelectUnidad value={unidad} onChange={setUnidad} /></Campo>
          {unidad === "unidad" && (
            <Campo label={operacion.requiere_peso ? "Peso (kg)" : "Peso (kg, opcional)"}>
              <input className="pid-input" inputMode="decimal" value={peso} onChange={e => setPeso(e.target.value)} />
            </Campo>
          )}
        </div>
      )}
      <div className="eje-campos">
        <Campo label="Lote (vacío = automático)"><input className="pid-input" maxLength={46} value={lote} onChange={e => setLote(e.target.value)} /></Campo>
        <Campo label="Observaciones"><input className="pid-input" value={observaciones} onChange={e => setObservaciones(e.target.value)} /></Campo>
      </div>
      {error && <p className="eje-error" role="alert">{error}</p>}
      <button type="submit" className="pid-btn blue" disabled={ocupado}>Guardar producción</button>
    </form>
  );
}

export function FormMerma({ ocupado, onEnviar }: { ocupado: boolean; onEnviar: (datos: RegistroMerma) => void }) {
  const [cantidad, setCantidad] = useState("");
  const [unidad, setUnidad] = useState<Unidad>("kg");
  const [clasificacion, setClasificacion] = useState<string>("merma_normal");
  const [observaciones, setObservaciones] = useState("");
  const [error, setError] = useState("");

  const enviar = (e: FormEvent) => {
    e.preventDefault();
    const n = leerCantidad(cantidad);
    if (n === null) return setError("Escribe una cantidad mayor que 0.");
    setError("");
    onEnviar({ cantidad: n.toFixed(2), unidad_medida: unidad, clasificacion, observaciones: observaciones.trim() });
  };

  return (
    <form className="eje-form" aria-label="Registrar merma" onSubmit={enviar}>
      <div className="eje-campos">
        <Campo label="Cantidad"><input className="pid-input" inputMode="decimal" value={cantidad} onChange={e => setCantidad(e.target.value)} /></Campo>
        <Campo label="Unidad"><SelectUnidad value={unidad} onChange={setUnidad} /></Campo>
        <Campo label="Clasificación">
          <select className="pid-select" value={clasificacion} onChange={e => setClasificacion(e.target.value)}>
            {CLASIFICACIONES_MERMA.map(([valor, label]) => <option key={valor} value={valor}>{label}</option>)}
          </select>
        </Campo>
        <Campo label="Observaciones"><input className="pid-input" value={observaciones} onChange={e => setObservaciones(e.target.value)} /></Campo>
      </div>
      {error && <p className="eje-error" role="alert">{error}</p>}
      <button type="submit" className="pid-btn blue" disabled={ocupado}>Guardar merma</button>
    </form>
  );
}

export function FormFinalizar({ etapa, pendienteKg, incompleta, ocupado, onEnviar }: {
  etapa: string;
  pendienteKg: number;
  incompleta: boolean;
  ocupado: boolean;
  onEnviar: (motivo: string) => void;
}) {
  const [motivo, setMotivo] = useState("");
  const [error, setError] = useState("");

  const enviar = (e: FormEvent) => {
    e.preventDefault();
    if (incompleta && !motivo.trim()) return setError("Indica por qué termina con menos del objetivo.");
    setError("");
    onEnviar(motivo.trim());
  };

  return (
    <form className="eje-form" aria-label="Finalizar etapa" onSubmit={enviar}>
      <p>
        {pendienteKg > 0 && <b>Faltan {fmt(pendienteKg)} kg para el objetivo. </b>}
        Al finalizar no se podrá registrar más producción en {etapa}.
      </p>
      {incompleta && (
        <div className="eje-campos">
          <Campo label="Motivo"><input className="pid-input" maxLength={1000} value={motivo} onChange={e => setMotivo(e.target.value)} /></Campo>
        </div>
      )}
      {error && <p className="eje-error" role="alert">{error}</p>}
      <button type="submit" className="pid-btn blue" disabled={ocupado}>Confirmar y finalizar</button>
    </form>
  );
}

export function FormCalidad({ ocupado, onEnviar }: {
  ocupado: boolean;
  onEnviar: (datos: { resultado: ResultadoCalidad; observaciones: string }) => void;
}) {
  const [resultado, setResultado] = useState<ResultadoCalidad>("aprobado");
  const [observaciones, setObservaciones] = useState("");
  const [error, setError] = useState("");

  const enviar = (e: FormEvent) => {
    e.preventDefault();
    if (resultado !== "aprobado" && !observaciones.trim()) return setError("Indica el motivo si no se aprueba.");
    setError("");
    onEnviar({ resultado, observaciones: observaciones.trim() });
  };

  return (
    <form className="eje-form" aria-label="Registrar calidad final" onSubmit={enviar}>
      <div className="eje-campos">
        <Campo label="Calidad final">
          <select className="pid-select" value={resultado} onChange={e => setResultado(e.target.value as ResultadoCalidad)}>
            <option value="aprobado">Aprobada</option>
            <option value="observado">Observada</option>
            <option value="rechazado">Rechazada</option>
          </select>
        </Campo>
        <Campo label="Observaciones"><input className="pid-input" value={observaciones} onChange={e => setObservaciones(e.target.value)} /></Campo>
      </div>
      {error && <p className="eje-error" role="alert">{error}</p>}
      <button type="submit" className="pid-btn blue" disabled={ocupado}>Registrar calidad</button>
    </form>
  );
}

export function FormReabrir({ etapa, ocupado, onEnviar }: { etapa: string; ocupado: boolean; onEnviar: (motivo: string) => void }) {
  const [motivo, setMotivo] = useState("");
  const [error, setError] = useState("");

  const enviar = (e: FormEvent) => {
    e.preventDefault();
    if (!motivo.trim()) return setError("Indica qué se debe corregir.");
    setError("");
    onEnviar(motivo.trim());
  };

  return (
    <form className="eje-form" aria-label="Reabrir etapa" onSubmit={enviar}>
      <p>{etapa} vuelve a producción y conserva lo ya registrado. Al terminar necesita otra calidad final.</p>
      <div className="eje-campos">
        <Campo label="Motivo"><input className="pid-input" maxLength={1000} value={motivo} onChange={e => setMotivo(e.target.value)} /></Campo>
      </div>
      {error && <p className="eje-error" role="alert">{error}</p>}
      <button type="submit" className="pid-btn blue" disabled={ocupado}>Reabrir etapa</button>
    </form>
  );
}
