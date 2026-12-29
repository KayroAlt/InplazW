/**
 * Lo que anota el operador: la bobina o paquete que sale, la bobina que se convierte en bolsas y la que se corta a medida.
 * A la vista queda solo lo que cambia cada vez; lo que el sistema ya propone se abre con «Cambiar».
 */
import { useId, useState, type FormEvent, type ReactNode } from "react";

import { leerCantidad } from "../ejecucion/ejecucion.model";
import { fmt } from "../programacion/programacion.model";
import { useBorrador } from "./borrador";
import { BolsasRaras, SePasaria } from "./KilosDeMas";
import type { TipoRenglon } from "./registro.api";
import { DESPERDICIO, dudaPeso, editable, hora, horaDeAyer, leerPeso, mayuscula, siguienteNumero, TIPO_DE_AREA, TIPOS_DESPERDICIO } from "./registro.model";
import type { AreaRegistro, BobinaDisponible, DatosBobina, DatosCorte, DatosPieza, DatosRenglon, Hoja, TipoDesperdicio } from "./registro.types";

export function Campo({ label, ancho, children }: { label: string; ancho?: boolean; children: ReactNode }) {
  return <label className={`eje-campo${ancho ? " ancho" : ""}`}><span>{label}</span>{children}</label>;
}

export function Texto({ label, valor, onChange, numero, foco, ancho, max, ayuda }: {
  label: string;
  valor: string;
  onChange: (valor: string) => void;
  numero?: boolean;
  foco?: boolean;
  ancho?: boolean;
  max?: number;
  ayuda?: string;
}) {
  const duda = numero && label.endsWith("(kg)") ? dudaPeso(valor) : null;
  return (
    <Campo label={label} ancho={ancho}>
      <input className="pid-input" inputMode={numero ? "decimal" : undefined} autoFocus={foco} maxLength={max} placeholder={ayuda} autoComplete="off" value={valor} onChange={e => onChange(e.target.value)} />
      {duda && <small className="reg-nota">{duda}</small>}
    </Campo>
  );
}

/** El dato principal del formulario, en grande. */
function Grande({ label, valor, onChange, foco, unidad = "kg" }: { label: string; valor: string; onChange: (valor: string) => void; foco?: boolean; unidad?: string }) {
  const id = useId();
  const duda = unidad === "kg" ? dudaPeso(valor) : null;
  return (
    <div className="reg-grande">
      <label htmlFor={id}>{label}</label>
      <div>
        <input id={id} className="pid-input" inputMode="decimal" autoFocus={foco} autoComplete="off" placeholder="0" value={valor} onChange={e => onChange(e.target.value)} />
        <b>{unidad}</b>
      </div>
      {duda && <p className="reg-nota">{duda}</p>}
    </div>
  );
}

/** Dónde queda lo escrito y sin guardar de cada formulario. */
const formulario = (hoja: Hoja, tipo: TipoRenglon) => `${hoja.operacion.id}/${tipo}`;

const enteros = (texto: string) => {
  const n = leerCantidad(texto);
  return n !== null && Number.isInteger(n) ? n : null;
};

const netoDe = (bruto: string, cono: string, forro: string) => {
  const [b, c, f] = [bruto, cono, forro].map(leerPeso);
  return b === null || c === null || f === null ? null : Math.round((b - c - f) * 100) / 100;
};

/** Cono y forro ya vienen de la bobina anterior; en la primera hay que escribirlos, así que empiezan a la vista. */
function useTara(hoja: Hoja, clave: string) {
  const s = hoja.sugerido;
  return useBorrador(`${clave}/tara`, { cono: editable(s.peso_cono), forro: editable(s.peso_forro), abierta: s.peso_cono === "" });
}

function Neto({ bruto, tara, onTara }: {
  bruto: string;
  tara: { cono: string; forro: string; abierta: boolean };
  onTara: (cambio: Partial<{ cono: string; forro: string; abierta: boolean }>) => void;
}) {
  const neto = netoDe(bruto, tara.cono, tara.forro);
  const quita = [tara.cono && `cono (${tara.cono} kg)`, tara.forro && `forro (${tara.forro} kg)`].filter(Boolean).join(" y ");
  return (
    <>
      <div className="reg-neto">
        <span>
          {quita ? `Sin ${quita}` : "Sin cono ni forro"}{" "}
          {!tara.abierta && <button type="button" className="reg-enlace" aria-label="Cambiar cono y forro" onClick={() => onTara({ abierta: true })}>Cambiar</button>}
        </span>
        <output aria-label="Peso neto">{neto !== null && neto > 0 && bruto.trim() ? `${fmt(neto, 2)} kg` : "—"}</output>
      </div>
      {tara.abierta && (
        <div className="reg-campos">
          <Texto label="Peso del cono (kg)" numero valor={tara.cono} onChange={cono => onTara({ cono })} />
          <Texto label="Peso del forro (kg)" numero valor={tara.forro} onChange={forro => onTara({ forro })} />
        </div>
      )}
    </>
  );
}

