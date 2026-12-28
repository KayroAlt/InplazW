/** Trabajos de Extrusión: en qué paso está la mezcla de cada uno. El paso se hace dentro de su tarjeta. */
import { useState } from "react";

import { nombreProducto } from "../ejecucion/ejecucion.model";
import { num } from "../programacion/programacion.model";
import { alEnviar, errorKg, useEnvio } from "./envio";
import { materialesApi } from "./materiales.api";
import { kilos, leerKilos } from "./materiales.model";
import type { Distribucion, Mezcla } from "./materiales.types";
import type { Abierto, TrabajoMezcla } from "./mezclas-hoy.model";
import { Botones, Buscador, CampoKg, Falla, Llegada, Nota, PedirPorQue } from "./piezas";

interface Formulario {
  trabajo: TrabajoMezcla;
  mezclas: Mezcla[];
  onHecho: (mensaje: string) => void;
  onCerrar: () => void;
}

const lugar = (t: TrabajoMezcla) => (t.maquinas.length === 1 ? t.maquinas[0] : "Extrusión");

function Elegir({ trabajo: t, mezclas, onHecho, onCerrar }: Formulario) {
  const envio = useEnvio(onHecho);
  const [elegida, setElegida] = useState<number | null>(null);
  // Primero las que coinciden con el material del producto y, entre ellas, las que más se usan.
  const palabras = (t.producto?.material ?? "").toUpperCase().split(/[^A-Z0-9]+/).filter(Boolean);
  const parecido = (m: Mezcla) => palabras.filter(p => m.nombre.toUpperCase().includes(p)).length;
  const opciones = mezclas.filter(m => m.activo && m.id !== t.mezcla).sort((a, b) => parecido(b) - parecido(a) || b.usos - a.usos || a.nombre_completo.localeCompare(b.nombre_completo));
  const guardar = () => {
    const m = opciones.find(o => o.id === elegida);
    if (!m) return envio.setError("Toca una receta.");
    envio.enviar(() => materialesApi.asignar(t.orden.id, m.id), `${t.orden.numero} ya tiene receta: ${m.nombre_completo}.`);
  };
  return (
    <form className="mat-formulario" onSubmit={alEnviar(guardar)}>
      <h3>¿Con qué receta se hace?</h3>
      {opciones.length === 0 ? <p className="reg-nota">Todavía no hay recetas. Créala en la pestaña Recetas.</p> : (
        <Buscador label="Receta" elegida={elegida} onElegir={id => { setElegida(id); envio.setError(""); }}
          opciones={opciones.map(m => ({ id: m.id, texto: m.nombre_completo, buscar: m.codigo, detalle: m.componentes.map(c => `${kilos(c.porcentaje)}% ${c.nombre}`).join(", ") }))} />
      )}
      <Falla texto={envio.error} />
      <Botones texto="Usar esta receta" ocupado={envio.ocupado} onCerrar={onCerrar} />
    </form>
  );
}

function Entregar({ trabajo: t, onHecho, onCerrar }: Formulario) {
  const envio = useEnvio(onHecho);
  const [texto, setTexto] = useState(kilos(t.kg));
  const [nota, setNota] = useState("");
  const guardar = () => {
    const kg = leerKilos(texto);
    const error = errorKg(kg, t.kg);
    if (error) return envio.setError(error);
    envio.enviar(() => materialesApi.salida(t.orden.id, String(kg), nota.trim()), `${kilos(kg ?? 0)} kg van en camino a ${lugar(t)} para ${t.orden.numero}. Falta que Extrusión confirme que llegaron.`);
  };
  return (
    <form className="mat-formulario" onSubmit={alEnviar(guardar)}>
      <h3>Entregar mezcla a {t.orden.numero}</h3>
      <CampoKg label="¿Cuántos kg le llevas?" foco valor={texto} onChange={v => { setTexto(v); envio.setError(""); }} />
      {t.kg < t.falta && <p className="reg-nota">Ahora puedes llevar hasta {kilos(t.kg)} kg; el trabajo necesita {kilos(t.falta)}.</p>}
      <Nota valor={nota} onChange={setNota} />
      <Falla texto={envio.error} />
      <Botones texto="Entregar" ocupado={envio.ocupado} onCerrar={onCerrar} />
    </form>
  );
}

