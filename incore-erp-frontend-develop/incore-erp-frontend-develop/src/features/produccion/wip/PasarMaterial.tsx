/** Pasar material: lo que falta recibir y lo que está listo para entregar. Cada paso se hace en su tarjeta. */
import { useState, type ReactNode } from "react";
import { Link } from "react-router-dom";

import { LoadingState } from "@/components/ui/States";
import { useAbiertoALaVista } from "@/hooks/usePosicion";
import { alEnviar, errorKg } from "../materiales/envio";
import { kilos, leerKilos } from "../materiales/materiales.model";
import { Aviso } from "../materiales/partes";
import { Botones, Buscador, CampoKg, Falla, Nota, PedirPorQue } from "../materiales/piezas";
import { num } from "../programacion/programacion.model";
import { ElegirBobinas } from "./Bobinas";
import { useEleccion } from "./eleccion";
import { AvisoHecho, ElegirMotivo } from "./partes";
import { useTraspaso, type Hecho } from "./traspaso";
import { useEntregas, wipApi } from "./wip.api";
import { cuando, leerBultos, mismaArea, sumaBobinas, textoBobinas, textoBultos, unidadBultos } from "./wip.model";
import type { Entrega, ListoArea } from "./wip.types";

interface DeFormulario {
  onHecho: (hecho: Hecho) => void;
  onCerrar: () => void;
}
export interface Abrir {
  onVerComprobante: (entrega: number) => void;
  onVerId: (orden: number) => void;
}

const claveDe = (l: ListoArea) => `${l.operacion}-${l.area_origen ?? ""}-${l.sin_procesar ? "s" : ""}`;

