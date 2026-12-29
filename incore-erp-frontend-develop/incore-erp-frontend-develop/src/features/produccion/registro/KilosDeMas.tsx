/** Avisos de cantidades que no cierran: más kilos de los recibidos, o bolsas que no van con el peso. Solo avisan: se puede guardar igual. */
import { Link } from "react-router-dom";

import { fmt, num } from "../programacion/programacion.model";
import { bolsasEsperadas, DESPERDICIO, kilosDeMas } from "./registro.model";
import type { Hoja } from "./registro.types";

const kg = (valor: number) => `${fmt(valor, 2)} kg`;

/** «Flexografía recibió 100,00 kg». Si pasó parte a otra área sin trabajar, dice con cuánto se quedó. */
function recibio({ operacion: o }: Hoja, material: number) {
  return `${o.etapa} ${material < num(o.wip.recibido) ? "se quedó con" : "recibió"} ${kg(material)}`;
}

/** Lo ya guardado. */
export function KilosDeMas({ hoja }: { hoja: Hoja }) {
  const x = kilosDeMas(hoja);
  if (!x) return null;
  const enCamino = num(hoja.operacion.wip.por_recibir);
  return (
    <section className="reg-demas" role="status" aria-label="Kilos de más">
      <b>Hay {kg(x.demas)} anotados de más</b>
      <p>{recibio(hoja, x.material)} y lleva anotados {kg(x.anotado)}, contando el {DESPERDICIO}. {enCamino > 0
        ? <>Hay {kg(enCamino)} en camino: <Link className="pid-link" to="/produccion/wip">confirma si ya llegaron</Link>.</>
        : "Revisa si algún peso está mal anotado."}</p>
    </section>
  );
}

/** Lo que se está escribiendo: aparece antes de guardar. */
export function SePasaria({ hoja, sumar }: { hoja: Hoja; sumar: number }) {
  const x = sumar > 0 ? kilosDeMas(hoja, sumar) : null;
  if (!x) return null;
  return (
    <div className="reg-demas" role="status" aria-label="Se pasa de lo recibido">
      <b>Con esto quedan {kg(x.demas)} de más</b>
      <p>{recibio(hoja, x.material)} y quedarían anotados {kg(x.anotado)}, contando el {DESPERDICIO}. Revisa el peso; si está bien, guarda igual.</p>
    </div>
  );
}

/** Confección: el avance se cuenta en bolsas, así que un cero de más da el trabajo por terminado. */
export function BolsasRaras({ hoja, neto, bolsas }: { hoja: Hoja; neto: number; bolsas: number }) {
  const esperadas = bolsasEsperadas(hoja, neto, bolsas);
  if (!esperadas) return null;
  return (
    <div className="reg-demas" role="status" aria-label="Las bolsas no van con el peso">
      <b>¿Son {fmt(bolsas, 0)} bolsas?</b>
      <p>En {kg(neto)} entran unas {fmt(esperadas, 0)}. Revisa las bolsas y el peso; si están bien, guarda igual.</p>
    </div>
  );
}
