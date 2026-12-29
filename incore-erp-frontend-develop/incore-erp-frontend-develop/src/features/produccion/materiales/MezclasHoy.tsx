/** Mezclas de hoy: preparar, entregar a Extrusión y confirmar que llegó, sin cambiar de pantalla. */
import { useState } from "react";
import { Link } from "react-router-dom";

import { LoadingState } from "@/components/ui/States";
import { useAbiertoALaVista } from "@/hooks/usePosicion";
import { addDays, esFechaIso } from "../programacion/programacion.model";
import { diaLargo, kgTotal } from "../programacion/trabajos-dia.model";
import { Barra } from "../registro/Barra";
import { CargasHechas, EntregasHechas, UsoPorTrabajo } from "./HistorialMezclas";
import { KardexMezclas } from "./Kardex";
import { useDistribucion, useMaterias, useMezclas, useNecesidades, useOrdenes } from "./materiales.api";
import { avanceHoy, queSigueMezclas, recetasPorPreparar, trabajosMezcla, type Abierto } from "./mezclas-hoy.model";
import { Aviso } from "./partes";
import { Hecho, MasOpciones, type Opcion } from "./piezas";
import { PorPreparar } from "./PorPreparar";
import { TrabajosExtrusion } from "./TrabajosExtrusion";

const OPCIONES = [
  { id: "kardex", label: "Entradas y salidas de mezcla" },
  { id: "uso", label: "Cuánto usó cada trabajo" },
  { id: "entregas", label: "Corregir una entrega" },
  { id: "cargas", label: "Cargas hechas y corregir su peso" },
  { id: "fecha", label: "Elegir otra fecha" },
] as const satisfies Array<Opcion<string>>;
export type OpcionHoy = (typeof OPCIONES)[number]["id"];

