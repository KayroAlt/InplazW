import { ArrowLeft, ArrowRight, Check } from "lucide-react";
import Button from "@/components/ui/Button";

type Props = {
  currentStep: number;
  totalSteps: number;
  onPrevious: () => void;
  onNext: () => void;
  lastStepLabel?: string;
  disabled?: boolean;
};

export default function OrdenTrabajoStepFooter({
  currentStep,
  totalSteps,
  onPrevious,
  onNext,
  lastStepLabel = "Finalizar",
  disabled = false,
}: Props) {
  const isFirst = currentStep === 0;
  const isLast = currentStep === totalSteps - 1;

  return (
    <div className="flex items-center gap-2">
      <Button variant="outline" onClick={onPrevious} disabled={isFirst || disabled}>
        <ArrowLeft className="h-4 w-4" />
        Anterior
      </Button>
      <div className="flex items-center gap-2">
        <span className="hidden text-xs text-muted-foreground sm:inline">
          Paso {currentStep + 1} de {totalSteps}
        </span>
        <Button onClick={onNext} disabled={disabled}>
          {isLast ? <Check className="h-4 w-4" /> : null}
          {isLast ? lastStepLabel : "Siguiente"}
          {!isLast ? <ArrowRight className="h-4 w-4" /> : null}
        </Button>
      </div>
    </div>
  );
}
