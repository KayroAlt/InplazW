/** Lista de Anotar producción: un renglón por máquina. Al tocarla se abre su trabajo o, si tiene varios, se elige cuál. */
import { useState, type RefObject } from "react";
import { ChevronDown, ChevronRight } from "lucide-react";

import { nombreProducto } from "../ejecucion/ejecucion.model";
import { fmt, num } from "../programacion/programacion.model";
import { estadoDe, porMaquina, type MaquinaConTrabajos, type Trabajo } from "./registro.model";

const unir = (...textos: Array<string | null>) => textos.filter(Boolean).join(" · ");
const nombre = (t: Trabajo) => t.id.producto && nombreProducto(t.id.producto);

function kgDe({ fase }: Trabajo) {
  if (num(fase?.hecho_kg) > 0) return `${fmt(fase?.hecho_kg ?? null, 0)} de ${fmt(fase?.objetivo_kg ?? null, 0)} kg`;
  return fase?.objetivo_kg ? `${fmt(fase.objetivo_kg, 0)} kg por hacer` : "";
}

export function Maquinas({ area, trabajos, mia, etapa, caja, onElegir }: {
  area: string;
  trabajos: Trabajo[];
  /** Código de la última máquina usada en este equipo. */
  mia: string | undefined;
  /** Trabajo que se está viendo. */
  etapa: number | null;
  caja: RefObject<HTMLDivElement | null>;
  onElegir: (trabajo: Trabajo) => void;
}) {
  const [busqueda, setBusqueda] = useState("");
  /** Máquina con sus trabajos desplegados; mientras no se toque ninguna, la del trabajo que se ve. */
  const [abierta, setAbierta] = useState<string | null | undefined>(undefined);
  const [verEsperan, setVerEsperan] = useState<boolean | null>(null);

  const buscando = busqueda.trim() !== "";
  const { listas, esperan } = porMaquina(trabajos, busqueda);
  const laMia = [...listas, ...esperan].find(m => m.codigo === mia);
  const otras = listas.filter(m => m !== laMia);
  const espera = esperan.filter(m => m !== laMia);
  const tiene = (m: MaquinaConTrabajos) => m.trabajos.some(t => t.etapa.id === etapa);
  const esperaAbierta = buscando || (verEsperan ?? (!listas.length || espera.some(tiene)));

  const renglon = (m: MaquinaConTrabajos) => {
    const [primero] = m.trabajos;
    const estado = estadoDe(primero);
    const varios = m.trabajos.length > 1;
    const desplegada = varios && (buscando || (abierta === undefined ? tiene(m) : abierta === m.codigo));
    const elegida = tiene(m);
    const Flecha = desplegada ? ChevronDown : ChevronRight;
    return (
      <div key={m.codigo} className={`reg-maquina${elegida ? " sel" : ""}`} data-elegida={elegida}>
        <button type="button" className="reg-renglon" {...(varios ? { "aria-expanded": desplegada } : { "aria-pressed": elegida })}
          onClick={() => (varios ? setAbierta(desplegada ? null : m.codigo) : onElegir(primero))}>
          <span>
            <span className="reg-linea"><strong>{m.codigo}</strong><span className={`pid-badge ${estado.tono}`}>{estado.label}</span></span>
            <small>{unir(varios ? `${m.trabajos.length} trabajos` : null, primero.id.orden_produccion.numero, kgDe(primero), nombre(primero))}</small>
          </span>
          <Flecha aria-hidden="true" />
        </button>
        {desplegada && m.trabajos.map(t => (
          <button key={t.etapa.id} type="button" className={`reg-suyo${t.etapa.id === etapa ? " sel" : ""}`} aria-pressed={t.etapa.id === etapa} onClick={() => onElegir(t)}>
            <b>{unir(t.id.orden_produccion.numero, nombre(t))}</b>
            <small>{unir(estadoDe(t).label, kgDe(t))}</small>
          </button>
        ))}
      </div>
    );
  };

  return (
    <div className="reg-trabajos lista-fija" role="group" aria-label={`Máquinas de ${area}`}>
      <h2>¿Con qué máquina trabajas?</h2>
      <input className="pid-input reg-buscar" type="search" placeholder="Buscar máquina o ID" aria-label="Buscar máquina, ID, cliente o producto" value={busqueda} onChange={e => setBusqueda(e.target.value)} />
      <div ref={caja} className="reg-filas lista-filas">
        {laMia && <><h3>Mi máquina</h3>{renglon(laMia)}</>}
        {mia && !laMia && !buscando && <p className="reg-nota">{mia}, la última que usaste, no tiene trabajos ahora.</p>}
        {otras.length > 0 && <>{laMia && <h3>Las demás</h3>}{otras.map(renglon)}</>}
        {espera.length > 0 && (
          <>
            {buscando ? <h3>Todavía no pueden trabajar</h3> : (
              <button type="button" className="reg-espera" aria-expanded={esperaAbierta} onClick={() => setVerEsperan(!esperaAbierta)}>
                <span>Todavía no pueden trabajar ({espera.length})</span><span>{esperaAbierta ? "Cerrar" : "Ver"}</span>
              </button>
            )}
            {esperaAbierta && espera.map(renglon)}
          </>
        )}
        {!laMia && !otras.length && !espera.length && <p className="pid-empty">Ninguna máquina ni ID coincide en {area}.</p>}
      </div>
    </div>
  );
}
