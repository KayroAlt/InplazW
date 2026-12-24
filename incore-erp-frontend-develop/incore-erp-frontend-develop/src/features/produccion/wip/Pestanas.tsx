interface Props<T extends string> {
  nombre: string;
  vistas: ReadonlyArray<{ id: T; label: string }>;
  vista: T;
  onElegir: (id: T) => void;
}

export function Pestanas<T extends string>({ nombre, vistas, vista, onElegir }: Props<T>) {
  return (
    <nav className="mat-tabs" aria-label={nombre}>
      {vistas.map(v => (
        <button key={v.id} type="button" className={`pid-btn${v.id === vista ? " sel" : ""}`} aria-current={v.id === vista ? "page" : undefined} onClick={() => onElegir(v.id)}>{v.label}</button>
      ))}
    </nav>
  );
}