export function MezclasHoy({ inicial }: { inicial: OpcionHoy | null }) {
  const [elegida, setElegida] = useState("");
  const [vista, setVista] = useState<"trabajos" | "preparar">("trabajos");
  const [abierto, setAbierto] = useState<Abierto | null>(null);
  const [aviso, setAviso] = useState("");
  const [opcion, setOpcion] = useState<OpcionHoy | null>(inicial);
  useAbiertoALaVista(abierto, ".mat-tarjeta.sel");
  const hoyQ = useNecesidades();
  const hastaQ = useNecesidades(elegida);
  const mezclasQ = useMezclas();
  const ordenesQ = useOrdenes();
  const distribucionQ = useDistribucion();
  const materiasQ = useMaterias();

  const consultas = [hoyQ, hastaQ, mezclasQ, ordenesQ, distribucionQ];
  const error = consultas.find(q => q.error)?.error;
  const necesidades = hoyQ.data;
  const hasta = hastaQ.data;
  const datos = distribucionQ.data;
  if (!necesidades || !hasta || !datos || !mezclasQ.data || !ordenesQ.data) return error ? <Aviso error={error} /> : <LoadingState message="Cargando las mezclas de hoy…" />;

  const { hoy } = necesidades;
  const manana = addDays(hoy, 1);
  const mezclas = mezclasQ.data.mezclas;
  const { ordenes, puede_gestionar: gestiona, puede_ver_costos: veCostos } = ordenesQ.data;
  const trabajos = trabajosMezcla(necesidades, hasta, datos, mezclas);
  const recetas = recetasPorPreparar(hasta, ordenes, mezclas, materiasQ.data?.materias_primas ?? []);
  const sigue = queSigueMezclas(trabajos, recetas, gestiona);
  const { tiene, necesita } = avanceHoy(necesidades, datos.entregas);

  const abrir = (nuevo: Abierto | null) => {
    setAbierto(nuevo);
    setAviso("");
    // En el celular se ve una lista a la vez.
    if (nuevo) setVista(["preparar", "carga", "anular"].includes(nuevo.tipo) ? "preparar" : "trabajos");
  };
  const hecho = (mensaje: string, siguiente?: Abierto) => { setAbierto(siguiente ?? null); setAviso(mensaje); };
  const cambiarFecha = (fecha: string) => { abrir(null); setElegida(fecha === hoy ? "" : fecha); };
  const fechas = [[hoy, "Solo hoy"], [manana, "Adelantar mañana"], ...(elegida && elegida !== manana ? [[elegida, `Hasta el ${diaLargo(elegida)}`]] : [])];

  return (
    <>
      <Aviso error={error} />
      <Hecho mensaje={aviso} />
      {!abierto && (
        <section className="pid-card dia-sigue" aria-label="Qué sigue">
          <span className="reg-nota">Hoy, {diaLargo(hoy)}</span>
          <div className="dia-principal">
            <div>
              <h2>{necesidades.ids.length || trabajos.length || recetas.length ? sigue.titulo : "Extrusión no tiene trabajos para hoy"}</h2>
              <p className="reg-nota">{necesidades.ids.length || trabajos.length || recetas.length ? sigue.detalle : "Primero se ponen en Trabajos del día."}</p>
            </div>
            {sigue.abrir ? <button type="button" className="reg-boton verde" onClick={() => abrir(sigue.abrir)}>{sigue.boton}</button>
              : !necesidades.ids.length && !recetas.length && <Link className="reg-boton" to="/produccion/cola">Ir a Trabajos del día</Link>}
          </div>
          {necesita > 0 && (
            <div className="eje-avance">
              <Barra avance={(tiene / necesita) * 100} />
              <b>Extrusión ya tiene {kgTotal(tiene)} de los {kgTotal(necesita)} kg que necesita hoy</b>
            </div>
          )}
        </section>
      )}

      <div className="reg-chips" role="group" aria-label="Hasta qué día">
        {fechas.map(([fecha, texto]) => {
          const sel = fecha === (elegida || hoy);
          return <button key={fecha} type="button" className={`reg-chip${sel ? " sel" : ""}`} aria-pressed={sel} onClick={() => cambiarFecha(fecha)}>{texto}</button>;
        })}
      </div>
      <div className="dia-pestanas" role="group" aria-label="Ver">
        {([["trabajos", "Trabajos"], ["preparar", `Preparar (${recetas.length})`]] as const).map(([id, texto]) => (
          <button key={id} type="button" className={`reg-chip${vista === id ? " sel" : ""}`} aria-pressed={vista === id} onClick={() => { abrir(null); setVista(id); }}>{texto}</button>
        ))}
      </div>
      <div className={`dia-cols mat-hoy ver-${vista}`}>
        <section aria-label="Mezclas por preparar">
          <h2>Mezclas por preparar</h2>
          <PorPreparar recetas={recetas} mezclas={mezclas} fecha={elegida || hoy} gestiona={gestiona} veCostos={veCostos} abierto={abierto} onAbrir={abrir} onHecho={hecho} />
        </section>
        <section aria-label="Trabajos de Extrusión">
          <h2>Trabajos de Extrusión</h2>
          <TrabajosExtrusion trabajos={trabajos} mezclas={mezclas} datos={datos} abierto={abierto} onAbrir={abrir} onHecho={hecho} />
        </section>
      </div>

      <MasOpciones opciones={OPCIONES} abierta={opcion} onAbrir={setOpcion}>
        {opcion === "kardex" && <KardexMezclas />}
        {opcion === "uso" && <UsoPorTrabajo datos={datos} onHecho={hecho} />}
        {opcion === "entregas" && <EntregasHechas datos={datos} />}
        {opcion === "cargas" && <CargasHechas ordenes={ordenes} gestiona={gestiona} veCostos={veCostos} />}
        {opcion === "fecha" && (
          <label className="mat-kg"><span>Preparar todo lo que se necesita hasta este día</span>
            <input className="pid-input" type="date" min={hoy} value={elegida || hoy} onChange={e => { if (esFechaIso(e.target.value) && e.target.value >= hoy) cambiarFecha(e.target.value); }} />
          </label>
        )}
      </MasOpciones>
    </>
  );
}
