import { Check, Factory, Printer, Scissors, type LucideIcon } from "lucide-react";
export type OrdenTrabajoStep = {
  id: string;
  label: string;
  description: string;
};

type Props = {
  steps: OrdenTrabajoStep[];
  currentStep: number;
  onStepChange: (index: number) => void;
};

const stepIcons: Record<string, LucideIcon> = {
  extrusion: Factory,
  flexografia: Printer,
  confeccion: Scissors,
};

export default function OrdenTrabajoStepper({
  steps,
  currentStep,
  onStepChange,
}: Props) {
  return (
    <nav aria-label="Progreso de fabricación" className="w-full">
      <ol className="flex w-full items-start">
        {steps.map((step, index) => {
          const completed = index < currentStep;
          const active = index === currentStep;
          const Icon = stepIcons[step.id] ?? Factory;

          return (
            <li key={step.id} className="flex min-w-0 flex-1 items-start">
              <div className="flex w-full flex-col items-center">
                <div className="flex w-full items-center">
                  {index > 0 && (
                    <span
                      aria-hidden="true"
                      className={`h-0.5 flex-1 transition-colors ${
                        completed || active ? "bg-blue-600" : "bg-slate-200"
                      }`}
                    />
                  )}

                  <button
                    type="button"
                    disabled={!completed}
                    onClick={() => onStepChange(index)}
                    aria-current={active ? "step" : undefined}
                    aria-label={`Paso ${index + 1}: ${step.label}${
                      completed ? ", volver a este paso" : ""
                    }`}
                    className={`
                      flex h-11 w-11 shrink-0 items-center justify-center
                      rounded-2xl border transition-all duration-200
                      focus-visible:outline-none focus-visible:ring-2
                      focus-visible:ring-blue-500 focus-visible:ring-offset-2
                      ${
                        completed
                          ? "cursor-pointer border-blue-600 bg-blue-600 text-white shadow-sm hover:bg-blue-700"
                          : active
                            ? "border-blue-600 bg-blue-50 text-blue-700 shadow-sm ring-4 ring-blue-100"
                            : "cursor-not-allowed border-slate-200 bg-slate-50 text-slate-400"
                      }
                    `}
                  >
                    {completed ? (
                      <Check className="h-5 w-5" strokeWidth={2.5} />
                    ) : (
                      <Icon className="h-5 w-5" strokeWidth={1.9} />
                    )}
                  </button>

                  {index < steps.length - 1 && (
                    <span
                      aria-hidden="true"
                      className={`h-0.5 flex-1 transition-colors ${
                        completed ? "bg-blue-600" : "bg-slate-200"
                      }`}
                    />
                  )}
                </div>

                <div className="mt-2 max-w-full px-1 text-center">
                  <p
                    className={`text-xs font-semibold transition-colors sm:text-sm ${
                      active
                        ? "text-blue-700"
                        : completed
                          ? "text-slate-700"
                          : "text-slate-400"
                    }`}
                  >
                    {step.label}
                  </p>
                  <p className="mt-1 hidden text-xs text-slate-500 md:block">
                    {step.description}
                  </p>
                </div>
              </div>
            </li>
          );
        })}
      </ol>
    </nav>
  );
}
