/** Tablero del Panel aeropuerto: una fila fija por máquina, para leerse de lejos y sin tocar nada. */
import { useEffect, useLayoutEffect, useRef, useState } from "react";
import type { CSSProperties, RefObject } from "react";

import { etiquetaCronograma, fmt, num, parseIso } from "./programacion.model";
import type { EstadoMaquina, MaquinaPanel, PanelArea, ProductoRef, SiguientePanel } from "./programacion.types";

const CONTADORES: Array<{ estado: EstadoMaquina; label: string }> = [
  { estado: "trabajando", label: "Trabajando" },
  { estado: "detenida", label: "Detenidas" },
  { estado: "espera_material", label: "Esperan material" },
  { estado: "por_empezar", label: "Por empezar" },
  { estado: "libre", label: "Libres" },
  { estado: "fuera_servicio", label: "Fuera de servicio" },
];
const ESTADO: Record<EstadoMaquina, string> = {
  trabajando: "Trabajando",
  detenida: "Detenida",
  espera_material: "Espera material",
  por_empezar: "Por empezar",
  libre: "Libre",
  fuera_servicio: "Fuera de servicio",
};
const MAX_SIGUIENTES = 4;
/** Letra más chica de una fila, en px. Si ni así cabe todo, el tablero crece en vez de cortar textos. */
const LETRA_MINIMA = 14;
/** En pantalla completa nadie desplaza el monitor: si algo queda abajo, baja solo cada tantos segundos. */
const SEGUNDOS_POR_TRAMO = 6;

const nombreProducto = (p: ProductoRef | null) => [p?.nombre ?? "Producto", p?.medida].filter(Boolean).join(" · ");
/** Kilos sin «,0»: de lejos se lee antes 200 que 200,0. */
const kg = (v: string | null) => fmt(v, Number.isInteger(num(v)) ? 0 : 1);
const fechaCorta = (iso: string) => parseIso(iso).toLocaleDateString("es-BO", { day: "numeric", month: "short" });

function duracion(desde: string, ahora: number): string {
  const min = Math.max(0, Math.floor((ahora - Date.parse(desde)) / 60_000));
  if (min < 60) return `${min} min`;
  if (min < 1440) return `${Math.floor(min / 60)} h ${min % 60} min`;
  return `${Math.floor(min / 1440)} d ${Math.floor((min % 1440) / 60)} h`;
}

function textoEntrega({ fecha, dias }: { fecha: string; dias: number }): string {
  if (dias < 0) return `Atrasado ${-dias} ${dias === -1 ? "día" : "días"}`;
  if (dias === 0) return "Entrega hoy";
  return dias === 1 ? "Entrega mañana" : `Entrega ${fechaCorta(fecha)}`;
}

function textoMaterial({ material: m, kg_faltan }: NonNullable<MaquinaPanel["trabajo"]>): string | null {
  const camino = num(m.kg_en_transito) > 0 ? `${kg(m.kg_en_transito)} kg en camino` : null;
  switch (m.estado) {
    case "listo": return "Material listo";
    case "parcial": return [`Material incompleto: hay ${kg(m.kg_disponibles)} de ${kg(kg_faltan)} kg`, camino].filter(Boolean).join(" · ");
    case "en_transito": return `Material: ${camino}`;
    case "sin_material": return "No hay material en el área";
    default: return null;
  }
}

/** Qué pasa en la máquina, en una línea. El aviso se resalta. */
function contexto(m: MaquinaPanel, siguiente: SiguientePanel | undefined, ahora: number): { aviso?: string | null; texto?: string | null } {
  if (m.parada) return { aviso: `${m.parada.motivo} · hace ${duracion(m.parada.inicio, ahora)}` };
  if (m.estado === "trabajando" && m.trabajo) {
    const falta = num(m.trabajo.kg_faltan) > 0 && ["parcial", "en_transito", "sin_material"].includes(m.trabajo.material.estado);
    return {
      aviso: falta ? textoMaterial(m.trabajo) : null,
      texto: m.ultimo_registro_en ? `Último registro hace ${duracion(m.ultimo_registro_en, ahora)}` : "Sin registros todavía",
    };
  }
  if (m.trabajo) {
    const texto = textoMaterial(m.trabajo);
    return m.trabajo.material.estado === "listo" ? { texto } : { aviso: texto };
  }
  if (m.estado === "libre" && siguiente) {
    return { texto: `Siguiente: ${siguiente.orden_produccion.numero} · ${kg(siguiente.kg)} kg · falta habilitarlo` };
  }
  return {};
}

