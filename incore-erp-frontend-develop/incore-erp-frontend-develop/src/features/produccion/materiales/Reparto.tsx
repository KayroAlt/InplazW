import { fmt, num } from "../programacion/programacion.model";
import { costoMezcla, kilos, repartir } from "./materiales.model";

/** Reparto por carga: una columna por carga. */
export function TablaReparto({ filas, cargas, veCostos }: {
  filas: Array<{ nombre: string; porcentaje: string; costo_kg: string | null }>;
  cargas: Array<{ titulo: string; kg: number }>;
  veCostos: boolean;
}) {
  const porcentajes = filas.map(f => num(f.porcentaje));
  const columnas = cargas.map(c => repartir(c.kg, porcentajes));
  const total = cargas.reduce((s, c) => s + c.kg, 0);
  const costo = costoMezcla(filas);
  return (
    <div className="pid-scroll">
      <table className="pid-table prg-table mat-reparto">
        <thead><tr><th className="left">Materia prima</th><th>%</th><th>Total kg</th>{veCostos && <><th>Bs/kg</th><th>Total Bs</th></>}{cargas.map(c => <th key={c.titulo}>{c.titulo}</th>)}</tr></thead>
        <tbody>
          {filas.map((f, i) => {
            const suma = columnas.reduce((s, c) => s + c[i], 0);
            return (
              <tr key={f.nombre}>
                <td className="left">{f.nombre}</td><td>{fmt(f.porcentaje, num(f.porcentaje) % 1 ? 3 : 0)}%</td><td className="mat-total">{kilos(suma)}</td>
                {veCostos && <><td>{fmt(f.costo_kg, 4)}</td><td>{f.costo_kg === null ? "—" : fmt(suma * num(f.costo_kg), 2)}</td></>}
                {columnas.map((c, j) => <td key={cargas[j].titulo}>{kilos(c[i])}</td>)}
              </tr>
            );
          })}
        </tbody>
        <tfoot>
          <tr className="prg-total">
            <td className="left">TOTAL</td><td>100%</td><td>{kilos(total)}</td>
            {veCostos && <><td>{fmt(costo, 4)}</td><td>{costo === null ? "—" : fmt(total * costo, 2)}</td></>}
            {cargas.map(c => <td key={c.titulo}>{kilos(c.kg)}</td>)}
          </tr>
        </tfoot>
      </table>
    </div>
  );
}
