/** Lo que hace Almacenes con una nota, dentro de su tarjeta: recibirla o no. Y aclarar lo que faltó en una de antes. */
import { useState } from "react";

import { alEnviar } from "../materiales/envio";
import { kilos } from "../materiales/materiales.model";
import { Botones, Falla, PedirPorQue } from "../materiales/piezas";
import { useTraspaso, type Hecho } from "../wip/traspaso";
import { wipApi } from "../wip/wip.api";
import { conKg } from "../wip/wip.model";
import type { Entrega, NotaNepa } from "../wip/wip.types";

interface DeFormulario {
  onHecho: (hecho: Hecho) => void;
  onCerrar: () => void;
}

export function FormRecibir({ nota: n, onHecho, onCerrar }: { nota: NotaNepa } & DeFormulario) {
  const envio = useTraspaso(onHecho);
  const [recibio, setRecibio] = useState("");
  const recibir = () => {
    if (!recibio.trim()) return envio.setError("Escribe quién recibió el producto.");
    envio.enviar(() => wipApi.recibirNota(n.id, recibio.trim()), `Almacenes recibió ${conKg(n.kg)}. Entrega cerrada.`);
  };
  return (
    <form className="mat-formulario" onSubmit={alEnviar(recibir)}>
      <h3>Recibir la nota completa</h3>
      <p className="reg-nota">Cuenta los bultos y mira el peso. Si algo no coincide, cancela y toca «No recibir». Queda autorizada con tu usuario.</p>
      <label className="eje-campo"><span>¿Quién recibió el producto?</span><input className="pid-input" maxLength={150} autoFocus value={recibio} onChange={e => setRecibio(e.target.value)} /></label>
      <Falla texto={envio.error} />
      <Botones texto="Autorizar y recibir" ocupado={envio.ocupado} onCerrar={onCerrar} cerrar="Cancelar" />
    </form>
  );
}

export function FormNoRecibir({ nota: n, onHecho, onCerrar }: { nota: NotaNepa } & DeFormulario) {
  const envio = useTraspaso(onHecho);
  return (
    <PedirPorQue
      titulo={`No recibir ${n.numero}`} nota={`No entra nada a Almacenes. Todo sigue en ${n.origen}, listo para otra nota.`}
      opciones={["No coincide con la nota", "Sin etiqueta", "Producto equivocado", "Bultos dañados"]} boton="Confirmar que no se recibe" envio={envio} onCerrar={onCerrar}
      onEnviar={motivo => envio.enviar(() => wipApi.noRecibirNota(n.id, motivo), `${n.numero} no se recibió. El producto sigue en ${n.origen}.`)}
    />
  );
}

/** Qué pasó con los kg que Almacenes no recibió. */
export function FormAclarar({ entrega: e, onHecho, onCerrar }: { entrega: Entrega } & DeFormulario) {
  const envio = useTraspaso(onHecho);
  const [resultado, setResultado] = useState<"retornada" | "baja" | null>(null);
  const [nota, setNota] = useState("");
  const falta = `${kilos(e.kg_diferencia ?? 0)} kg`;
  const opciones = [
    ["retornada", `Están en ${e.origen}`, "Vuelven a quedar listos para entregar."],
    ["baja", "No van a aparecer", "Se perdieron o fue error de peso. Se dan de baja y no se puede deshacer."],
  ] as const;
  const guardar = () => {
    const falla = !resultado ? `Elige qué pasó con los ${falta}.` : !nota.trim() ? "Escribe la explicación." : null;
    if (falla) return envio.setError(falla);
    envio.enviar(() => wipApi.aclarar(e.id, resultado!, nota.trim()), resultado === "baja" ? `${falta} de ${e.numero} se dieron de baja.` : `${falta} de ${e.numero} volvieron a ${e.origen}.`);
  };
  return (
    <form className="mat-formulario" onSubmit={alEnviar(guardar)}>
      <fieldset className="wip-opciones">
        <legend>¿Dónde están los {falta}?</legend>
        {opciones.map(([valor, titulo, detalle]) => (
          <label key={valor}>
            <input type="radio" name={`resultado-${e.id}`} checked={resultado === valor} onChange={() => setResultado(valor)} />
            <span><b>{titulo}</b><small>{detalle}</small></span>
          </label>
        ))}
      </fieldset>
      <label className="eje-campo"><span>Explicación</span><input className="pid-input" maxLength={255} value={nota} onChange={ev => setNota(ev.target.value)} /></label>
      <Falla texto={envio.error} />
      <Botones texto="Guardar" ocupado={envio.ocupado} onCerrar={onCerrar} cerrar="Cancelar" />
    </form>
  );
}