function FormEntregar({ listo, onHecho, onCerrar }: { listo: ListoArea } & DeFormulario) {
  const envio = useTraspaso(onHecho);
  const eleccion = useEleccion(listo.bobinas ?? []);
  const { elegidas } = eleccion;
  const hayBobinas = eleccion.bobinas.length > 0;
  /** Kg que no son de ninguna bobina anotada. */
  const sueltos = Math.round((num(listo.kg) - sumaBobinas(eleccion.bobinas)) * 100) / 100;
  const [porKilos, setPorKilos] = useState(false);
  const eligiendo = hayBobinas && !porKilos;
  // Lo recién producido pesa lo que se anotó; lo que ya pasó por otra área se vuelve a pesar.
  const pesaDeNuevo = listo.area_origen != null || Boolean(listo.sin_procesar);
  const maximo = eligiendo ? eleccion.kg : porKilos ? sueltos : num(listo.kg);
  /** null: lo que sigue en la ruta. */
  const [area, setArea] = useState<number | null>(null);
  const [cantidad, setCantidad] = useState<string | null>(null);
  const [bultos, setBultos] = useState("");
  const [motivo, setMotivo] = useState("");
  const [calidad, setCalidad] = useState("");
  const [nota, setNota] = useState("");
  const [merma, setMerma] = useState<string | null>(null);
  const destinos = listo.destinos ?? [];
  const otra = destinos.find(d => d.id === area);
  const destino = otra?.nombre ?? listo.destino;
  const unidad = unidadBultos(listo.origen);
  const kgMerma = merma?.trim() ? leerKilos(merma) : 0;
  const sugerido = eligiendo ? Math.max(Math.round((maximo - (kgMerma ?? 0)) * 100) / 100, 0) : maximo;
  const kg = cantidad === null ? sugerido : leerKilos(cantidad);
  // Calidad libera lo que avanza en la ruta; moverlo a otra área solo pide el motivo.
  const pideCalidad = !otra && listo.requiere_visto_bueno;
  const queda = kg !== null && kgMerma !== null ? Math.round((maximo - kg - kgMerma) * 100) / 100 : 0;

  const entregar = () => {
    const cuantos = eligiendo ? elegidas.length : leerBultos(bultos);
    const falla = !destino ? "Elige a dónde va."
      : eligiendo && !elegidas.length ? `Marca ${unidad === "paquetes" ? "los paquetes" : "las bobinas"} que pasan.`
      : errorKg(kg, maximo) ?? (kgMerma === null ? "Escribe cuántos kg se perdieron, con números."
        : queda < 0 ? `Entre lo que entregas y lo que se perdió hay más de ${kilos(maximo)} kg.`
          : cuantos === null ? `Escribe cuántos ${unidad} son.`
            : otra && !motivo ? `Elige por qué va a ${otra.nombre}.`
              : pideCalidad && !calidad.trim() ? "Escribe quién de Calidad dio el visto bueno." : null);
    if (falla) return envio.setError(falla);
    envio.enviar(() => wipApi.entregar({
      operacion: listo.operacion, kg: kg!.toFixed(2), bultos: cuantos!, calidad_por: pideCalidad ? calidad.trim() : "", observaciones: nota.trim(),
      ...(eligiendo && { bobinas: elegidas.map(b => b.id) }),
      ...(otra && { destino: otra.id, motivo }),
      ...(listo.area_origen != null && { area_origen: listo.area_origen }),
      ...(listo.sin_procesar && { sin_procesar: true }),
      ...(kgMerma && { kg_merma: kgMerma.toFixed(2) }),
    }), `${kilos(kg!)} kg van en camino. Falta que ${destino} los reciba.`);
  };

  return (
    <form className="mat-formulario" onSubmit={alEnviar(entregar)}>
      <h3>¿A dónde va?</h3>
      <div className="reg-chips" role="group" aria-label="¿A dónde va?">
        {listo.destino && <button type="button" className={`reg-chip${area === null ? " sel" : ""}`} aria-pressed={area === null} onClick={() => setArea(null)}>{listo.destino} (sigue)</button>}
        {destinos.map(d => <button key={d.id} type="button" className={`reg-chip${area === d.id ? " sel" : ""}`} aria-pressed={area === d.id} onClick={() => setArea(d.id)}>{d.nombre}</button>)}
      </div>
      {otra && <ElegirMotivo pregunta={`¿Por qué va a ${otra.nombre}?`} opciones={["Rollo mal enrollado", "Hay que cortarlo"]} onElegir={setMotivo} />}
      {eligiendo && <ElegirBobinas eleccion={eleccion} pregunta={unidad === "paquetes" ? "¿Qué paquetes pasan?" : "¿Qué bobinas pasan?"} origen={listo.origen} onCambio={() => setCantidad(null)} />}
      {(!eligiendo || pesaDeNuevo) && <CampoKg label="Kg que entregas" valor={cantidad ?? kilos(sugerido)} onChange={setCantidad} />}
      {!eligiendo && <CampoKg label={`Cuántos ${unidad}`} unidad={unidad} valor={bultos} onChange={setBultos} />}
      {merma !== null && <CampoKg label={`Kg que se perdieron en ${listo.origen}`} foco valor={merma} onChange={setMerma} />}
      {eligiendo && eleccion.resto.length > 0 && <p className="reg-nota">{eleccion.resto.length > 1 ? "Se quedan" : "Se queda"} en {listo.origen}: {textoBobinas(eleccion.resto, listo.origen).toLowerCase()}, {kilos(sumaBobinas(eleccion.resto))} kg.</p>}
      {eligiendo && queda > 0 && elegidas.length > 0 && <p className="reg-nota">{textoBobinas(elegidas, listo.origen)} pesaban {kilos(queda)} kg más. Si se perdieron, toca «Una parte se perdió».</p>}
      {!eligiendo && queda > 0 && <p className="reg-nota">Quedan {kilos(queda)} kg para otra entrega.</p>}
      {hayBobinas && sueltos > 0 && (
        <button type="button" className="reg-enlace mat-izq" onClick={() => { setPorKilos(!porKilos); setCantidad(null); envio.setError(""); }}>
          {porKilos ? "Elegir bobinas" : `Entregar los ${kilos(sueltos)} kg que no tienen bobina anotada`}
        </button>
      )}
      {pideCalidad && <label className="eje-campo"><span>¿Quién de Calidad dio el visto bueno?</span><input className="pid-input" maxLength={150} value={calidad} onChange={e => setCalidad(e.target.value)} /></label>}
      {!otra && !listo.requiere_visto_bueno && !listo.sin_procesar && destino && <p className="reg-nota">Calidad ya aprobó este material.</p>}
      <div className="mat-enlaces">
        <Nota valor={nota} onChange={setNota} />
        {listo.area_origen != null && merma === null && <button type="button" className="reg-enlace" onClick={() => setMerma("")}>Una parte se perdió</button>}
      </div>
      <Falla texto={envio.error} />
      <Botones texto="Entregar" ocupado={envio.ocupado} onCerrar={onCerrar} cerrar="Cancelar" />
    </form>
  );
}

