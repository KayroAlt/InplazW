/** Lo que ya se anotó en la hoja: una línea por bobina, paquete o corte, y los totales. */
import { useState, type ReactNode } from "react";

import { fmt } from "../programacion/programacion.model";
import { bolsasEsperadas, DESPERDICIO, fecha, hora, mayuscula, nombrePieza, textoDesperdicio } from "./registro.model";
import type { AreaRegistro, BobinaConfeccionada, Corte, DesperdicioAparte, Hoja, Pieza } from "./registro.types";

type Fila = Pieza | BobinaConfeccionada | Corte;
/** Más allá de estas, el resto se ve con «Ver todas». */
const VISIBLES = 5;

const kg = (valor: string | null) => `${fmt(valor, 2)} kg`;
const pesa = (valor: string | null) => Number(valor) > 0;

const detallePieza = (area: AreaRegistro, p: Pieza) => [
  p.unidades !== null && `${fmt(p.unidades, 0)} bolsas`,
  area === "flexografia" && pesa(p.peso_entrada) && `entró con ${kg(p.peso_entrada)}`,
  p.metros !== null && `${fmt(p.metros, 0)} metros`,
  area !== "confeccion" && `balanza ${kg(p.peso_bruto)}`,
  pesa(p.peso_cono) && `cono ${kg(p.peso_cono)}`,
  pesa(p.peso_forro) && `forro ${kg(p.peso_forro)}`,
  area !== "confeccion" && (p.etiquetado ? "con etiqueta" : "sin etiqueta"),
];

function revisarBolsas(hoja: Hoja, p: Pieza) {
  const esperadas = bolsasEsperadas(hoja, Number(p.peso_neto), p.unidades ?? 0);
  return esperadas === null ? null : `Revisa las bolsas: en ${kg(p.peso_neto)} entran unas ${fmt(esperadas, 0)}. Si están mal, anúlalo y anótalo otra vez.`;
}

function Lista<T extends Fila>({ titulo, vacio, filas, nombre, valor, detalle, aviso, onAnular }: {
  titulo: string;
  vacio: string;
  filas: T[];
  nombre: (f: T) => string;
  valor: (f: T) => ReactNode;
  detalle: (f: T) => Array<string | false>;
  /** Algo por revisar en ese renglón. */
  aviso?: (f: T) => string | null;
  onAnular: ((f: T) => void) | null;
}) {
  const [todas, setTodas] = useState(false);
  return (
    <>
      <h2>{titulo}</h2>
      {!filas.length && <p className="reg-nota">{vacio}</p>}
      <ul className="reg-lista" aria-label={titulo}>
        {(todas ? filas : filas.slice(0, VISIBLES)).map(f => (
          <li key={f.id} className={f.anulada ? "anulada" : undefined}>
            <div className="reg-fila">
              <b>{nombre(f)}</b>
              <span>{fecha(f.hora_fin)} {hora(f.hora_fin)}</span>
              <strong>{valor(f)}</strong>
              {onAnular && !f.anulada && <button type="button" className="reg-enlace" aria-label={`Anular ${nombre(f)}`} onClick={() => onAnular(f)}>Anular</button>}
            </div>
            <small>
              {[
                f.operadores, f.hora_inicio && `desde ${hora(f.hora_inicio)}`, ...detalle(f),
                pesa(f.scrap_kg) && textoDesperdicio(f), f.observaciones,
              ].filter(Boolean).join(" · ")}
            </small>
            {"conforme" in f && !f.conforme && <p className="reg-mal">Con defecto: {f.defecto}</p>}
            {!f.anulada && aviso?.(f) && <p className="reg-mal">{aviso(f)}</p>}
            {f.anulada && <p className="reg-mal">Anulada: {f.motivo_anulacion}</p>}
          </li>
        ))}
      </ul>
      {filas.length > VISIBLES && <button type="button" className="reg-enlace" onClick={() => setTodas(!todas)}>{todas ? "Ver menos" : `Ver las ${filas.length}`}</button>}
    </>
  );
}

