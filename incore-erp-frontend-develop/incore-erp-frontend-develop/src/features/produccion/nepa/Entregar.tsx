/** Lo que un área entrega a Almacenes en una nota: se marcan uno o más ID y se escriben sus tres cantidades. */
import { useState } from "react";
import { Link } from "react-router-dom";

import { alEnviar } from "../materiales/envio";
import { kilos } from "../materiales/materiales.model";
import { Botones, Falla } from "../materiales/piezas";
import { num } from "../programacion/programacion.model";
import { useTraspaso, type Hecho } from "../wip/traspaso";
import { wipApi } from "../wip/wip.api";
import { conKg } from "../wip/wip.model";
import type { DatosNota, ListoNepa } from "../wip/wip.types";
import { clienteYPedido, conUnidades, MAXIMO_ID, plazo, revisar, textoUnidades, todo, type Renglon } from "./nepa.model";

const CAMPOS: Array<[campo: keyof Renglon, label: string]> = [["unidades", "Unidades"], ["kg", "Kg"], ["bultos", "UFE"]];

const claveListo = (l: ListoNepa) => `${l.operacion}-${l.area_origen ?? ""}`;

/** Dónde se corrige lo anotado: lo que está de paso, en WIP; lo demás, en su etapa. */
const dondeCorregir = (l: ListoNepa) => (l.area_origen != null ? "/produccion/wip" : `/produccion/ejecucion?id=${l.orden_produccion.id}`);

function disponible(l: ListoNepa): string {
  const partes = [l.unidades !== null && textoUnidades(l.unidades, l.origen), l.kg === null ? "se pesa al entregar" : conKg(l.kg), l.bultos !== null && `${kilos(l.bultos)} UFE`];
  return partes.filter(Boolean).join(", ");
}

