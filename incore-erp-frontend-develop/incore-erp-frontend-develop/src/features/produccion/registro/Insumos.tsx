/** Flexografía: configuración e insumos de cada cámara de impresión. */
import { useState, type FormEvent } from "react";
import { Plus } from "lucide-react";

import { leerCantidad } from "../ejecucion/ejecucion.model";
import { fmt } from "../programacion/programacion.model";
import { Texto } from "./Formularios";
import { editable, leerPeso } from "./registro.model";
import type { DatosInsumo, Insumo } from "./registro.types";

const TEXTOS = ["color", "lpi_bcm", "viscosidad", "tinta_tipo", "tinta_estado", "solvente_tipo", "otros"] as const;
const PESOS = ["tinta_inicial", "tinta_final", "solvente_inicial", "solvente_final", "tesa_metros", "raclas_metros"] as const;
const CAMPOS: Array<[(typeof TEXTOS)[number] | (typeof PESOS)[number] | "obturadores", string, number?]> = [
  ["color", "Color", 50], ["lpi_bcm", "LPI/BCM", 30], ["viscosidad", "Viscosidad", 30],
  ["tinta_tipo", "Tipo de tinta", 30], ["tinta_estado", "Estado de tinta", 30], ["tinta_inicial", "Tinta inicial (kg)"], ["tinta_final", "Tinta final (kg)"],
  ["solvente_tipo", "Tipo de solvente", 30], ["solvente_inicial", "Solvente inicial (kg)"], ["solvente_final", "Solvente final (kg)"],
  ["tesa_metros", "Tesa (m)"], ["raclas_metros", "Raclas (m)"], ["obturadores", "Obturadores (pzas.)"], ["otros", "Otros", 200],
];
const MAX_CAMARAS = 6;

const nueva = (camara: number): Insumo => ({
  camara, color: "", lpi_bcm: "", viscosidad: "", tinta_tipo: "", tinta_estado: "", tinta_inicial: null, tinta_final: null,
  solvente_tipo: "", solvente_inicial: null, solvente_final: null, tesa_metros: null, raclas_metros: null, obturadores: null,
  otros: "", guardada: false,
});

function usado(inicial: string | null, final: string | null) {
  return inicial !== null && final !== null ? `${fmt(Number(inicial) - Number(final), 2)} kg` : null;
}

function FormCamara({ insumo, ocupado, onEnviar }: { insumo: Insumo; ocupado: boolean; onEnviar: (datos: DatosInsumo) => void }) {
  const [v, setV] = useState<Record<string, string>>(() => Object.fromEntries(CAMPOS.map(([campo]) => {
    const valor = insumo[campo];
    // Un final de 0 es un dato: se usó todo.
    return [campo, (TEXTOS as readonly string[]).includes(campo) ? String(valor ?? "") : editable(valor) || (valor === null ? "" : "0")];
  })));
  const [error, setError] = useState("");

  const enviar = (e: FormEvent) => {
    e.preventDefault();
    const pesos = PESOS.map(campo => [campo, v[campo].trim() ? leerPeso(v[campo]) : undefined] as const);
    const obturadores = v.obturadores.trim() && v.obturadores.trim() !== "0" ? leerCantidad(v.obturadores) : 0;
    if (!v.color.trim()) return setError("Escribe el color de la cámara.");
    if (pesos.some(([, n]) => n === null) || obturadores === null || !Number.isInteger(obturadores)) return setError("Revisa las cantidades: solo números.");
    setError("");
    onEnviar({
      camara: insumo.camara, tinta_vista: insumo.tinta_inicial, solvente_vista: insumo.solvente_inicial,
      ...Object.fromEntries(TEXTOS.map(campo => [campo, v[campo].trim()])),
      ...Object.fromEntries(pesos.map(([campo, n]) => [campo, n === undefined ? null : n!.toFixed(campo.endsWith("metros") ? 2 : 3)])),
      obturadores: v.obturadores.trim() ? obturadores : null,
    } as DatosInsumo);
  };

  return (
    <form className="reg-form" aria-label={`Cámara ${insumo.camara}`} onSubmit={enviar}>
      <div className="reg-campos">
        {CAMPOS.map(([campo, label, max]) => (
          <Texto key={campo} label={label} numero={max === undefined} max={max} valor={v[campo]} onChange={valor => setV(x => ({ ...x, [campo]: valor }))} />
        ))}
      </div>
      <div className="reg-pie"><button type="submit" className="pid-btn blue" disabled={ocupado}>Guardar cámara</button></div>
      {error && <p className="eje-error" role="alert">{error}</p>}
    </form>
  );
}

