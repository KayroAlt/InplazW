/** Lo que se hace con una NEPA, dentro de su tarjeta: entregar, recibir, rechazar o aclarar lo que faltó. */
import { useState } from "react";

import { alEnviar, errorKg } from "../materiales/envio";
import { kilos, leerKilos } from "../materiales/materiales.model";
import { Botones, CampoKg, Falla, Nota, PedirPorQue } from "../materiales/piezas";
import { num } from "../programacion/programacion.model";
import { useTraspaso, type Hecho } from "../wip/traspaso";
import { wipApi } from "../wip/wip.api";
import { leerBultos, textoBultos, unidadBultos } from "../wip/wip.model";
import type { Entrega, ListoNepa } from "../wip/wip.types";

interface DeFormulario {
  onHecho: (hecho: Hecho) => void;
  onCerrar: () => void;
}
interface DeNota extends DeFormulario {
  entrega: Entrega;
}

export function FormEntregar({ listo, onHecho, onCerrar }: { listo: ListoNepa } & DeFormulario) {
  const envio = useTraspaso(onHecho);
  const maximo = listo.kg === null ? null : num(listo.kg);
  const [cantidad, setCantidad] = useState(maximo === null ? "" : kilos(maximo));
  const [escritos, setEscritos] = useState<string | null>(null);
  const [calidad, setCalidad] = useState("");
  const [nota, setNota] = useState("");
  const unidad = unidadBultos(listo.origen);
  const kg = leerKilos(cantidad);
  // Si va todo, son los que ya anotó el área. Con una parte no se sabe cuáles van.
  const anotados = kg !== null && kg === maximo ? listo.paquetes : null;
  const bultos = escritos ?? (anotados ? String(anotados) : "");
  const queda = kg !== null && maximo !== null ? Math.round((maximo - kg) * 100) / 100 : 0;

  const entregar = () => {
    const cuantos = bultos.trim() ? leerBultos(bultos) : undefined;
    const falla = errorKg(kg, maximo ?? Infinity)
      ?? (cuantos === null ? `Escribe cuántos ${unidad} son con un número entero, o deja el campo vacío.`
        : listo.requiere_visto_bueno && !calidad.trim() ? "Escribe quién de Calidad dio el visto bueno." : null);
    if (falla) return envio.setError(falla);
    envio.enviar(() => wipApi.entregar({
      operacion: listo.operacion, kg: kg!.toFixed(2), calidad_por: listo.requiere_visto_bueno ? calidad.trim() : "", observaciones: nota.trim(),
      ...(cuantos && { bultos: cuantos }),
      ...(listo.area_origen != null && { area_origen: listo.area_origen }),
    }), `${kilos(kg!)} kg de ${listo.orden_produccion.numero} van en camino. Falta que Almacenes los reciba.`);
  };

  return (
    <form className="mat-formulario" onSubmit={alEnviar(entregar)}>
      <h3>¿Cuánto entregas a Almacenes?</h3>
      <CampoKg label={maximo === null ? "Kg que marca la balanza" : "Kg que entregas"} foco={maximo === null} valor={cantidad} onChange={setCantidad} />
      {queda > 0 && <p className="reg-nota">Quedan {kilos(queda)} kg para otra entrega.</p>}
      <CampoKg label={`Cuántos ${unidad} (opcional)`} unidad={unidad} valor={bultos} onChange={setEscritos} />
      {anotados && escritos === null && <p className="reg-nota">Es lo que anotó {listo.origen}. Cámbialo si no coincide.</p>}
      {listo.requiere_visto_bueno
        ? <label className="eje-campo"><span>¿Quién de Calidad dio el visto bueno?</span><input className="pid-input" maxLength={150} value={calidad} onChange={e => setCalidad(e.target.value)} /></label>
        : <p className="reg-nota">Calidad ya aprobó este producto.</p>}
      <Nota valor={nota} onChange={setNota} />
      <Falla texto={envio.error} />
      <Botones texto="Entregar" ocupado={envio.ocupado} onCerrar={onCerrar} cerrar="Cancelar" />
    </form>
  );
}

export function FormRecibir({ entrega: e, onHecho, onCerrar }: DeNota) {
  const envio = useTraspaso(onHecho);
  const bultos = textoBultos(e);
  const kg = num(e.kg);
  return (
    <div className="mat-formulario">
      <h3>¿Llegaron los {kilos(kg)} kg?</h3>
      <p className="reg-nota">{bultos ? `Cuenta ${bultos} y mira el peso.` : "Mira el peso antes de confirmar."}</p>
      <Falla texto={envio.error} />
      <div className="dia-botones">
        <button type="button" className="reg-boton verde" disabled={envio.ocupado} onClick={() => envio.enviar(() => wipApi.recibir(e.id, kg.toFixed(2), ""), `Almacenes recibió ${kilos(kg)} kg de ${e.orden_produccion.numero}.`)}>
          {envio.ocupado ? "Guardando…" : "Sí, llegó todo"}
        </button>
        <button type="button" className="reg-boton" disabled={envio.ocupado} onClick={onCerrar}>Cancelar</button>
      </div>
    </div>
  );
}

export function FormLlegoMenos({ entrega: e, onHecho, onCerrar }: DeNota) {
  const envio = useTraspaso(onHecho);
  const [cantidad, setCantidad] = useState("");
  const enviado = num(e.kg);
  const kg = leerKilos(cantidad);
  const faltan = kg !== null && kg > 0 && kg < enviado ? kilos(enviado - kg) : null;
  const recibir = (motivo: string) => {
    if (kg === null || kg <= 0) return envio.setError("Escribe cuántos kg llegaron. Si no llegó nada, cierra esto y toca «Rechazar».");
    if (kg >= enviado) return envio.setError(`Debe ser menos de ${kilos(enviado)} kg. Si llegó todo, cierra esto y toca «Recibir».`);
    envio.enviar(() => wipApi.recibir(e.id, kg.toFixed(2), motivo), `Almacenes recibió ${kilos(kg)} kg. Faltan ${faltan} kg por aclarar.`);
  };
  return (
    <PedirPorQue titulo="¿Cuánto llegó?" opciones={["Falta un bulto", "La balanza marca distinto", "Bulto dañado"]} boton="Confirmar" envio={envio} onEnviar={recibir} onCerrar={onCerrar}>
      <CampoKg label="Kg que llegaron" foco valor={cantidad} onChange={setCantidad} />
      <p className="reg-nota">{faltan ? `Faltan ${faltan} kg. Quedan por aclarar con ${e.origen}.` : `Te entregaron ${kilos(enviado)} kg.`}</p>
    </PedirPorQue>
  );
}

export function FormRechazar({ entrega: e, onHecho, onCerrar }: DeNota) {
  const envio = useTraspaso(onHecho);
  const kg = kilos(e.kg);
  return (
    <PedirPorQue
      titulo={`Rechazar los ${kg} kg`} nota={`Vuelven a ${e.origen} y quedan otra vez listos para entregar.`} opciones={["Sin etiqueta", "Producto equivocado", "Bultos dañados"]}
      boton="Rechazar" envio={envio} onCerrar={onCerrar}
      onEnviar={motivo => envio.enviar(() => wipApi.devolver(e.id, motivo), `Almacenes rechazó ${e.numero}. Los ${kg} kg volvieron a ${e.origen}.`)}
    />
  );
}

/** Qué pasó con los kg que Almacenes no recibió. */
export function FormAclarar({ entrega: e, onHecho, onCerrar }: DeNota) {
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
