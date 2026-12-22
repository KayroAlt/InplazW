import { fmt, fmtBs, fmtPct } from "../programacion.model";

export interface ResumenValores {
  ids: number;
  kgPlan: number;
  kgProc: number;
  kgSaldo: number;
  monto: number;
  montoParcial: boolean;
  cumplimiento: number | null;
  area?: {
    idsPendientes: number;
    kgObjetivo: number;
    kgPendientes: number;
    kgLibres: number;
  };
}

export function ResumenKpis({ valores, integral = false }: { valores: ResumenValores; integral?: boolean }) {
  const kpis: Array<[string, string]> = [
    ["ID programados", String(valores.ids)],
    [integral ? "Kg carga de procesos" : "Kg plan", fmt(valores.kgPlan)],
    ["Kg procesados · plan", fmt(valores.kgProc)],
    ["Kg para producir · plan", fmt(valores.kgSaldo)],
    ["Monto comprometido Bs", `${fmtBs(valores.monto)}${valores.montoParcial ? "*" : ""}`],
    ["Cumplimiento plan", fmtPct(valores.cumplimiento)],
  ];
  if (valores.area) {
    kpis.push(
      ["ID pendientes área", String(valores.area.idsPendientes)],
      ["Kg objetivo cartera", fmt(valores.area.kgObjetivo)],
      ["Kg pendientes área", fmt(valores.area.kgPendientes)],
      ["Kg libres por asignar", fmt(valores.area.kgLibres)],
    );
  }
  return (
    <section aria-label="Resumen de programación">
      <h3 className="prg-kpi-title">Resumen de programación</h3>
      <div className="prg-kpis">
        {kpis.map(([label, value]) => (
          <div key={label} className="prg-kpi">
            <small>{label}</small>
            <b>{value}</b>
          </div>
        ))}
      </div>
    </section>
  );
}
