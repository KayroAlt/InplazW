/** Reporte de producción de un ID: cuánto falta, dónde están los kg y lo que hizo cada área. Solo lectura. */
import { useEffect, useRef, useState } from "react";

import { CATEGORIA } from "@/app/config/categorias";
import { LoadingState } from "@/components/ui/States";
import { mensajeError } from "../../programacion/programacion.model";
import { Barra } from "../../registro/Barra";
import { nombreProducto } from "../ejecucion.model";
import { Area } from "./Area";
import { imprimirReporte } from "./reporte-pdf";
import { useReporte } from "./reporte.api";
import { avance, descuadre, kg, mezclaFaltante, sinCuadre, sobranteDe, textoTipos, TITULO_DESPERDICIO, tituloCuadre } from "./reporte.model";
import type { Cuadre as DatosCuadre, ReporteId } from "./reporte.types";
import "./reporte.css";

type Parte = DatosCuadre["partes"][number];

const corta = (iso: string) => iso.slice(0, 10).split("-").reverse().join("/");

function Cuadre({ reporte: r }: { reporte: ReporteId }) {
  const aviso = descuadre(r);
  const areas = r.cuadre?.partes.filter(p => p.clave === "area") ?? [];
  /** Cada área con su tono, para distinguirlas en la barra. */
  const color = (p: Parte) => (p.clave === "area" ? `area-${(areas.indexOf(p) % 3) + 1}` : p.clave);
  return (
    <section className="pid-card reg-tarjeta rep-cuadre" aria-label="Dónde están los kg">
      <h2>{tituloCuadre(r)}</h2>
      {r.cuadre ? (
        <>
          <div className="rep-reparto" aria-hidden="true">
            {r.cuadre.partes.map(p => <i key={p.nombre} data-parte={color(p)} style={{ flexGrow: Number(p.kg) }} />)}
          </div>
          <ul className="rep-partes">
            {r.cuadre.partes.map(p => <li key={p.nombre}><i data-parte={color(p)} aria-hidden="true" /><span>{p.nombre}</span><b>{kg(p.kg)} kg</b></li>)}
          </ul>
        </>
      ) : <p className="reg-nota">{sinCuadre(r)}</p>}
      {r.desperdicio_tipos.length > 0 && <p className="reg-nota"><b>{TITULO_DESPERDICIO} por tipo.</b> {textoTipos(r.desperdicio_tipos)}</p>}
      {mezclaFaltante(r).map(texto => <p key={texto} className="reg-nota">{texto} No está en esta cuenta.</p>)}
      {aviso && <p className="eje-atencion">{aviso}</p>}
    </section>
  );
}

export function Reporte({ id, onVolver }: { id: number; onVolver: () => void }) {
  const q = useReporte(id);
  const [area, setArea] = useState<number | null>(null);
  const inicio = useRef<HTMLElement>(null);
  const r = q.data;

  // Se llega desde más abajo en el detalle.
  useEffect(() => { inicio.current?.scrollIntoView?.({ block: "start" }); }, []);

  const resumen = r && avance(r);
  return (
    <main ref={inicio} className={`${CATEGORIA.produccion} pid prg reg eje rep mx-auto w-full`}>
      <button type="button" className="reg-enlace" onClick={onVolver}>‹ Volver a Ejecución</button>
      {q.error && <div className="pid-banner error" role="alert">{mensajeError(q.error)}</div>}
      {q.isLoading && <LoadingState message="Cargando reporte…" />}
      {r && resumen && (
        <>
          <header className="rep-cabecera">
            <div>
              <p className="reg-nota">Reporte de producción</p>
              <h1>{[r.orden_produccion.numero, nombreProducto(r.producto)].join(" · ")}</h1>
              <p className="reg-nota">{[r.pedido?.cliente, r.pedido?.numero, r.pedido?.fecha_entrega && `para el ${corta(r.pedido.fecha_entrega)}`].filter(Boolean).join(" · ")}</p>
            </div>
            <button type="button" className="reg-boton verde" onClick={() => imprimirReporte(r)}>Imprimir o guardar PDF</button>
          </header>

          <div className="rep-resumen">
            <section className="pid-card reg-tarjeta" aria-label={resumen.titulo}>
              <h2>{resumen.titulo}</h2>
              <strong className="rep-grande">{resumen.valor}</strong>
              <Barra avance={r.porcentaje} />
              <p>{resumen.detalle}</p>
              <p className="reg-nota">{resumen.almacenes}</p>
            </section>
            <Cuadre reporte={r} />
          </div>

          {r.areas.length === 0 && <p className="pid-empty">Todavía no tiene ruta. Lo que haga cada área se verá aquí.</p>}
          {r.areas.length > 1 && (
            <div className="reg-chips" role="group" aria-label="Área">
              {[{ id: null, etapa: "Todas las áreas" }, ...r.areas].map(a => (
                <button key={a.id} type="button" className={`reg-chip${area === a.id ? " sel" : ""}`} aria-pressed={area === a.id} onClick={() => setArea(a.id)}>{a.etapa}</button>
              ))}
            </div>
          )}
          {r.areas.map((a, i) => (area === null || area === a.id) && <Area key={a.id} numero={i + 1} area={a} sobrante={i === 0 ? sobranteDe(r) : 0} />)}
        </>
      )}
    </main>
  );
}