export default function PanelTablero({ panel, alerta }: { panel: PanelArea; alerta: string | null }) {
  const ahora = useAhora();
  const { maquinas, siguientes, cronograma } = panel;
  const columnas = maquinas.length <= 7 ? 1 : maquinas.length <= 16 ? 2 : 3;
  const lienzo = useAjuste(panel, alerta, Math.floor(ahora / 60_000));
  useRecorrido(lienzo, panel.area.id);
  const reloj = new Date(ahora);

  return (
    <div ref={lienzo} className="aero-lienzo">
      <header className="aero-head">
        <div>
          <h2>{panel.area.nombre}</h2>
          <p>
            {cronograma ? `Cronograma ${etiquetaCronograma(cronograma)}` : "Sin cronograma vigente"}
            {num(panel.kg_meta) > 0 && <> · Hoy <b>{kg(panel.kg_hechos)}</b> de {kg(panel.kg_meta)} kg</>}
          </p>
        </div>
        <div className="aero-reloj">
          <strong>{reloj.toLocaleTimeString("es-BO", { hour: "2-digit", minute: "2-digit", hour12: false })}</strong>
          <span>{reloj.toLocaleDateString("es-BO", { weekday: "long", day: "numeric", month: "long" })}</span>
        </div>
      </header>

      {alerta && <p className="aero-alerta" role="alert">{alerta}</p>}

      <ul className="aero-contadores" aria-label="Resumen de máquinas">
        {CONTADORES.map(({ estado, label }) => {
          const total = maquinas.filter(m => m.estado === estado).length;
          if (estado === "fuera_servicio" && total === 0) return null;
          return <li key={estado} className={total ? `aero-${estado}` : "aero-cero"}><strong>{total}</strong> {label}</li>;
        })}
      </ul>

      {maquinas.length === 0 && <p className="aero-vacio">Esta área no tiene máquinas registradas.</p>}
      <ul
        className={`aero-maquinas columnas-${columnas}${maquinas.length < 4 ? " pocas" : ""}`}
        aria-label="Máquinas"
        style={{
          // Ancho común para el código más largo: así las filas quedan alineadas.
          "--letras": Math.min(12, Math.max(6, ...maquinas.map(m => m.equipo.codigo.length))),
        } as CSSProperties}
      >
        {maquinas.map(m => (
          <Fila key={m.equipo.id} maquina={m} ahora={ahora} siguiente={siguientes.find(s => s.equipo?.id === m.equipo.id)} />
        ))}
      </ul>

      <footer className="aero-sigue">
        <h3>Lo que sigue</h3>
        {siguientes.length === 0 && <p>No queda nada pendiente en la semana.</p>}
        <ul aria-label="Lo que sigue">
          {siguientes.slice(0, MAX_SIGUIENTES).map(s => (
            <li key={`${s.habilitado}-${s.equipo?.id}-${s.orden_produccion.id}`}>
              <b>{s.equipo?.codigo ?? "—"}<span>{s.orden_produccion.numero}</span></b>
              <span>{nombreProducto(s.producto)}</span>
              <small>{kg(s.kg)} kg · {s.habilitado ? s.material?.estado_label ?? "En cola" : "Falta habilitar"}</small>
            </li>
          ))}
        </ul>
        {siguientes.length > MAX_SIGUIENTES && <p>+{siguientes.length - MAX_SIGUIENTES} más</p>}
      </footer>
    </div>
  );
}

