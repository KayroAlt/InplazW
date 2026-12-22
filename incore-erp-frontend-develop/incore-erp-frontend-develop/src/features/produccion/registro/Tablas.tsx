import type { ReactNode } from "react";

import { fmt } from "../programacion/programacion.model";
import { fecha, hora } from "./registro.model";
import type { AreaRegistro, BobinaConfeccionada, Corte, Hoja, Pieza } from "./registro.types";

type Fila = Pieza | BobinaConfeccionada | Corte;
interface Columna<T> {
  titulo: string;
  izquierda?: boolean;
  valor: (fila: T) => ReactNode;
}

const kg = (valor: string | null) => (valor === null ? "—" : fmt(valor, 2));
const horas = <T extends Fila>(): Columna<T>[] => [
  { titulo: "Fecha", izquierda: true, valor: f => fecha(f.hora_fin) },
  { titulo: "Inicio", izquierda: true, valor: f => hora(f.hora_inicio) || "—" },
  { titulo: "Final", izquierda: true, valor: f => hora(f.hora_fin) },
  { titulo: "Operador(es)", izquierda: true, valor: f => f.operadores },
];
const scrap = <T extends Fila>(): Columna<T>[] => [
  { titulo: "Scrap kg", valor: f => kg(f.scrap_kg) },
  { titulo: "Motivo", izquierda: true, valor: f => f.scrap_motivo || "—" },
];

const PIEZAS: Record<Exclude<AreaRegistro, "refilado">, Columna<Pieza>[]> = {
  extrusion: [
    { titulo: "N.º", valor: p => String(p.numero) }, ...horas<Pieza>(),
    { titulo: "Bruto kg", valor: p => kg(p.peso_bruto) }, { titulo: "Conos", valor: p => kg(p.peso_cono) },
    { titulo: "Forros", valor: p => kg(p.peso_forro) }, { titulo: "Neto kg", valor: p => kg(p.peso_neto) },
    { titulo: "Etiq.", valor: p => (p.etiquetado ? "✓" : "—") }, ...scrap<Pieza>(),
  ],
  flexografia: [
    { titulo: "Bobina", valor: p => p.bobina_entrada || "—" }, ...horas<Pieza>(),
    { titulo: "Entrada kg", valor: p => kg(p.peso_entrada) }, { titulo: "Metros", valor: p => (p.metros === null ? "—" : fmt(p.metros, 0)) },
    { titulo: "Bruto kg", valor: p => kg(p.peso_bruto) }, { titulo: "Neto kg", valor: p => kg(p.peso_neto) },
    { titulo: "Etiq.", valor: p => (p.etiquetado ? "✓" : "—") }, ...scrap<Pieza>(),
  ],
  confeccion: [
    { titulo: "Paquete", valor: p => String(p.numero) }, ...horas<Pieza>(),
    { titulo: "Bolsas", valor: p => (p.unidades === null ? "—" : fmt(p.unidades, 0)) }, { titulo: "Neto kg", valor: p => kg(p.peso_neto) },
  ],
};
const BOBINAS: Columna<BobinaConfeccionada>[] = [
  { titulo: "Bobina", valor: b => b.bobina }, ...horas<BobinaConfeccionada>(),
  { titulo: "Peso kg", valor: b => (b.peso === null ? "Saldo" : kg(b.peso)) }, { titulo: "Bolsas", valor: b => fmt(b.unidades, 0) },
  ...scrap<BobinaConfeccionada>(),
];
const CORTES: Columna<Corte>[] = [
  { titulo: "Bobina", valor: c => c.bobina }, ...horas<Corte>(),
  { titulo: "Entrada kg", valor: c => kg(c.peso) },
  {
    titulo: "Bobinas que salen",
    izquierda: true,
    valor: c => c.piezas.map(p => (
      <div key={p.id}>
        N.º {p.numero}: <b>{kg(p.peso_neto)} kg</b>{p.etiquetado && " · etiquetada"}{!p.conforme && ` · no conforme: ${p.defecto}`}
      </div>
    )),
  },
  ...scrap<Corte>(),
];

