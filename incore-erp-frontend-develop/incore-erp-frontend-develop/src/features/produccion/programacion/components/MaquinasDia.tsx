/** Tarjetas de «Trabajos del día»: una por máquina, con lo que tiene que hacer y cómo va. */
import { num } from "../programacion.model";
import type { DetalleDia, MaquinaDia, TrabajoDia } from "../programacion.types";
import { Barra } from "../../registro/Barra";
import { Motivos } from "../../registro/Motivos";
import {
  MOTIVOS_QUITAR, abiertos, avanceTrabajo, avisoTrabajo, describir, estadoMaquina, kgTexto, ordenMovido, vieneTexto,
} from "../trabajos-dia.model";

export interface AccionesMaquina {
  ocupado: boolean;
  error: string;
  onOrden: (equipo: number, habilitaciones: number[]) => void;
  onQuitar: (maquina: MaquinaDia, trabajo: TrabajoDia, motivo: string) => void;
}

const claveDe = (m: MaquinaDia, t: TrabajoDia) => `${m.equipo.id}-${t.orden_produccion.id}`;

/** `acciones` null: solo se consulta. `abierto` es el trabajo con «Cambiar» desplegado. */
export function MaquinasDia({ detalle, jornada, hoy, abierto, onAbrir, acciones }: {
  detalle: DetalleDia;
  jornada: string;
  hoy: string;
  abierto: string | null;
  onAbrir: (clave: string | null) => void;
  acciones: AccionesMaquina | null;
}) {
  if (!detalle.maquinas.length) return <p className="pid-empty">El área no tiene máquinas registradas.</p>;
  return (
    <div className="dia-maquinas">
      {detalle.maquinas.map(m => {
        const estado = estadoMaquina(m, detalle, jornada, hoy);
        const cola = abiertos(m);
        return (
          <article key={m.equipo.id} className={`pid-card dia-maquina${estado.tono === "parada" ? " parada" : ""}`} aria-label={m.equipo.codigo}>
            <header className="reg-linea">
              <h3>{m.equipo.codigo}</h3>
              <span className={`pid-badge ${estado.tono}`}>{estado.label}</span>
            </header>
            {estado.nota && <p className="reg-nota">{estado.nota}</p>}
            {m.trabajos.map(t => {
              const clave = claveDe(m, t);
              const lugar = cola.indexOf(t);
              const { producto, cliente } = describir(t);
              const aviso = avisoTrabajo(t, detalle.area.nombre, lugar);
              const cambiando = abierto === clave && lugar >= 0;
              const viene = vieneTexto(t);
              return (
                <div key={clave} className="dia-trabajo">
                  <div className="dia-fila">
                    <div>
                      <b>{lugar >= 0 && jornada >= hoy ? `${lugar + 1}. ` : ""}{t.orden_produccion.numero}</b> · {producto}
                      {cliente && <small>{cliente}</small>}
                    </div>
                    {acciones && lugar >= 0 && !cambiando && (
                      <button type="button" className="reg-chip" aria-label={`Cambiar ${t.orden_produccion.numero} de ${m.equipo.codigo}`} onClick={() => onAbrir(clave)}>Cambiar</button>
                    )}
                  </div>
                  <Barra avance={num(t.kg_carga) > 0 ? (num(t.kg_hechos) / num(t.kg_carga)) * 100 : 0} />
                  <span className="dia-avance"><b>{avanceTrabajo(t, jornada > hoy)}</b>{viene && <span> · {viene}</span>}</span>
                  {aviso && <span className={`dia-aviso ${aviso.tono}`}>{aviso.texto}</span>}
                  {acciones && cambiando && <Cambiar maquina={m} trabajo={t} acciones={acciones} onVolver={() => onAbrir(null)} />}
                </div>
              );
            })}
          </article>
        );
      })}
    </div>
  );
}

function Cambiar({ maquina: m, trabajo: t, acciones, onVolver }: {
  maquina: MaquinaDia;
  trabajo: TrabajoDia;
  acciones: AccionesMaquina;
  onVolver: () => void;
}) {
  return (
    <div className="dia-cambiar">
      {abiertos(m).length > 1 && (
        <div className="reg-dos">
          {([[-1, "Hacer antes"], [1, "Hacer después"]] as const).map(([paso, texto]) => {
            const ids = ordenMovido(m, t.orden_produccion.id, paso);
            return (
              <button key={texto} type="button" className="reg-boton" disabled={!ids || acciones.ocupado} onClick={() => ids && acciones.onOrden(m.equipo.id, ids)}>{texto}</button>
            );
          })}
        </div>
      )}
      <b>¿Quitarlo de la máquina? Elige por qué</b>
      <Motivos
        opciones={MOTIVOS_QUITAR}
        confirmar={`Quitar ${kgTexto(t.kg_falta)} kg de ${m.equipo.codigo}`}
        ocupado={acciones.ocupado}
        onEnviar={motivo => acciones.onQuitar(m, t, motivo)}
      />
      {acciones.error && <p className="reg-error" role="alert">{acciones.error}</p>}
      <p className="reg-nota">Lo ya hecho se queda. Si lo van a hacer en otra máquina, no lo quites: se elige al iniciar, en Anotar producción.</p>
      <button type="button" className="reg-enlace" onClick={onVolver}>Volver</button>
    </div>
  );
}
