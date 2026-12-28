/** Barra de avance de un trabajo. */
export function Barra({ avance }: { avance: number | null | undefined }) {
  return <span className="reg-barra"><i style={{ width: `${Math.min(100, Math.max(0, avance ?? 0))}%` }} /></span>;
}