function Fila({ maquina: m, siguiente, ahora }: { maquina: MaquinaPanel; siguiente?: SiguientePanel; ahora: number }) {
  const { trabajo } = m;
  const { aviso, texto } = contexto(m, siguiente, ahora);
  const meta = num(trabajo?.kg_meta);
  const pct = meta > 0 ? Math.min(100, Math.floor((num(trabajo?.kg_hechos) / meta) * 100)) : 0;
  const cumplida = meta > 0 && num(trabajo?.kg_faltan) <= 0;

  return (
    <li className={`aero-fila aero-${m.estado}`} aria-label={m.equipo.codigo}>
      <div className="aero-fila-in">
        <strong className="aero-codigo">{m.equipo.codigo}</strong>
        <div className="aero-detalle">
          <p className="aero-linea">
            <span className="aero-estado">{ESTADO[m.estado]}</span>
            {trabajo?.entrega && (
              <span className={trabajo.entrega.dias < 0 ? "aero-tarde" : "aero-tenue"}>{textoEntrega(trabajo.entrega)}</span>
            )}
            {trabajo?.destino && <span className="aero-tenue">Va a {trabajo.destino}</span>}
          </p>
          {trabajo ? (
            <p className="aero-id"><b>{trabajo.orden_produccion.numero}</b> {nombreProducto(trabajo.producto)}</p>
          ) : (
            <p className="aero-id aero-tenue">{m.estado === "fuera_servicio" ? "En mantenimiento o fuera de uso" : "Sin trabajo en cola"}</p>
          )}
          {(aviso || texto) && (
            <p className="aero-contexto">
              {aviso && <b>{aviso}</b>}
              {texto && <span>{texto}</span>}
            </p>
          )}
        </div>
        {trabajo && trabajo.kg_meta === null && (
          <div className="aero-avance">
            <p className="aero-faltan">Sin peso registrado</p>
            {num(trabajo.kg_hechos) > 0 && <p className="aero-hecho"><span>Hecho {kg(trabajo.kg_hechos)} kg</span></p>}
          </div>
        )}
        {trabajo && trabajo.kg_meta !== null && (
          <div className="aero-avance">
            <p className="aero-faltan">
              {cumplida ? <strong>Meta cumplida</strong> : <>Faltan <strong>{kg(trabajo.kg_faltan)}</strong> kg</>}
            </p>
            <div className="aero-barra" role="progressbar" aria-label={`Avance de ${m.equipo.codigo}`} aria-valuemin={0} aria-valuemax={100} aria-valuenow={pct}>
              <i style={{ width: `${pct}%` }} />
            </div>
            <p className="aero-hecho">
              <span>{kg(trabajo.kg_hechos)} de {kg(trabajo.kg_meta)} kg{trabajo.arrastre ? " · con arrastre" : ""}</span>
              <b>{pct}%</b>
            </p>
          </div>
        )}
      </div>
    </li>
  );
}

/**
 * Achica la letra de las filas solo lo necesario para que el tablero entre en la pantalla con todos los textos completos.
 * Se repite al cambiar los datos o el ancho.
 */
function useAjuste(...datos: unknown[]) {
  const ref = useRef<HTMLDivElement>(null);
  const [ancho, setAncho] = useState("");

  useEffect(() => {
    const medir = () => setAncho(`${ref.current?.clientWidth}x${window.innerHeight}`);
    const observador = typeof ResizeObserver === "undefined" ? null : new ResizeObserver(medir);
    if (ref.current) observador?.observe(ref.current);
    window.addEventListener("resize", medir);
    void document.fonts?.ready.then(medir);
    return () => {
      observador?.disconnect();
      window.removeEventListener("resize", medir);
    };
  }, []);

  useLayoutEffect(() => {
    const nodo = ref.current;
    const fila = nodo?.querySelector(".aero-fila-in");
    if (!nodo || !fila) return;
    const alto = parseFloat(getComputedStyle(nodo).minHeight);
    let escala = 1;
    nodo.style.setProperty("--escala", "1");
    while (nodo.offsetHeight > alto + 1 && parseFloat(getComputedStyle(fila).fontSize) * 0.96 >= LETRA_MINIMA) {
      escala *= 0.96;
      nodo.style.setProperty("--escala", String(escala));
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps -- los datos llegan como lista
  }, [ancho, ...datos]);

  return ref;
}

function useRecorrido(ref: RefObject<HTMLDivElement | null>, area: number) {
  useEffect(() => {
    const tablero = ref.current?.parentElement;
    if (!tablero) return;
    tablero.scrollTo?.({ top: 0 });
    const id = setInterval(() => {
      if (document.fullscreenElement !== tablero) return;
      const resto = tablero.scrollHeight - tablero.clientHeight - tablero.scrollTop;
      tablero.scrollTo({ top: resto > 2 ? tablero.scrollTop + tablero.clientHeight * 0.8 : 0, behavior: "smooth" });
    }, SEGUNDOS_POR_TRAMO * 1000);
    return () => clearInterval(id);
  }, [ref, area]);
}

/** Hora actual; se renueva cada segundo para que el reloj cambie de minuto a tiempo. */
function useAhora(): number {
  const [ahora, setAhora] = useState(() => Date.now());
  useEffect(() => {
    const id = setInterval(() => setAhora(Date.now()), 1000);
    return () => clearInterval(id);
  }, []);
  return ahora;
}
