/** Renglones de la hoja: la bobina o paquete que sale, la bobina que se convierte en bolsas y la que se corta a medida. */
import { useId, useState, type FormEvent, type ReactNode } from "react";

import { leerCantidad } from "../ejecucion/ejecucion.model";
import { fmt } from "../programacion/programacion.model";
import { editable, hora, leerPeso } from "./registro.model";
import type { AreaRegistro, BobinaDisponible, DatosBobina, DatosCorte, DatosPieza, DatosRenglon, Hoja } from "./registro.types";

export function Campo({ label, ancho, children }: { label: string; ancho?: boolean; children: ReactNode }) {
  return <label className={`eje-campo${ancho ? " ancho" : ""}`}><span>{label}</span>{children}</label>;
}

export function Texto({ label, valor, onChange, numero, foco, ancho, max, lista }: {
  label: string;
  valor: string;
  onChange: (valor: string) => void;
  numero?: boolean;
  foco?: boolean;
  ancho?: boolean;
  max?: number;
  lista?: string;
}) {
  return (
    <Campo label={label} ancho={ancho}>
      <input className="pid-input" inputMode={numero ? "decimal" : undefined} autoFocus={foco} maxLength={max} list={lista} autoComplete="off" value={valor} onChange={e => onChange(e.target.value)} />
    </Campo>
  );
}

const enteros = (texto: string) => {
  const n = leerCantidad(texto);
  return n !== null && Number.isInteger(n) ? n : null;
};

const netoDe = (bruto: string, cono: string, forro: string) => {
  const [b, c, f] = [bruto, cono, forro].map(leerPeso);
  return b === null || c === null || f === null ? null : Math.round((b - c - f) * 100) / 100;
};

/** Operador, horas, scrap y observaciones: iguales en todas las áreas. Con `calculado`, el scrap se muestra y no se escribe. */
function useRenglon(operadores: string, inicio: string | null, calculado?: number | null) {
  const [r, setR] = useState({ operadores, inicio: hora(inicio), fin: "", scrap: "", motivo: "", observaciones: "" });
  const poner = (campo: keyof typeof r) => (valor: string) => setR(x => ({ ...x, [campo]: valor }));
  const leer = (): DatosRenglon | string => {
    const scrap = leerPeso(r.scrap);
    if (!r.operadores.trim()) return "Escribe quién opera la máquina.";
    if (scrap === null) return "El scrap debe ser un peso en kg.";
    return {
      operadores: r.operadores.trim(), hora_inicio: r.inicio || null, hora_fin: r.fin || null,
      scrap_kg: scrap > 0 ? scrap.toFixed(2) : null, scrap_motivo: r.motivo.trim(), observaciones: r.observaciones.trim(),
    };
  };
  const horas = (
    <>
      <Texto label="Operador(es)" ancho max={200} valor={r.operadores} onChange={poner("operadores")} />
      <Campo label="Hora inicio"><input type="time" className="pid-input" value={r.inicio} onChange={e => poner("inicio")(e.target.value)} /></Campo>
      <Campo label="Hora final (vacía = ahora)"><input type="time" className="pid-input" value={r.fin} onChange={e => poner("fin")(e.target.value)} /></Campo>
    </>
  );
  const cierre = (
    <>
      {calculado === undefined
        ? <Texto label="Scrap (kg)" numero valor={r.scrap} onChange={poner("scrap")} />
        : <div className="reg-neto"><small>Scrap calculado</small><output aria-label="Scrap calculado">{calculado === null ? "—" : `${fmt(calculado, 2)} kg`}</output></div>}
      {(calculado === undefined ? r.scrap.trim() : calculado) ? <Texto label="Motivo del scrap" ancho max={300} valor={r.motivo} onChange={poner("motivo")} /> : null}
      <Texto label="Observaciones" ancho max={1000} valor={r.observaciones} onChange={poner("observaciones")} />
    </>
  );
  return { leer, horas, cierre };
}