function Calidad({ mal, defecto, onCambio }: { mal: boolean; defecto: string; onCambio: (mal: boolean, defecto: string) => void }) {
  return (
    <>
      <div className="reg-pregunta" role="group" aria-label="¿Cómo salió?">
        <span>¿Cómo salió?</span>
        <div className="reg-dos">
          <button type="button" className={`reg-opcion${mal ? "" : " sel"}`} aria-pressed={!mal} onClick={() => onCambio(false, "")}>Bien</button>
          <button type="button" className={`reg-opcion${mal ? " sel" : ""}`} aria-pressed={mal} onClick={() => onCambio(true, defecto)}>Con defecto</button>
        </div>
      </div>
      {mal && <Texto label="¿Qué defecto tiene?" foco max={200} valor={defecto} onChange={d => onCambio(true, d)} />}
    </>
  );
}

function Marca({ label, valor, onChange }: { label: string; valor: boolean; onChange: (valor: boolean) => void }) {
  return <label className="reg-check"><input type="checkbox" checked={valor} onChange={e => onChange(e.target.checked)} /> {label}</label>;
}

function Guardar({ texto, ocupado, error }: { texto: string; ocupado: boolean; error: string }) {
  return (
    <>
      {error && <p className="reg-error" role="alert">{error}</p>}
      <button type="submit" className="reg-boton verde" disabled={ocupado}>{ocupado ? "Guardando…" : texto}</button>
    </>
  );
}

function ElegirTipo({ tipo, onElegir }: { tipo: TipoDesperdicio; onElegir: (tipo: TipoDesperdicio) => void }) {
  return (
    <div className="reg-pregunta" role="group" aria-label={`¿Qué ${DESPERDICIO} fue?`}>
      <span>¿Qué {DESPERDICIO} fue?</span>
      <div className="reg-chips">
        {TIPOS_DESPERDICIO.map(t => (
          <button key={t.tipo} type="button" className={`reg-chip${tipo === t.tipo ? " sel" : ""}`} aria-pressed={tipo === t.tipo} onClick={() => onElegir(t.tipo)}>{t.nombre}</button>
        ))}
      </div>
      {tipo === "color_malo" && <p className="reg-nota">Va a reciclaje. Se cuenta en el reporte y no vuelve al stock.</p>}
    </div>
  );
}

