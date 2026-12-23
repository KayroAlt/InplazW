import { Link } from "react-router-dom";

import type { Operacion } from "../ejecucion.types";

/** Extrusión no empieza sin mezcla recibida: dice qué falta y lleva a recibirla. */
export function AvisoMezcla({ mezcla }: { mezcla: Operacion["mezcla"] }) {
  if (!mezcla?.impide_iniciar) return null;
  return (
    <div className="pid-banner prg-banner-edit">
      {mezcla.impide_iniciar} <Link className="pid-link" to="/produccion/materiales?vista=distribucion">Ir a Distribución</Link>
    </div>
  );
}