function Tabla<T extends Fila>({ titulo, vacio, columnas, filas, onAnular }: {
  titulo: string;
  vacio: string;
  columnas: Columna<T>[];
  filas: T[];
  onAnular: ((fila: T) => void) | null;
}) {
  if (!filas.length) return <p className="pid-empty">{vacio}</p>;
  return (
    <div className="pid-scroll">
      <table className="pid-table prg-table" aria-label={titulo}>
        <thead><tr>{columnas.map(c => <th key={c.titulo} className={c.izquierda ? "left" : undefined}>{c.titulo}</th>)}<th className="left">Notas</th><th /></tr></thead>
        <tbody>
          {filas.map(f => (
            <tr key={f.id} className={f.anulada ? "reg-anulada" : undefined}>
              {columnas.map(c => <td key={c.titulo} className={c.izquierda ? "left" : undefined}>{c.valor(f)}</td>)}
              <td className="left reg-notas">
                {f.anulada && <b>Anulada: {f.motivo_anulacion}. </b>}
                {"conforme" in f && !f.conforme && <b>No conforme: {f.defecto}. </b>}
                {f.observaciones}
              </td>
              <td>{onAnular && !f.anulada && <button type="button" className="pid-link" onClick={() => onAnular(f)}>Anular</button>}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function TablaPiezas({ area, hoja, onAnular }: { area: keyof typeof PIEZAS; hoja: Hoja; onAnular: ((p: Pieza) => void) | null }) {
  const paquete = area === "confeccion";
  return <Tabla titulo={paquete ? "Paquetes" : "Bobinas"} vacio={paquete ? "Todavía no hay paquetes." : "Todavía no hay bobinas."} columnas={PIEZAS[area]} filas={hoja.piezas} onAnular={onAnular} />;
}

export function TablaBobinas({ hoja, onAnular }: { hoja: Hoja; onAnular: ((b: BobinaConfeccionada) => void) | null }) {
  return <Tabla titulo="Bobinas confeccionadas" vacio="Todavía no hay bobinas." columnas={BOBINAS} filas={hoja.bobinas} onAnular={onAnular} />;
}

export function TablaCortes({ hoja, onAnular }: { hoja: Hoja; onAnular: ((c: Corte) => void) | null }) {
  return <Tabla titulo="Cortes" vacio="Todavía no hay cortes." columnas={CORTES} filas={hoja.cortes} onAnular={onAnular} />;
}

/** Pie de la hoja. */
export function Totales({ area, totales: t }: { area: AreaRegistro; totales: Hoja["totales"] }) {
  const filas: Array<[string, string]> = [];
  if (t.kg_entrada !== null) filas.push(["Peso de bobinas", `${fmt(t.kg_entrada, 2)} kg`]);
  filas.push([area === "confeccion" ? "Peso de bolsas" : "Peso neto", `${fmt(t.kg_neto, 2)} kg`], ["Scrap", `${fmt(t.kg_scrap, 2)} kg`]);
  if (t.kg_diferencia !== null) filas.push(["Diferencia", `${fmt(t.kg_diferencia, 2)} kg`]);
  if (Number(t.kg_no_conforme) > 0) filas.push(["No conforme", `${fmt(t.kg_no_conforme, 2)} kg`]);
  if (area === "flexografia") filas.push(["Metros", fmt(t.metros, 0)]);
  if (area === "confeccion") filas.push(["Confeccionadas", `${fmt(t.unidades_confeccionadas, 0)} bolsas`], ["Empaquetadas", `${fmt(t.unidades, 0)} bolsas`]);
  filas.push([area === "confeccion" ? "Paquetes" : area === "refilado" ? "Bobinas que salen" : "Bobinas", String(t.piezas)]);
  return <dl className="reg-totales" aria-label="Totales">{filas.map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}</dl>;
}