/** Operador, horas, desperdicio y nota: iguales en todas las áreas. Con `calculado`, el desperdicio se muestra y no se escribe. */
function useRenglon(clave: string, area: AreaRegistro, operadores: string, inicio: string | null, calculado?: number | null) {
  const [r, setR] = useBorrador(`${clave}/renglon`, { operadores, inicio: hora(inicio), fin: "", scrap: "", motivo: "", observaciones: "" });
  // La primera vez no se sabe quién opera: se pide antes de «Guardar» y no después.
  const falta = !operadores;
  const [abierto, setAbierto] = useState(false);
  const [hubo, setHubo] = useBorrador(`${clave}/hubo`, false);
  const [tipo, setTipo] = useBorrador(`${clave}/tipo`, TIPO_DE_AREA[area]);
  const poner = (campo: keyof typeof r) => (valor: string) => setR(x => ({ ...x, [campo]: valor }));
  const leer = (): DatosRenglon | string => {
    const scrap = leerPeso(r.scrap);
    if (!r.operadores.trim()) {
      if (!falta) setAbierto(true);
      return "Escribe quién opera la máquina.";
    }
    if (scrap === null) return `El ${DESPERDICIO} debe ser un peso en kg.`;
    return {
      operadores: r.operadores.trim(), hora_inicio: r.inicio || null, hora_fin: r.fin || null,
      scrap_kg: scrap > 0 ? scrap.toFixed(2) : null, scrap_tipo: tipo, scrap_motivo: r.motivo.trim(), observaciones: r.observaciones.trim(),
    };
  };
  const motivo = <Texto label="¿Por qué?" ancho max={300} valor={r.motivo} onChange={poner("motivo")} />;
  const elegirTipo = <ElegirTipo tipo={tipo} onElegir={setTipo} />;
  const desperdicio = calculado !== undefined ? (
    <>
      <div className="reg-neto">
        <span>{mayuscula(DESPERDICIO)}: lo que entró menos lo que salió</span>
        <output aria-label={`${mayuscula(DESPERDICIO)} calculado`}>{calculado === null ? "—" : `${fmt(calculado, 2)} kg`}</output>
      </div>
      {calculado ? <>{elegirTipo}{motivo}</> : null}
    </>
  ) : hubo ? (
    <>
      {elegirTipo}
      <div className="reg-campos">
        <Texto label={`${mayuscula(DESPERDICIO)} (kg)`} numero foco valor={r.scrap} onChange={poner("scrap")} />
        {motivo}
      </div>
    </>
  ) : <button type="button" className="reg-boton" onClick={() => setHubo(true)}>+ Hubo {DESPERDICIO}</button>;
  const operador = <Texto label="Operador(es)" ancho max={200} valor={r.operadores} onChange={poner("operadores")} />;
  const ayer = horaDeAyer(r.inicio, r.fin);
  const datos = abierto ? (
    <div className="reg-campos reg-datos-renglon">
      {!falta && operador}
      <Campo label="Empezó"><input type="time" className="pid-input" value={r.inicio} onChange={e => poner("inicio")(e.target.value)} /></Campo>
      <Campo label="Terminó (vacía = ahora)"><input type="time" className="pid-input" value={r.fin} onChange={e => poner("fin")(e.target.value)} /></Campo>
      {ayer && <p className="reg-nota ancho">{ayer}</p>}
      <Texto label="Nota" ancho max={1000} valor={r.observaciones} onChange={poner("observaciones")} />
    </div>
  ) : (
    <p className="reg-resumen">
      <span>{!falta && `${r.operadores} · `}{r.inicio ? `desde las ${r.inicio} hasta ahora` : "termina ahora"}</span>
      <button type="button" className="reg-enlace" aria-label={falta ? "Cambiar horas o nota" : "Cambiar operador, horas o nota"} onClick={() => setAbierto(true)}>Cambiar</button>
    </p>
  );
  return { leer, desperdicio, operador: falta && operador, datos, scrap: leerPeso(r.scrap) ?? 0 };
}

/** Bobinas que se muestran sin pedir «Ver todas». */
const A_LA_VISTA = 6;