/** Número de la bobina que entra; al elegir una pesada en el área anterior, propone su peso. */
function BobinaEntrada({ disponibles, bobina, peso, onCambio, foco }: {
  disponibles: BobinaDisponible[];
  bobina: string;
  peso: string;
  onCambio: (bobina: string, peso: string) => void;
  foco?: boolean;
}) {
  const lista = useId();
  const elegir = (valor: string) => {
    const pesada = disponibles.find(b => b.bobina === valor.trim());
    onCambio(valor, pesada && !pesada.usada ? editable(pesada.peso) : "");
  };
  return (
    <>
      <Texto label="N.º de bobina" lista={lista} foco={foco} max={30} valor={bobina} onChange={elegir} />
      <datalist id={lista}>
        {disponibles.filter(b => !b.usada).map(b => <option key={b.bobina} value={b.bobina}>{fmt(b.peso, 2)} kg</option>)}
      </datalist>
      <Texto label="Peso de bobina (kg)" numero valor={peso} onChange={p => onCambio(bobina, p)} />
    </>
  );
}

export function FormPieza({ area, hoja, ocupado, onEnviar }: {
  area: AreaRegistro;
  hoja: Hoja;
  ocupado: boolean;
  onEnviar: (datos: DatosPieza) => void;
}) {
  const s = hoja.sugerido;
  const { leer, horas, cierre } = useRenglon(s.operadores, s.hora_inicio);
  const [entrada, setEntrada] = useState({ bobina: "", peso: "" });
  const [metros, setMetros] = useState("");
  const [bruto, setBruto] = useState("");
  const [cono, setCono] = useState(editable(s.peso_cono));
  const [forro, setForro] = useState(editable(s.peso_forro));
  const [unidades, setUnidades] = useState(s.unidades ? String(s.unidades) : "");
  const [etiquetado, setEtiquetado] = useState(false);
  const [noConforme, setNoConforme] = useState(false);
  const [defecto, setDefecto] = useState("");
  const [error, setError] = useState("");

  const paquete = area === "confeccion";
  const pesos = [bruto, cono, forro].map(leerPeso);
  const neto = netoDe(bruto, cono, forro);

  const enviar = (e: FormEvent) => {
    e.preventDefault();
    const renglon = leer();
    const pesoEntrada = leerPeso(entrada.peso);
    const largo = metros.trim() ? leerCantidad(metros) : 0;
    const n = unidades.trim() ? enteros(unidades) : 0;
    if (neto === null || !pesos[0]) return setError(paquete ? "Escribe el peso neto del paquete." : "Escribe el peso bruto en kg.");
    if (neto <= 0) return setError("El peso bruto debe ser mayor que conos y forros juntos.");
    if (typeof renglon === "string") return setError(renglon);
    if (pesoEntrada === null || largo === null) return setError("Revisa el peso y los metros de la bobina que entra.");
    if (area === "flexografia" && !entrada.bobina.trim()) return setError("Escribe el número de la bobina que se imprimió.");
    if (n === null || (hoja.exige_unidades && !n)) return setError("Escribe cuántas bolsas lleva el paquete.");
    if (noConforme && !defecto.trim()) return setError("Indica el defecto.");
    setError("");
    onEnviar({
      ...renglon,
      peso_bruto: pesos[0]!.toFixed(3), peso_cono: pesos[1]!.toFixed(3), peso_forro: pesos[2]!.toFixed(3),
      unidades: n || null, etiquetado, conforme: !noConforme, defecto: defecto.trim(),
      bobina_entrada: entrada.bobina.trim(), peso_entrada: pesoEntrada ? pesoEntrada.toFixed(3) : null,
      metros: largo ? largo.toFixed(2) : null,
    });
  };

  return (
    <form className="reg-form" aria-label={paquete ? "Registrar paquete" : "Registrar bobina"} onSubmit={enviar}>
      <div className="reg-campos">
        {area === "flexografia" && (
          <>
            <BobinaEntrada foco disponibles={hoja.bobinas_disponibles} {...entrada} onCambio={(bobina, peso) => setEntrada({ bobina, peso })} />
            <Texto label="Metros" numero valor={metros} onChange={setMetros} />
          </>
        )}
        {paquete ? (
          <>
            <Texto label={hoja.exige_unidades ? "Bolsas por paquete" : "Bolsas (opcional)"} numero valor={unidades} onChange={setUnidades} />
            <Texto label="Peso neto (kg)" numero foco valor={bruto} onChange={setBruto} />
          </>
        ) : (
          <>
            <Texto label="Peso bruto (kg)" numero foco={area === "extrusion"} valor={bruto} onChange={setBruto} />
            <Texto label="Conos (kg)" numero valor={cono} onChange={setCono} />
            <Texto label="Forros (kg)" numero valor={forro} onChange={setForro} />
            <div className="reg-neto"><small>Peso neto</small><output>{neto !== null && neto > 0 && bruto.trim() ? `${fmt(neto, 2)} kg` : "—"}</output></div>
          </>
        )}
        {horas}
        {!paquete && cierre}
      </div>
      <div className="reg-pie">
        {!paquete && <label className="reg-check"><input type="checkbox" checked={etiquetado} onChange={e => setEtiquetado(e.target.checked)} /> Etiquetado</label>}
        <label className="reg-check"><input type="checkbox" checked={noConforme} onChange={e => setNoConforme(e.target.checked)} /> No conforme</label>
        {noConforme && <Texto label="Defecto" max={200} valor={defecto} onChange={setDefecto} />}
        <button type="submit" className="pid-btn blue" disabled={ocupado}>{paquete ? "Guardar paquete" : "Guardar bobina"}</button>
      </div>
      {error && <p className="eje-error" role="alert">{error}</p>}
    </form>
  );
}