/** Lo que se perdió en un área de paso, sin entregar nada. */
function FormMerma({ listo, onHecho, onCerrar }: { listo: ListoArea } & DeFormulario) {
  const envio = useTraspaso(onHecho);
  const [cantidad, setCantidad] = useState("");
  const kg = leerKilos(cantidad);
  const anotar = (motivo: string) => {
    const falla = errorKg(kg, num(listo.kg));
    if (falla) return envio.setError(falla);
    envio.enviar(() => wipApi.mermaDePaso({
      operacion: listo.operacion, area_origen: listo.area_origen!, sin_procesar: Boolean(listo.sin_procesar), kg: kg!.toFixed(2), motivo,
    }), `${kilos(kg!)} kg de ${listo.orden_produccion.numero} quedaron como desperdicio en ${listo.origen}.`);
  };
  return (
    <PedirPorQue titulo="¿Cuánto se perdió?" nota="Se da de baja y no se puede recuperar." opciones={["Corte de orillas", "Rollo dañado"]} boton="Anotar desperdicio" envio={envio} onEnviar={anotar} onCerrar={onCerrar}>
      <CampoKg label="Kg perdidos" foco valor={cantidad} onChange={setCantidad} />
    </PedirPorQue>
  );
}

type Paso = "recibir" | "menos" | "devolver";

function FormRecibir({ entrega: e, paso, onHecho, onCerrar }: { entrega: Entrega; paso: Paso } & DeFormulario) {
  const envio = useTraspaso(onHecho);
  const [cantidad, setCantidad] = useState<string | null>(null);
  const enviado = num(e.kg);
  const eleccion = useEleccion(e.bobinas ?? []);
  const { elegidas, resto } = eleccion;
  // Si falta alguna, se propone lo que pesan las que llegaron.
  const texto = cantidad ?? (resto.length && elegidas.length ? kilos(Math.min(eleccion.kg, enviado)) : "");
  const kg = leerKilos(texto);
  const cuales = textoBobinas(e.bobinas, e.origen).toLowerCase();
  const bultos = textoBultos(e) + (cuales && ` (${cuales})`);

  if (paso === "recibir") {
    return (
      <div className="mat-formulario">
        <h3>¿Llegaron los {kilos(enviado)} kg?</h3>
        <p className="reg-nota">{bultos ? `Cuenta ${bultos} y mira el peso.` : "Mira el peso antes de confirmar."}</p>
        <Falla texto={envio.error} />
        <div className="dia-botones">
          <button type="button" className="reg-boton verde" disabled={envio.ocupado} onClick={() => envio.enviar(() => wipApi.recibir(e.id, enviado.toFixed(2), ""), `${e.destino} recibió ${kilos(enviado)} kg de ${e.orden_produccion.numero}.`)}>
            {envio.ocupado ? "Guardando…" : "Sí, llegó todo"}
          </button>
          <button type="button" className="reg-boton" disabled={envio.ocupado} onClick={onCerrar}>Cancelar</button>
        </div>
      </div>
    );
  }
  if (paso === "devolver") {
    return (
      <PedirPorQue
        titulo={`Devolver los ${kilos(enviado)} kg a ${e.origen}`} nota="Vuelven a estar listos para entregar." opciones={["Sin etiqueta", "Material equivocado", "Rollos dañados"]}
        boton="Devolver" envio={envio} onCerrar={onCerrar}
        onEnviar={motivo => envio.enviar(() => wipApi.devolver(e.id, motivo), `Los ${kilos(enviado)} kg volvieron a ${e.origen}.`)}
      />
    );
  }
  const recibir = (motivo: string) => {
    if (eleccion.bobinas.length && !elegidas.length) return envio.setError("Marca las que llegaron. Si no llegó ninguna, cierra esto y toca «Devolver».");
    if (kg === null || kg <= 0) return envio.setError("Escribe cuántos kg llegaron.");
    if (kg >= enviado) return envio.setError(`Debe ser menos de ${kilos(enviado)} kg. Si llegó todo, cierra esto y toca «Recibir».`);
    envio.enviar(() => wipApi.recibir(e.id, kg.toFixed(2), motivo, resto.length ? elegidas.map(b => b.id) : undefined), `${e.destino} recibió ${kilos(kg)} kg, ${kilos(enviado - kg)} menos de lo entregado.`);
  };
  return (
    <PedirPorQue titulo="¿Cuánto llegó?" opciones={["Rollo dañado", "La balanza marca distinto", "Falta un rollo"]} boton="Confirmar" envio={envio} onEnviar={recibir} onCerrar={onCerrar}>
      {eleccion.bobinas.length > 0 && <ElegirBobinas eleccion={eleccion} pregunta="Quita la marca a lo que no llegó" origen={e.origen} onCambio={() => setCantidad(null)} />}
      <CampoKg label="Kg que llegaron" foco={!eleccion.bobinas.length} valor={texto} onChange={setCantidad} />
      <p className="reg-nota">{kg !== null && kg > 0 && kg < enviado ? `Faltan ${kilos(enviado - kg)} kg. Queda anotado en el comprobante.` : `Te entregaron ${kilos(enviado)} kg.`}</p>
    </PedirPorQue>
  );
}