/** Bobina que entra: se toca una de las que pesó el área anterior, o se escribe con «Otra». */
function BobinaEntrada({ pregunta, disponibles, bobina, peso, nota, onCambio }: {
  pregunta: string;
  disponibles: BobinaDisponible[];
  bobina: string;
  peso: string;
  /** Aclaración junto al peso. */
  nota?: string;
  onCambio: (bobina: string, peso: string) => void;
}) {
  const libres = disponibles.filter(b => !b.usada);
  const [escribe, setEscribe] = useState(() => bobina.trim() !== "" && !libres.some(b => b.bobina === bobina.trim()));
  const [todas, setTodas] = useState(false);
  const [cambiaPeso, setCambiaPeso] = useState(false);
  const otra = escribe || !libres.length;
  const pesada = libres.find(b => b.bobina === bobina.trim());
  return (
    <>
      <div className="reg-pregunta" role="group" aria-label={pregunta}>
        <span>{pregunta}</span>
        {libres.length > 0 && (
          <div className="reg-chips">
            {(todas ? libres : libres.slice(0, A_LA_VISTA)).map(b => {
              const sel = !otra && b.bobina === bobina;
              return (
                <button key={b.bobina} type="button" className={`reg-chip${sel ? " sel" : ""}`} aria-pressed={sel} onClick={() => { setEscribe(false); setCambiaPeso(false); onCambio(b.bobina, editable(b.peso)); }}>
                  N.º {b.bobina} · {fmt(b.peso, 2)} kg
                </button>
              );
            })}
            {libres.length > A_LA_VISTA && !todas && <button type="button" className="reg-chip" onClick={() => setTodas(true)}>Ver las {libres.length}</button>}
            <button type="button" className={`reg-chip${otra ? " sel" : ""}`} aria-pressed={otra} onClick={() => { setEscribe(true); onCambio("", ""); }}>Otra</button>
          </div>
        )}
      </div>
      {otra ? (
        <div className="reg-campos">
          <Texto label="N.º de bobina" foco={escribe} max={30} valor={bobina} onChange={v => { const b = libres.find(x => x.bobina === v.trim()); onCambio(v, b ? editable(b.peso) : ""); }} />
          <Texto label="Peso de bobina (kg)" numero valor={peso} onChange={p => onCambio(bobina, p)} />
        </div>
      ) : pesada && (cambiaPeso
        ? <Texto label="Peso de bobina (kg)" numero foco valor={peso} onChange={p => onCambio(bobina, p)} />
        : <p className="reg-resumen"><span>Entra con {peso} kg</span><button type="button" className="reg-enlace" aria-label="Cambiar peso de la bobina" onClick={() => setCambiaPeso(true)}>Cambiar</button></p>
      )}
      {nota && (otra || cambiaPeso) && <p className="reg-nota">{nota}</p>}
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
  const paquete = area === "confeccion";
  const clave = formulario(hoja, "piezas");
  const { leer, desperdicio, operador, datos, scrap } = useRenglon(clave, area, s.operadores, s.hora_inicio);
  const [entrada, setEntrada] = useBorrador(`${clave}/entrada`, { bobina: "", peso: "" });
  const [metros, setMetros] = useBorrador(`${clave}/metros`, "");
  const [bruto, setBruto] = useBorrador(`${clave}/bruto`, "");
  const [tara, setTara] = useTara(hoja, clave);
  const [unidades, setUnidades] = useBorrador(`${clave}/unidades`, s.unidades ? String(s.unidades) : "");
  const [etiquetado, setEtiquetado] = useBorrador(`${clave}/etiquetado`, false);
  const [calidad, setCalidad] = useBorrador(`${clave}/calidad`, { mal: false, defecto: "" });
  const [error, setError] = useState("");

  const cono = paquete ? "" : tara.cono;
  const forro = paquete ? "" : tara.forro;
  // Flexografía conserva el número de la bobina que entró.
  const numero = area === "flexografia" ? entrada.bobina.trim() : String(siguienteNumero(hoja.piezas));
  const neto = bruto.trim() ? netoDe(bruto, cono, forro) ?? 0 : 0;
  const nombre = `${paquete ? "paquete" : "bobina"} ${numero}`.trim();

  const enviar = (e: FormEvent) => {
    e.preventDefault();
    const pesos = [bruto, cono, forro].map(leerPeso);
    const neto = netoDe(bruto, cono, forro);
    const pesoEntrada = leerPeso(entrada.peso);
    const largo = metros.trim() ? leerCantidad(metros) : 0;
    const n = unidades.trim() ? enteros(unidades) : 0;
    if (area === "flexografia" && !entrada.bobina.trim()) return setError("Elige la bobina que imprimiste.");
    if (pesoEntrada === null || largo === null) return setError("Revisa el peso y los metros de la bobina que entra.");
    if (pesos[1] === null || pesos[2] === null) return setError("Los pesos del cono y del forro deben estar en kg.");
    if (neto === null || !pesos[0]) return setError(paquete ? "Escribe cuánto pesa el paquete." : "Escribe el peso que marca la balanza.");
    if (neto <= 0) return setError("El peso debe ser mayor que el cono y el forro juntos.");
    if (n === null || (hoja.exige_unidades && !n)) return setError("Escribe cuántas bolsas lleva el paquete.");
    if (calidad.mal && !calidad.defecto.trim()) return setError("Escribe qué defecto tiene.");
    const renglon = leer();
    if (typeof renglon === "string") return setError(renglon);
    setError("");
    onEnviar({
      ...renglon,
      peso_bruto: pesos[0].toFixed(3), peso_cono: pesos[1].toFixed(3), peso_forro: pesos[2].toFixed(3),
      unidades: n || null, etiquetado, conforme: !calidad.mal, defecto: calidad.defecto.trim(),
      bobina_entrada: entrada.bobina.trim(), peso_entrada: pesoEntrada ? pesoEntrada.toFixed(3) : null,
      metros: largo ? largo.toFixed(2) : null,
    });
  };

  return (
    <form className="reg-anotar" aria-label={paquete ? "Registrar paquete" : "Registrar bobina"} onSubmit={enviar}>
      <h2>{area === "flexografia" ? "Anota la bobina impresa" : `Pesa ${paquete ? "el" : "la"} ${nombre}`}</h2>
      {area === "flexografia" && <BobinaEntrada pregunta="¿Qué bobina imprimiste?" disponibles={hoja.bobinas_disponibles} {...entrada} onCambio={(bobina, peso) => setEntrada({ bobina, peso })} />}
      <Grande label={paquete ? "Peso del paquete" : area === "flexografia" ? "Peso al salir" : "Peso que marca la balanza"} foco={area !== "flexografia"} valor={bruto} onChange={setBruto} />
      {paquete
        ? <Texto label={hoja.exige_unidades ? "Bolsas en el paquete" : "Bolsas en el paquete (opcional)"} numero valor={unidades} onChange={setUnidades} />
        : <Neto bruto={bruto} tara={tara} onTara={c => setTara(t => ({ ...t, ...c }))} />}
      {area === "flexografia" && <Texto label="Metros impresos" numero valor={metros} onChange={setMetros} />}
      <Calidad {...calidad} onCambio={(mal, defecto) => setCalidad({ mal, defecto })} />
      {!paquete && <Marca label="Ya tiene su etiqueta" valor={etiquetado} onChange={setEtiquetado} />}
      {!paquete && desperdicio}
      {paquete && <BolsasRaras hoja={hoja} neto={neto} bolsas={enteros(unidades) ?? 0} />}
      <SePasaria hoja={hoja} sumar={neto > 0 ? neto + scrap : 0} />
      {operador}
      <Guardar texto={`Guardar ${nombre}`} ocupado={ocupado} error={error} />
      {datos}
    </form>
  );
}

export function FormBobina({ hoja, ocupado, onEnviar }: { hoja: Hoja; ocupado: boolean; onEnviar: (datos: DatosBobina) => void }) {
  const clave = formulario(hoja, "bobinas");
  const { leer, desperdicio, operador, datos, scrap } = useRenglon(clave, "confeccion", hoja.sugerido.operadores, hoja.sugerido.hora_inicio_bobina);
  const [entrada, setEntrada] = useBorrador(`${clave}/entrada`, { bobina: "", peso: "" });
  const [unidades, setUnidades] = useBorrador(`${clave}/unidades`, "");
  const [error, setError] = useState("");

  const enviar = (e: FormEvent) => {
    e.preventDefault();
    const peso = leerPeso(entrada.peso);
    const n = enteros(unidades);
    if (!entrada.bobina.trim()) return setError("Elige la bobina que usaste.");
    if (peso === null) return setError("El peso de la bobina debe estar en kg.");
    if (n === null) return setError("Escribe cuántas bolsas salieron de la bobina.");
    const renglon = leer();
    if (typeof renglon === "string") return setError(renglon);
    setError("");
    onEnviar({ ...renglon, bobina: entrada.bobina.trim(), peso: peso ? peso.toFixed(3) : null, unidades: n });
  };

  return (
    <form className="reg-anotar" aria-label="Registrar bobina usada" onSubmit={enviar}>
      <h2>Anota la bobina que usaste</h2>
      <BobinaEntrada pregunta="¿Qué bobina fue?" disponibles={hoja.bobinas_disponibles} {...entrada} nota="Si es el saldo de una bobina ya anotada, deja el peso vacío." onCambio={(bobina, peso) => setEntrada({ bobina, peso })} />
      <Grande label="Bolsas que salieron" unidad="bolsas" valor={unidades} onChange={setUnidades} />
      {desperdicio}
      <SePasaria hoja={hoja} sumar={scrap} />
      {operador}
      <Guardar texto={`Guardar bobina ${entrada.bobina}`.trim()} ocupado={ocupado} error={error} />
      {datos}
    </form>
  );
}

interface Salida {
  clave: number;
  bruto: string;
  cono: string;
  forro: string;
  abierta: boolean;
  etiquetado: boolean;
  mal: boolean;
  defecto: string;
}

/** Refilado: una bobina entra y salen una o varias. Lo que falta para el peso de entrada es desperdicio. */
export function FormCorte({ hoja, ocupado, onEnviar }: { hoja: Hoja; ocupado: boolean; onEnviar: (datos: DatosCorte) => void }) {
  const s = hoja.sugerido;
  const clave = formulario(hoja, "cortes");
  const [tara] = useTara(hoja, clave);
  const [entrada, setEntrada] = useBorrador(`${clave}/entrada`, { bobina: "", peso: "" });
  const [salidas, setSalidas] = useBorrador<Salida[]>(`${clave}/salidas`, [{ clave: 1, bruto: "", ...tara, etiquetado: false, mal: false, defecto: "" }]);
  const [error, setError] = useState("");

  const peso = leerPeso(entrada.peso);
  const netos = salidas.map(x => (x.bruto.trim() ? netoDe(x.bruto, x.cono, x.forro) : null));
  const completo = Boolean(peso) && netos.every(n => n !== null && n > 0);
  const scrap = completo ? Math.round((Math.round(peso! * 100) / 100 - netos.reduce<number>((t, n) => t + n!, 0)) * 100) / 100 : null;
  const { leer, desperdicio, operador, datos } = useRenglon(clave, "refilado", s.operadores, s.hora_inicio, scrap !== null && scrap >= 0 ? scrap : null);

  const cambiar = (clave: number, cambio: Partial<Salida>) => setSalidas(xs => xs.map(x => (x.clave === clave ? { ...x, ...cambio } : x)));
  const agregar = () => setSalidas(xs => {
    const ultima = xs[xs.length - 1];
    return [...xs, { ...ultima, clave: ultima.clave + 1, bruto: "", abierta: false, mal: false, defecto: "" }];
  });

  const enviar = (e: FormEvent) => {
    e.preventDefault();
    if (!entrada.bobina.trim()) return setError("Elige la bobina que cortaste.");
    if (!peso) return setError("Escribe el peso de la bobina que entra en kg.");
    const mala = netos.findIndex(n => n === null || n <= 0);
    if (mala >= 0) return setError(`Revisa el peso de la bobina ${mala + 1} que salió: debe ser mayor que el cono y el forro juntos.`);
    if (scrap! < 0) return setError(`Las bobinas que salen pesan ${fmt(-scrap!, 2)} kg más que la que entró.`);
    if (salidas.some(x => x.mal && !x.defecto.trim())) return setError("Escribe qué defecto tiene.");
    const renglon = leer();
    if (typeof renglon === "string") return setError(renglon);
    setError("");
    onEnviar({
      operadores: renglon.operadores, hora_inicio: renglon.hora_inicio, hora_fin: renglon.hora_fin,
      scrap_tipo: renglon.scrap_tipo, scrap_motivo: renglon.scrap_motivo, observaciones: renglon.observaciones, bobina: entrada.bobina.trim(), peso: peso.toFixed(3),
      salidas: salidas.map(x => ({
        peso_bruto: leerPeso(x.bruto)!.toFixed(3), peso_cono: leerPeso(x.cono)!.toFixed(3), peso_forro: leerPeso(x.forro)!.toFixed(3),
        etiquetado: x.etiquetado, conforme: !x.mal, defecto: x.mal ? x.defecto.trim() : "",
      })),
    });
  };

  return (
    <form className="reg-anotar" aria-label="Registrar corte" onSubmit={enviar}>
      <h2>Anota el corte</h2>
      <BobinaEntrada pregunta="¿Qué bobina cortaste?" disponibles={hoja.bobinas_disponibles} {...entrada} nota="Si cortaste solo una parte, escribe lo que pesa esa parte." onCambio={(bobina, p) => setEntrada({ bobina, peso: p })} />
      {salidas.map((x, i) => (
        <fieldset key={x.clave} className="reg-salida">
          <legend>Bobina {i + 1} que salió</legend>
          <Grande label="Peso que marca la balanza" foco={i > 0} valor={x.bruto} onChange={bruto => cambiar(x.clave, { bruto })} />
          <Neto bruto={x.bruto} tara={x} onTara={c => cambiar(x.clave, c)} />
          <div className="reg-marcas">
            <Marca label="Ya tiene su etiqueta" valor={x.etiquetado} onChange={etiquetado => cambiar(x.clave, { etiquetado })} />
            <Marca label="Salió con defecto" valor={x.mal} onChange={mal => cambiar(x.clave, { mal })} />
            {salidas.length > 1 && <button type="button" className="reg-enlace" aria-label={`Quitar bobina ${i + 1}`} onClick={() => setSalidas(xs => xs.filter(y => y.clave !== x.clave))}>Quitar</button>}
          </div>
          {x.mal && <Texto label="¿Qué defecto tiene?" foco max={200} valor={x.defecto} onChange={defecto => cambiar(x.clave, { defecto })} />}
        </fieldset>
      ))}
      <button type="button" className="reg-boton" onClick={agregar}>+ Salió otra bobina</button>
      {desperdicio}
      <SePasaria hoja={hoja} sumar={scrap !== null && scrap >= 0 ? peso! : 0} />
      {operador}
      <Guardar texto="Guardar corte" ocupado={ocupado} error={error} />
      {datos}
    </form>
  );
}