export function Insumos({ insumos, editable: puede, ocupado, onGuardar }: {
  insumos: Insumo[];
  editable: boolean;
  ocupado: boolean;
  /** Devuelve true si se guardó. */
  onGuardar: (datos: DatosInsumo) => Promise<boolean>;
}) {
  const [abierta, setAbierta] = useState<number | null>(null);
  const libre = Array.from({ length: MAX_CAMARAS }, (_, i) => i + 1).find(n => !insumos.some(i => i.camara === n));
  const actual = abierta === null ? null : insumos.find(i => i.camara === abierta) ?? nueva(abierta);

  return (
    <section className="pid-card prg-card" aria-label="Tintas e insumos por cámara">
      <div className="prg-card-head">
        <h2>Tintas e insumos por cámara</h2>
        {puede && libre && <button type="button" className="pid-btn mini" onClick={() => setAbierta(libre)}><Plus /> Cámara {libre}</button>}
      </div>
      {insumos.length > 0 && (
        <div className="pid-scroll">
          <table className="pid-table prg-table" aria-label="Cámaras">
            <thead><tr><th>Cámara</th><th className="left">Color</th><th className="left">LPI/BCM</th><th className="left">Viscosidad</th><th className="left">Tinta</th><th>Tinta usada</th><th className="left">Solvente</th><th>Solvente usado</th><th>Tesa m</th><th>Raclas m</th><th>Obturadores</th><th /></tr></thead>
            <tbody>
              {insumos.map(i => (
                <tr key={i.camara}>
                  <td>{i.camara}</td>
                  <td className="left"><b>{i.color}</b></td>
                  <td className="left">{i.lpi_bcm || "—"}</td>
                  <td className="left">{i.viscosidad || "—"}</td>
                  <td className="left">{[i.tinta_tipo, i.tinta_estado].filter(Boolean).join(" · ") || "—"}</td>
                  <td>{usado(i.tinta_inicial, i.tinta_final) ?? (i.tinta_inicial ? `Inicial ${fmt(i.tinta_inicial, 2)}` : "—")}</td>
                  <td className="left">{i.solvente_tipo || "—"}</td>
                  <td>{usado(i.solvente_inicial, i.solvente_final) ?? (i.solvente_inicial ? `Inicial ${fmt(i.solvente_inicial, 2)}` : "—")}</td>
                  <td>{i.tesa_metros ? fmt(i.tesa_metros, 2) : "—"}</td>
                  <td>{i.raclas_metros ? fmt(i.raclas_metros, 2) : "—"}</td>
                  <td>{i.obturadores ?? "—"}</td>
                  <td>{puede && <button type="button" className="pid-link" onClick={() => setAbierta(i.camara)}>{i.guardada ? "Editar" : "Completar"}</button>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {!insumos.length && !actual && <p className="pid-empty">Todavía no hay cámaras anotadas.</p>}
      {puede && actual && <FormCamara key={`${actual.camara}/${actual.tinta_inicial}/${actual.solvente_inicial}`} insumo={actual} ocupado={ocupado} onEnviar={async datos => { if (await onGuardar(datos)) setAbierta(null); }} />}
    </section>
  );
}