export function FormBobina({ hoja, ocupado, onEnviar }: { hoja: Hoja; ocupado: boolean; onEnviar: (datos: DatosBobina) => void }) {
  const { leer, horas, cierre } = useRenglon(hoja.sugerido.operadores, hoja.sugerido.hora_inicio_bobina);
  const [entrada, setEntrada] = useState({ bobina: "", peso: "" });
  const [unidades, setUnidades] = useState("");
  const [error, setError] = useState("");

  const enviar = (e: FormEvent) => {
    e.preventDefault();
    const renglon = leer();
    const peso = leerPeso(entrada.peso);
    const n = enteros(unidades);
    if (!entrada.bobina.trim()) return setError("Escribe el número de la bobina.");
    if (peso === null) return setError("El peso de la bobina debe estar en kg.");
    if (n === null) return setError("Escribe cuántas bolsas salieron de la bobina.");
    if (typeof renglon === "string") return setError(renglon);
    setError("");
    onEnviar({ ...renglon, bobina: entrada.bobina.trim(), peso: peso ? peso.toFixed(3) : null, unidades: n });
  };

  return (
    <form className="reg-form" aria-label="Registrar bobina confeccionada" onSubmit={enviar}>
      <div className="reg-campos">
        <BobinaEntrada disponibles={hoja.bobinas_disponibles} {...entrada} onCambio={(bobina, peso) => setEntrada({ bobina, peso })} />
        <Texto label="Bolsas confeccionadas" numero valor={unidades} onChange={setUnidades} />
        {horas}
        {cierre}
      </div>
      <div className="reg-pie">
        <button type="submit" className="pid-btn blue" disabled={ocupado}>Guardar bobina</button>
        <span className="prg-note">Si es el saldo de una bobina ya anotada, deja el peso vacío.</span>
      </div>
      {error && <p className="eje-error" role="alert">{error}</p>}
    </form>
  );
}

interface Salida {
  clave: number;
  bruto: string;
  cono: string;
  forro: string;
  etiquetado: boolean;
  noConforme: boolean;
  defecto: string;
}

