import type { ReactNode } from "react";
import { Factory, Printer, Scissors, type LucideIcon } from "lucide-react";

type Props = {
  stepNumber: number;
  title: string;
  description: string;
  children: ReactNode;
};

function getAreaIcon(title: string): LucideIcon {
  const normalized = title.toLowerCase();

  if (normalized.includes("flexografía") || normalized.includes("flexografia")) {
    return Printer;
  }

  if (normalized.includes("confección") || normalized.includes("confeccion")) {
    return Scissors;
  }

  return Factory;
}

export default function OrdenTrabajoStepPanel({
  stepNumber,
  title,
  description,
  children,
}: Props) {
  const AreaIcon = getAreaIcon(title);

  return (
    <section className="space-y-4 rounded-2xl border border-blue-100 bg-white p-4 shadow-sm sm:p-5">
      <div className="flex items-start gap-3">
        <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border border-blue-100 bg-blue-50 text-blue-600">
          <AreaIcon className="h-5 w-5" strokeWidth={1.9} />
        </span>
        <div className="min-w-0 pt-0.5">
          <div className="flex flex-wrap items-center gap-2">
            <h3 className="font-semibold text-slate-800">{title}</h3>
            <span className="rounded-full bg-blue-50 px-2 py-0.5 text-[11px] font-semibold text-blue-700">
              Paso {stepNumber}
            </span>
          </div>
          <p className="mt-1 text-xs leading-relaxed text-slate-500 sm:text-sm">
            {description}
          </p>
        </div>
      </div>
      {children}
    </section>
  );
}