export function EntregarArea({ area, listos, hoy, puede, abierta, onAbrir, onCerrar, onHecho }: {
  area: string;
  listos: ListoNepa[];
  hoy: string;
  puede: boolean;
  /** Se arma una nota a la vez. */
  abierta: boolean;
  onAbrir: () => void;
  onCerrar: () => void;
  onHecho: (hecho: Hecho) => void;
}) {
  const envio = useTraspaso(onHecho);
  const [marcados, setMarcados] = useState<Record<string, Renglon>>({});
  const [calidad, setCalidad] = useState("");
  const [observaciones, setObservaciones] = useState("");
  // Lo que otra persona ya entregó desaparece de la lista.
  const elegidos = abierta ? listos.filter(l => marcados[claveListo(l)]) : [];
  const lineas = elegidos.map(l => revisar(l, marcados[claveListo(l)]).linea);
  const pideCalidad = elegidos.some(l => l.requiere_visto_bueno);

  const cambiar = (l: ListoNepa, renglon: Renglon | null) => {
    envio.setError("");
    const nuevos = abierta ? { ...marcados } : {};
    if (renglon) nuevos[claveListo(l)] = renglon;
    else delete nuevos[claveListo(l)];
    setMarcados(nuevos);
    if (Object.keys(nuevos).length) onAbrir();
    else onCerrar();
  };

  const entregar = () => {
    const datos: DatosNota["lineas"] = [];
    if (elegidos.length > MAXIMO_ID) return envio.setError(`Una nota lleva hasta ${MAXIMO_ID} ID, como el talonario. Haz otra con el resto.`);
    for (const l of elegidos) {
      const { linea, corregir } = revisar(l, marcados[claveListo(l)]);
      if (corregir) return envio.setError(`${l.orden_produccion.numero} no coincide con lo anotado. Corrígelo antes de entregar.`);
      if (!linea) return envio.setError(`Completa las tres cantidades de ${l.orden_produccion.numero}. Unidades y UFE van sin decimales.`);
      datos.push({ operacion: l.operacion, ...(l.area_origen != null && { area_origen: l.area_origen }), ...linea });
    }
    if (pideCalidad && !calidad.trim()) return envio.setError("Escribe quién de Calidad dio el visto bueno.");
    envio.enviar(
      () => wipApi.emitirNota({ lineas: datos, calidad_por: pideCalidad ? calidad.trim() : "", observaciones: observaciones.trim() }),
      `${datos.length === 1 ? `${elegidos[0].orden_produccion.numero} va` : `${datos.length} ID van`} en camino con ${conKg(datos.reduce((s, l) => s + Number(l.kg), 0))}. Falta que Almacenes reciba la nota.`,
    );
  };

  return (
    <form className={`pid-card mat-tarjeta dia-maquina${abierta ? " sel" : ""}`} aria-label={`Entregar de ${area}`} onSubmit={alEnviar(entregar)}>
      <div className="reg-linea"><b className="mat-nombre">{area}</b><span className="reg-nota">{listos.length} ID con producto listo</span></div>
      {listos.map(l => {
        const clave = claveListo(l);
        const renglon = abierta ? marcados[clave] : undefined;
        const revision = renglon && revisar(l, renglon);
        const fecha = plazo(l.fecha_entrega, hoy);
        const { numero } = l.orden_produccion;
        return (
          <div key={clave} className={`nepa-id${renglon ? " sel" : ""}`}>
            <label className="nepa-marcar">
              {puede && <input type="checkbox" aria-label={`Entregar ${numero}`} checked={Boolean(renglon)} onChange={() => cambiar(l, renglon ? null : todo(l))} />}
              <span>
                <span className="reg-linea"><span><b>{numero}</b> · {l.producto || "Producto"}</span><span className={`pid-badge ${fecha.tono}`}>{fecha.texto}</span></span>
                <small className="mat-nota">{clienteYPedido(l)}</small>
                <span>Listo: <b>{disponible(l)}</b></span>
                <small className="mat-nota">{l.area_origen != null ? `Está fuera de la ruta: ${l.motivo.toLowerCase()}` : l.terminado ? "Terminado, se entrega todo" : "ID abierto, admite entrega parcial"}</small>
              </span>
            </label>
            {renglon && (
              <>
                <div className="nepa-campos">
                  {CAMPOS.map(([campo, label]) => (
                    <label key={campo} className="eje-campo">
                      <span>{label}</span>
                      <input
                        className="pid-input" inputMode={campo === "kg" ? "decimal" : "numeric"} autoComplete="off" aria-label={`${label} de ${numero}`} value={renglon[campo]}
                        onChange={e => cambiar(l, campo === "unidades" ? conUnidades(l, renglon, e.target.value) : { ...renglon, [campo]: e.target.value })}
                      />
                    </label>
                  ))}
                </div>
                {revision?.queda && <p className="nepa-queda">{revision.queda}</p>}
                {revision?.corregir && <p className="nepa-corregir"><b>No coincide con lo anotado.</b> {revision.corregir} <Link className="pid-link" to={dondeCorregir(l)}>{l.area_origen != null ? "Ir a WIP" : `Corregir ${numero}`}</Link></p>}
              </>
            )}
          </div>
        );
      })}
      {elegidos.length > 0 && (
        <div className="mat-formulario">
          {lineas.length > 1 && lineas.every(Boolean) && <p>Van <b>{lineas.length} ID</b> con <b>{conKg(lineas.reduce((s, l) => s + num(l!.kg), 0))}</b> y <b>{kilos(lineas.reduce((s, l) => s + l!.bultos, 0))} UFE</b> en una sola nota.</p>}
          {pideCalidad
            ? <label className="eje-campo"><span>¿Quién de Calidad dio el visto bueno?</span><input className="pid-input" maxLength={150} value={calidad} onChange={e => setCalidad(e.target.value)} /></label>
            : <p className="reg-nota">Calidad ya aprobó {elegidos.length > 1 ? "estos productos" : "este producto"}.</p>}
          <label className="eje-campo"><span>Observaciones, si hay</span><input className="pid-input" maxLength={255} value={observaciones} onChange={e => setObservaciones(e.target.value)} /></label>
          <Falla texto={envio.error} />
          <Botones texto={`Entregar ${elegidos.length} ID`} ocupado={envio.ocupado} onCerrar={onCerrar} cerrar="Cancelar" />
        </div>
      )}
    </form>
  );
}
