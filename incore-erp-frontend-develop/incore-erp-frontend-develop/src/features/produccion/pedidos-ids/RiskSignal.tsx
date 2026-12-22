import type { Riesgo } from "./pedidos-ids.model";

interface RiskSignalProps {
  riesgo: Exclude<Riesgo, "closed">;
  label: string;
  size?: "md" | "sm";
}

/** Triángulo de alerta del prototipo (mismo trazo SVG). */
export function RiskSignal({ riesgo, label, size = "md" }: RiskSignalProps) {
  return (
    <span className={`pid-signal ${riesgo}${size === "sm" ? " sm" : ""}`} role="img" aria-label={label} title={label}>
      <svg viewBox="0 0 24 24" aria-hidden="true">
        <path d="M10.3 3.7a1.9 1.9 0 0 1 3.4 0l9 16a1.7 1.7 0 0 1-1.5 2.5H2.8a1.7 1.7 0 0 1-1.5-2.5z" fill="currentColor" />
        <path d="M12 9v5.4" stroke="white" strokeWidth="2.3" strokeLinecap="round" />
        <circle cx="12" cy="17.7" r="1.25" fill="white" />
      </svg>
    </span>
  );
}