function Recibir({ trabajo: t, onHecho, onCerrar }: Formulario) {
  const envio = useEnvio(onHecho);
  const e = t.entrega;
  if (!e) return null;
  const enviado = num(e.kg);
  return (
    <Llegada pregunta={`¿Llegaron los ${kilos(enviado)} kg?`} todo="Sí, llegó todo" menos="Llegó menos" cuanto="¿Cuánto llegó?" enviado={enviado} envio={envio} onCerrar={onCerrar}
      onRecibir={(kg, motivo) => envio.enviar(
        () => materialesApi.recibirEntrega(e.id, String(kg), motivo),
        `${t.orden.numero} recibió ${kilos(kg)} kg${kg < enviado ? `, ${kilos(enviado - kg)} menos de lo enviado` : ""}.`,
      )} />
  );
}

function Devolver({ trabajo: t, onHecho, onCerrar }: Formulario) {
  const envio = useEnvio(onHecho);
  const maximo = num(t.consumo?.kg_en_area);
  const [texto, setTexto] = useState(t.accion === "devolver" ? kilos(maximo) : "");
  const guardar = (motivo: string) => {
    const kg = leerKilos(texto);
    const error = errorKg(kg, maximo);
    if (error) return envio.setError(error);
    envio.enviar(() => materialesApi.devolver(t.orden.id, String(kg), motivo), `${kilos(kg ?? 0)} kg de ${t.orden.numero} vuelven a Almacenes. Falta que confirmen que llegaron.`);
  };
  return (
    <PedirPorQue titulo="Devolver mezcla" opciones={["Terminó el trabajo", "Cambió la mezcla"]} boton="Devolver" envio={envio} onEnviar={guardar} onCerrar={onCerrar}>
      <CampoKg label="Kg que devuelves" foco valor={texto} onChange={v => { setTexto(v); envio.setError(""); }} />
      <p className="reg-nota">En Extrusión quedan {kilos(maximo)} kg sin usar.</p>
    </PedirPorQue>
  );
}

function Vuelve({ trabajo: t, onHecho, onCerrar }: Formulario) {
  const envio = useEnvio(onHecho);
  const d = t.devolucion;
  if (!d) return null;
  const enviado = num(d.kg);
  return (
    <Llegada pregunta={`¿Volvieron los ${kilos(enviado)} kg a Almacenes?`} todo="Sí, volvió todo" menos="Volvió menos" cuanto="¿Cuánto volvió?" enviado={enviado} envio={envio} onCerrar={onCerrar}
      onRecibir={(kg, motivo) => envio.enviar(() => materialesApi.recibirDevolucion(d.id, String(kg), motivo), `${kilos(kg)} kg volvieron a la mezcla disponible.`)} />
  );
}

function Corregir({ trabajo: t, onHecho, onCerrar }: Formulario) {
  const envio = useEnvio(onHecho);
  const e = t.entrega;
  if (!e) return null;
  return (
    <PedirPorQue titulo="Quitar esta entrega" nota={`Los ${kilos(e.kg)} kg vuelven a la mezcla lista y los puedes entregar otra vez.`} opciones={["Me equivoqué de kg", "Me equivoqué de trabajo"]} boton="Quitar la entrega"
      envio={envio} onCerrar={onCerrar} onEnviar={motivo => envio.enviar(() => materialesApi.anularSalida(e.id, motivo), `Se quitó la entrega de ${kilos(e.kg)} kg a ${t.orden.numero}.`)} />
  );
}