export function PiezasAnotadas({ area, hoja, onAnular }: { area: AreaRegistro; hoja: Hoja; onAnular: ((p: Pieza) => void) | null }) {
  const paquete = area === "confeccion";
  return (
    <Lista titulo={paquete ? "Paquetes anotados" : "Bobinas anotadas"} vacio={paquete ? "Todavía no hay paquetes." : "Todavía no hay bobinas."} filas={hoja.piezas}
      nombre={p => nombrePieza(area, p)} valor={p => kg(p.peso_neto)} detalle={p => detallePieza(area, p)} aviso={p => revisarBolsas(hoja, p)} onAnular={onAnular} />
  );
}

export function BobinasUsadas({ hoja, onAnular }: { hoja: Hoja; onAnular: ((b: BobinaConfeccionada) => void) | null }) {
  return (
    <Lista titulo="Bobinas usadas" vacio="Todavía no hay bobinas." filas={hoja.bobinas} nombre={b => `Bobina ${b.bobina}`}
      valor={b => `${fmt(b.unidades, 0)} bolsas`} detalle={b => [b.peso === null ? "saldo de una bobina ya anotada" : `pesaba ${kg(b.peso)}`]} onAnular={onAnular} />
  );
}

export function CortesAnotados({ hoja, onAnular }: { hoja: Hoja; onAnular: ((c: Corte) => void) | null }) {
  return (
    <Lista titulo="Cortes anotados" vacio="Todavía no hay cortes." filas={hoja.cortes} nombre={c => `Bobina ${c.bobina}`} valor={c => kg(c.peso)} onAnular={onAnular}
      detalle={c => c.piezas.map(p => `sale N.º ${p.numero}: ${kg(p.peso_neto)}${p.etiquetado ? ", con etiqueta" : ""}${p.conforme ? "" : `, con defecto: ${p.defecto}`}`)} />
  );
}

export function DesperdiciosAparte({ filas, onAnular }: { filas: DesperdicioAparte[]; onAnular: ((d: DesperdicioAparte) => void) | null }) {
  if (!filas.length) return null;
  const titulo = `${mayuscula(DESPERDICIO)} anotado aparte`;
  return (
    <>
      <h2>{titulo}</h2>
      <ul className="reg-lista" aria-label={titulo}>
        {filas.map(d => (
          <li key={d.id} className={d.anulado ? "anulada" : undefined}>
            <div className="reg-fila">
              <b>{d.clasificacion}</b>
              <span>{fecha(d.fecha)} {hora(d.fecha)}</span>
              {!d.anulado && <strong>{fmt(d.cantidad, 2)} {d.unidad}</strong>}
              {onAnular && !d.anulado && <button type="button" className="reg-enlace" aria-label={`Anular ${d.clasificacion} de ${fmt(d.cantidad, 2)} ${d.unidad}`} onClick={() => onAnular(d)}>Anular</button>}
            </div>
            {d.anulado ? <p className="reg-mal">Anulado. {d.observaciones}</p> : <small>{[d.usuario, d.observaciones].filter(Boolean).join(" · ")}</small>}
          </li>
        ))}
      </ul>
    </>
  );
}

export function Totales({ area, totales: t }: { area: AreaRegistro; totales: Hoja["totales"] }) {
  const filas: Array<[string, string]> = [];
  if (t.kg_entrada !== null) filas.push(["Entró", kg(t.kg_entrada)]);
  filas.push([area === "confeccion" ? "Bolsas" : "Salió", kg(t.kg_neto)], [mayuscula(DESPERDICIO), kg(t.kg_scrap)]);
  if (t.kg_diferencia !== null) filas.push(["Diferencia", kg(t.kg_diferencia)]);
  if (pesa(t.kg_no_conforme)) filas.push(["Con defecto", kg(t.kg_no_conforme)]);
  if (area === "flexografia") filas.push(["Metros", fmt(t.metros, 0)]);
  if (area === "confeccion") filas.push(["Bolsas hechas", fmt(t.unidades_confeccionadas, 0)], ["Bolsas empaquetadas", fmt(t.unidades, 0)]);
  filas.push([area === "confeccion" ? "Paquetes" : "Bobinas", String(t.piezas)]);
  return <dl className="reg-totales" aria-label="Totales">{filas.map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}</dl>;
}