/** Refilado: una bobina entra y salen una o varias. Lo que falta para el peso de entrada es scrap. */
export function FormCorte({ hoja, ocupado, onEnviar }: { hoja: Hoja; ocupado: boolean; onEnviar: (datos: DatosCorte) => void }) {
  const s = hoja.sugerido;
  const [entrada, setEntrada] = useState({ bobina: "", peso: "" });
  const [salidas, setSalidas] = useState<Salida[]>([
    { clave: 1, bruto: "", cono: editable(s.peso_cono), forro: editable(s.peso_forro), etiquetado: false, noConforme: false, defecto: "" },
  ]);
  const [error, setError] = useState("");

  const peso = leerPeso(entrada.peso);
  const netos = salidas.map(x => (x.bruto.trim() ? netoDe(x.bruto, x.cono, x.forro) : null));
  const completo = Boolean(peso) && netos.every(n => n !== null && n > 0);
  const scrap = completo ? Math.round((Math.round(peso! * 100) / 100 - netos.reduce<number>((t, n) => t + n!, 0)) * 100) / 100 : null;
  const { leer, horas, cierre } = useRenglon(s.operadores, s.hora_inicio, scrap !== null && scrap >= 0 ? scrap : null);

  const cambiar = (clave: number, cambio: Partial<Salida>) => setSalidas(xs => xs.map(x => (x.clave === clave ? { ...x, ...cambio } : x)));
  const agregar = () => setSalidas(xs => {
    const ultima = xs[xs.length - 1];
    return [...xs, { ...ultima, clave: ultima.clave + 1, bruto: "", noConforme: false, defecto: "" }];
  });

  const enviar = (e: FormEvent) => {
    e.preventDefault();
    const renglon = leer();
    if (!entrada.bobina.trim()) return setError("Escribe el número de la bobina que entra.");
    if (!peso) return setError("Escribe el peso de la bobina que entra en kg.");
    const mala = netos.findIndex(n => n === null || n <= 0);
    if (mala >= 0) return setError(`Revisa los pesos de la bobina ${mala + 1} que sale: el bruto debe ser mayor que conos y forros juntos.`);
    if (scrap! < 0) return setError(`Las bobinas que salen pesan ${fmt(-scrap!, 2)} kg más que la que entró.`);
    if (salidas.some(x => x.noConforme && !x.defecto.trim())) return setError("Indica el defecto.");
    if (typeof renglon === "string") return setError(renglon);
    setError("");
    onEnviar({
      operadores: renglon.operadores, hora_inicio: renglon.hora_inicio, hora_fin: renglon.hora_fin,
      scrap_motivo: renglon.scrap_motivo, observaciones: renglon.observaciones, bobina: entrada.bobina.trim(), peso: peso.toFixed(3),
      salidas: salidas.map(x => ({
        peso_bruto: leerPeso(x.bruto)!.toFixed(3), peso_cono: leerPeso(x.cono)!.toFixed(3), peso_forro: leerPeso(x.forro)!.toFixed(3),
        etiquetado: x.etiquetado, conforme: !x.noConforme, defecto: x.noConforme ? x.defecto.trim() : "",
      })),
    });
  };

  return (
    <form className="reg-form" aria-label="Registrar corte" onSubmit={enviar}>
      <div className="reg-campos">
        <BobinaEntrada foco disponibles={hoja.bobinas_disponibles} {...entrada} onCambio={(bobina, p) => setEntrada({ bobina, peso: p })} />
        {horas}
      </div>
      {salidas.map((x, i) => (
        <fieldset key={x.clave} className="reg-salida">
          <legend>Bobina {i + 1} que sale</legend>
          <div className="reg-campos">
            <Texto label="Peso bruto (kg)" numero valor={x.bruto} onChange={bruto => cambiar(x.clave, { bruto })} />
            <Texto label="Conos (kg)" numero valor={x.cono} onChange={cono => cambiar(x.clave, { cono })} />
            <Texto label="Forros (kg)" numero valor={x.forro} onChange={forro => cambiar(x.clave, { forro })} />
            <div className="reg-neto"><small>Peso neto</small><output>{netos[i] !== null && netos[i]! > 0 ? `${fmt(netos[i], 2)} kg` : "—"}</output></div>
          </div>
          <div className="reg-pie">
            <label className="reg-check"><input type="checkbox" checked={x.etiquetado} onChange={e => cambiar(x.clave, { etiquetado: e.target.checked })} /> Etiquetado</label>
            <label className="reg-check"><input type="checkbox" checked={x.noConforme} onChange={e => cambiar(x.clave, { noConforme: e.target.checked })} /> No conforme</label>
            {x.noConforme && <Texto label="Defecto" max={200} valor={x.defecto} onChange={defecto => cambiar(x.clave, { defecto })} />}
            {salidas.length > 1 && <button type="button" className="pid-link" aria-label={`Quitar bobina ${i + 1}`} onClick={() => setSalidas(xs => xs.filter(y => y.clave !== x.clave))}>Quitar</button>}
          </div>
        </fieldset>
      ))}
      <div><button type="button" className="pid-btn mini" onClick={agregar}>+ Otra bobina que sale</button></div>
      <div className="reg-campos">{cierre}</div>
      <div className="reg-pie">
        <button type="submit" className="pid-btn blue" disabled={ocupado}>Guardar corte</button>
        <span className="prg-note">Si solo cortaste una parte de la bobina, escribe como peso de entrada lo que cortaste.</span>
      </div>
      {error && <p className="eje-error" role="alert">{error}</p>}
    </form>
  );
}
