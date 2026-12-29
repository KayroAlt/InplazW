import { useState, type FormEvent, type ReactNode } from "react";

import { SePasaria } from "../../registro/KilosDeMas";
import { DESPERDICIO, TIPO_DE_AREA } from "../../registro/registro.model";
import type { AreaRegistro, Hoja } from "../../registro/registro.types";
import { fmt, num } from "../../programacion/programacion.model";
import { CLASIFICACIONES_MERMA, leerCantidad } from "../ejecucion.model";
import type { RegistroMerma, ResultadoCalidad, Unidad } from "../ejecucion.types";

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

export function FormMerma({ area, hoja, ocupado, onEnviar }: { area: AreaRegistro; hoja: Hoja; ocupado: boolean; onEnviar: (datos: RegistroMerma) => void }) {
  const [cantidad, setCantidad] = useState("");
  const [unidad, setUnidad] = useState<Unidad>("kg");
  const [clasificacion, setClasificacion] = useState<string>(TIPO_DE_AREA[area]);
  const [observaciones, setObservaciones] = useState("");
  const [error, setError] = useState("");

  const noConforme = clasificacion === "producto_no_conforme";

  const enviar = (e: FormEvent) => {
    e.preventDefault();
    const n = leerCantidad(cantidad);
    if (n === null) return setError("Escribe una cantidad mayor que 0.");
    setError("");
    onEnviar({ cantidad: n.toFixed(2), unidad_medida: unidad, clasificacion, observaciones: observaciones.trim() });
  };

  return (
    <form className="eje-form" aria-label="Registrar desperdicio" onSubmit={enviar}>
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
      {noConforme && num(hoja.totales.kg_no_conforme) > 0 && (
        <p className="reg-nota">Ya hay {fmt(hoja.totales.kg_no_conforme, 2)} kg marcados «Con defecto» en lo anotado. No los anotes otra vez aquí.</p>
      )}
      {/* Lo no conforme ya se contó al producirlo. */}
      <SePasaria hoja={hoja} sumar={unidad === "kg" && !noConforme ? leerCantidad(cantidad) ?? 0 : 0} />
      {error && <p className="eje-error" role="alert">{error}</p>}
      <button type="submit" className="pid-btn blue" disabled={ocupado}>Guardar {DESPERDICIO}</button>
    </form>
  );
}

const RESULTADOS: Array<[ResultadoCalidad, string]> = [["aprobado", "Aprobada"], ["observado", "Observada"], ["rechazado", "Rechazada"]];

export function FormCalidad({ ocupado, onEnviar }: {
  ocupado: boolean;
  onEnviar: (datos: { resultado: ResultadoCalidad; observaciones: string }) => void;
}) {
  const [resultado, setResultado] = useState<ResultadoCalidad | null>(null);
  const [observaciones, setObservaciones] = useState("");
  const [error, setError] = useState("");

  const enviar = (e: FormEvent) => {
    e.preventDefault();
    if (!resultado) return setError("Elige cómo salió.");
    if (resultado !== "aprobado" && !observaciones.trim()) return setError("Escribe qué encontraste.");
    setError("");
    onEnviar({ resultado, observaciones: observaciones.trim() });
  };

  return (
    <form className="mat-form" aria-label="Calidad final" onSubmit={enviar}>
      <div className="eje-opciones" role="group" aria-label="¿Cómo salió?">
        {RESULTADOS.map(([valor, label]) => (
          <button key={valor} type="button" className={`reg-opcion${resultado === valor ? " sel" : ""}`} aria-pressed={resultado === valor} onClick={() => { setResultado(valor); setError(""); }}>{label}</button>
        ))}
      </div>
      <Campo label={resultado && resultado !== "aprobado" ? "¿Qué encontraste?" : "Nota (opcional)"}>
        <input className="pid-input" value={observaciones} onChange={e => setObservaciones(e.target.value)} />
      </Campo>
      {error && <p className="eje-error" role="alert">{error}</p>}
      <button type="submit" className="pid-btn blue" disabled={ocupado}>Guardar revisión</button>
    </form>
  );
}

export function FormReabrir({ etapa, ocupado, onEnviar }: { etapa: string; ocupado: boolean; onEnviar: (motivo: string) => void }) {
  const [motivo, setMotivo] = useState("");
  const [error, setError] = useState("");

  const enviar = (e: FormEvent) => {
    e.preventDefault();
    if (!motivo.trim()) return setError("Escribe qué se debe corregir.");
    setError("");
    onEnviar(motivo.trim());
  };

  return (
    <form className="mat-form" aria-label="Volver a producir" onSubmit={enviar}>
      <Campo label="¿Qué se debe corregir?"><input className="pid-input" maxLength={1000} value={motivo} onChange={e => setMotivo(e.target.value)} /></Campo>
      <p>Lo que ya se anotó se conserva. Al terminar necesita otra revisión de Calidad.</p>
      {error && <p className="eje-error" role="alert">{error}</p>}
      <button type="submit" className="pid-btn blue" disabled={ocupado}>Volver a producir {etapa}</button>
    </form>
  );
}