function NoDevolver({ trabajo: t, onHecho, onCerrar }: Formulario) {
  const envio = useEnvio(onHecho);
  const d = t.devolucion;
  if (!d) return null;
  return (
    <PedirPorQue titulo="No se devolvió" nota={`Los ${kilos(d.kg)} kg se quedan en Extrusión para ${t.orden.numero}.`} opciones={["Se va a usar", "Error al anotar"]} boton="Quitar la devolución"
      envio={envio} onCerrar={onCerrar} onEnviar={motivo => envio.enviar(() => materialesApi.anularDevolucion(d.id, motivo), `Se quitó la devolución de ${t.orden.numero}.`)} />
  );
}

const FORMULARIOS = { elegir: Elegir, entregar: Entregar, recibir: Recibir, devolver: Devolver, vuelve: Vuelve, corregir: Corregir, noDevolver: NoDevolver };
type TipoTrabajo = keyof typeof FORMULARIOS;

/** Lo que se hace de vez en cuando con cada trabajo. */
function enlaces(t: TrabajoMezcla, d: Distribucion): Array<{ tipo: TipoTrabajo; texto: string }> {
  return [
    ...(t.entrega && d.puede_gestionar ? [{ tipo: "corregir" as const, texto: "Quitar esta entrega" }] : []),
    ...(t.devolucion && d.puede_devolver ? [{ tipo: "noDevolver" as const, texto: "No se devolvió" }] : []),
    // Con mezcla ya entregada no se puede cambiar de receta.
    ...(t.id.startsWith("t") && t.mezcla && !t.consumo && !t.entrega && d.puede_gestionar ? [{ tipo: "elegir" as const, texto: "Cambiar receta" }] : []),
    ...(t.id.startsWith("t") && num(t.consumo?.kg_en_area) > 0 && d.puede_devolver ? [{ tipo: "devolver" as const, texto: "Devolver mezcla" }] : []),
  ];
}

export function TrabajosExtrusion({ trabajos, mezclas, datos, abierto, onAbrir, onHecho }: {
  trabajos: TrabajoMezcla[];
  mezclas: Mezcla[];
  datos: Distribucion;
  abierto: Abierto | null;
  onAbrir: (abierto: Abierto | null) => void;
  onHecho: (mensaje: string) => void;
}) {
  if (!trabajos.length) return <p className="pid-empty">No hay trabajos puestos en Extrusión. Se ponen en Trabajos del día.</p>;
  return trabajos.map(t => {
    const tipo = abierto?.id === t.id && abierto.tipo in FORMULARIOS ? (abierto.tipo as TipoTrabajo) : null;
    const Formulario = tipo && FORMULARIOS[tipo];
    return (
      <article key={t.id} className={`pid-card reg-tarjeta mat-tarjeta${tipo ? " sel" : ""}`} aria-label={t.orden.numero}>
        <div className="dia-fila">
          <div><b className="mat-nombre">{t.orden.numero}</b>{t.maquinas.length > 0 && ` · ${t.maquinas.join(", ")}`}</div>
          <span className={`pid-badge ${t.tono}`}>{t.estado}</span>
        </div>
        <div className="mat-detalle">{t.producto && <>{nombreProducto(t.producto)}<br /></>}<span className="reg-nota">{t.receta || "Falta elegir la receta"}</span></div>
        {!Formulario && (
          <>
            <div className="dia-fila">
              <div><b>{t.linea}</b></div>
              {t.boton && t.accion && <button type="button" className="reg-boton mat-boton" aria-label={`${t.boton} ${t.orden.numero}`} onClick={() => onAbrir({ tipo: t.accion!, id: t.id })}>{t.boton}</button>}
            </div>
            <div className="mat-enlaces">
              {enlaces(t, datos).map(e => <button key={e.tipo} type="button" className="reg-enlace" aria-label={`${e.texto}: ${t.orden.numero}`} onClick={() => onAbrir({ tipo: e.tipo, id: t.id })}>{e.texto}</button>)}
            </div>
          </>
        )}
        {Formulario && <Formulario key={tipo} trabajo={t} mezclas={mezclas} onHecho={onHecho} onCerrar={() => onAbrir(null)} />}
      </article>
    );
  });
}