function Tarjeta({ abierta, nombre, pastilla, tono, producto, cliente, nota, kg, bultos, bobinas, ruta, boton, children }: {
  abierta: boolean;
  nombre: ReactNode;
  pastilla: string;
  tono: string;
  producto: string;
  cliente: string;
  nota?: string;
  kg: string;
  bultos?: string;
  bobinas?: string;
  ruta: ReactNode;
  boton?: ReactNode;
  children?: ReactNode;
}) {
  return (
    <article className={`pid-card mat-tarjeta dia-maquina${abierta ? " sel" : ""}`}>
      <div className="reg-linea"><span>{nombre}</span><span className={`pid-badge ${tono}`}>{pastilla}</span></div>
      <div className="mat-detalle">{producto || "Producto"}{cliente && ` · ${cliente}`}{nota && <small className="mat-nota">{nota}</small>}</div>
      <div className="wip-mueve"><span><b className="wip-kg">{kg}</b>{bultos && ` en ${bultos}`}{bobinas ? <small className="mat-nota">{bobinas}</small> : <br />}<b>{ruta}</b></span>{boton}</div>
      {children}
    </article>
  );
}

type Abierta = { clave: string; paso: Paso | "entregar" | "merma" | "mover" };

export function PasarMaterial({ area, onElegirArea, onVerComprobante, onVerId }: { area: number | null; onElegirArea: (area: number | null) => void } & Abrir) {
  const q = useEntregas();
  const [abierta, setAbierta] = useState<Abierta | null>(null);
  const [hecho, setHecho] = useState<Hecho | null>(null);
  /** Material que la ruta no pide mover. */
  const [otro, setOtro] = useState<string | null>(null);
  useAbiertoALaVista(abierta, ".mat-tarjeta.sel");
  if (q.isLoading) return <LoadingState message="Cargando entregas…" />;
  const d = q.data;
  if (!d) return <Aviso error={q.error} />;

  const elegida = d.areas.find(a => a.id === area);
  const mia = (nombre: string) => !elegida || mismaArea(nombre, elegida.nombre);
  const recibir = d.en_transito.filter(e => mia(e.destino));
  const listos = [...d.listos, ...d.de_paso].filter(l => mia(l.origen));
  const otros = d.otros.filter(l => mia(l.origen));
  const abrir = (nueva: Abierta) => { setHecho(null); setAbierta(nueva); };
  const cierre = {
    onCerrar: () => setAbierta(null),
    onHecho: (nuevo: Hecho) => { setAbierta(null); setOtro(null); setHecho(nuevo); },
  };
  const material = otros.find(l => claveDe(l) === otro);
  const verId = (orden: { id: number; numero: string }) => <button type="button" className="wip-id" aria-label={`Recorrido de ${orden.numero}`} onClick={() => onVerId(orden.id)}>{orden.numero}</button>;

  return (
    <>
      <Aviso error={q.error} />
      <AvisoHecho hecho={hecho} onVer={onVerComprobante} />
      <div className="reg-pregunta" role="group" aria-label="¿En qué área estás?">
        <span>¿En qué área estás?</span>
        <div className="reg-chips">
          {[{ id: null, nombre: "Todas" }, ...d.areas].map(a => (
            <button key={a.id ?? "todas"} type="button" className={`reg-chip${a.id === (elegida?.id ?? null) ? " sel" : ""}`} aria-pressed={a.id === (elegida?.id ?? null)} onClick={() => { setAbierta(null); onElegirArea(a.id); }}>{a.nombre}</button>
          ))}
        </div>
      </div>
      <div className="wip-dos">
        <section aria-label="Por recibir">
          <h2>Por recibir</h2>
          {!recibir.length && <p className="pid-card pid-empty">Nada viene en camino.</p>}
          {recibir.map(e => {
            const clave = `e${e.id}`;
            const paso = abierta?.clave === clave ? abierta.paso as Paso : null;
            return (
              <Tarjeta
                key={e.id} abierta={paso !== null} pastilla="Falta recibir" tono="pendiente" producto={e.producto} cliente={e.cliente}
                nombre={<>{verId(e.orden_produccion)} · {e.numero}</>} kg={`${kilos(e.kg)} kg`} bultos={textoBultos(e)} bobinas={textoBobinas(e.bobinas, e.origen)} ruta={`${e.origen} → ${e.destino}`}
                nota={[`Entregó ${e.entregada_por}, ${cuando(e.entregada_en)}`, e.motivo_desvio && `Fuera de la ruta: ${e.motivo_desvio}`, e.observaciones].filter(Boolean).join(" · ")}
                boton={d.puede_ejecutar && !paso && <button type="button" className="reg-boton verde mat-boton" aria-label={`Recibir ${e.numero}`} onClick={() => abrir({ clave, paso: "recibir" })}>Recibir</button>}
              >
                {!paso && (
                  <div className="mat-enlaces">
                    {d.puede_ejecutar && <button type="button" className="reg-enlace" aria-label={`Llegó menos en ${e.numero}`} onClick={() => abrir({ clave, paso: "menos" })}>Llegó menos</button>}
                    {d.puede_ejecutar && <button type="button" className="reg-enlace" aria-label={`Devolver ${e.numero}`} onClick={() => abrir({ clave, paso: "devolver" })}>Devolver</button>}
                    <button type="button" className="reg-enlace" aria-label={`Ver comprobante ${e.numero}`} onClick={() => onVerComprobante(e.id)}>Ver comprobante</button>
                  </div>
                )}
                {paso && <FormRecibir key={paso} entrega={e} paso={paso} {...cierre} />}
              </Tarjeta>
            );
          })}
        </section>

        <section aria-label="Por entregar">
          <div className="reg-linea">
            <h2>Por entregar</h2>
            {d.puede_ejecutar && otros.length > 0 && <button type="button" className="reg-enlace" onClick={() => abrir({ clave: "otro", paso: "mover" })}>Mover otro material</button>}
          </div>
          {abierta?.paso === "mover" && (
            <article className="pid-card mat-tarjeta dia-maquina sel" aria-label="Mover otro material">
              <h3>¿Qué material vas a mover?</h3>
              <p className="reg-nota">Material sin trabajar o producto terminado que tiene que pasar por otra área.</p>
              {material
                ? <p><b>{material.orden_produccion.numero}</b> · {material.producto} · {kilos(num(material.kg))} kg {material.sin_procesar ? "sin trabajar" : "terminados"} en {material.origen} <button type="button" className="reg-enlace" onClick={() => setOtro(null)}>Elegir otro</button></p>
                : (
                  <Buscador
                    label="Material" onElegir={i => setOtro(claveDe(otros[i]))}
                    opciones={otros.map((l, i) => ({ id: i, texto: `${l.orden_produccion.numero} · ${kilos(num(l.kg))} kg ${l.sin_procesar ? "sin trabajar" : "terminados"} en ${l.origen}`, detalle: l.producto, buscar: l.cliente }))}
                  />
                )}
              {material
                ? <FormEntregar key={otro} listo={material} {...cierre} />
                : <button type="button" className="reg-enlace mat-izq" onClick={cierre.onCerrar}>Cerrar</button>}
            </article>
          )}
          {!listos.length && <p className="pid-card pid-empty">No hay material listo para pasar.</p>}
          {listos.map(l => {
            const clave = claveDe(l);
            const paso = abierta?.clave === clave ? abierta.paso : null;
            const dePaso = l.area_origen != null;
            const { numero } = l.orden_produccion;
            return (
              <Tarjeta
                key={clave} abierta={paso !== null} pastilla={dePaso ? "De paso" : "Listo"} tono={dePaso ? "en_curso" : "finalizado"} producto={l.producto} cliente={l.cliente}
                nombre={verId(l.orden_produccion)} kg={`${kilos(num(l.kg))} kg`} bobinas={textoBobinas(l.bobinas, l.origen)} nota={dePaso ? `Pasó por ${l.origen}: ${l.motivo}` : undefined}
                ruta={<>{l.origen} → {l.destino || <Link className="pid-link" to="/produccion/nepa">Almacenes, por NEPA</Link>}</>}
                boton={d.puede_ejecutar && !paso && <button type="button" className="reg-boton mat-boton" aria-label={`Entregar ${numero} desde ${l.origen}`} onClick={() => abrir({ clave, paso: "entregar" })}>Entregar</button>}
              >
                {dePaso && d.puede_ejecutar && !paso && <div className="mat-enlaces"><button type="button" className="reg-enlace" aria-label={`Anotar desperdicio de ${numero} en ${l.origen}`} onClick={() => abrir({ clave, paso: "merma" })}>Anotar desperdicio</button></div>}
                {paso === "entregar" && <FormEntregar listo={l} {...cierre} />}
                {paso === "merma" && <FormMerma listo={l} {...cierre} />}
              </Tarjeta>
            );
          })}
        </section>
      </div>
    </>
  );
}
