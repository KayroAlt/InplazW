/** Trabajo que todavía no empezó: qué ya está, qué falta y el botón que toca ahora. */
import { useState } from "react";
import { Check, CircleAlert } from "lucide-react";
import { Link } from "react-router-dom";

import { faltaMaquina, opcionMaquina } from "../ejecucion/ejecucion.model";
import { fmt, num } from "../programacion/programacion.model";
import { Campo } from "./Formularios";
import type { Hoja } from "./registro.types";

interface Requisito {
  titulo: string;
  /** null: ya está. */
  falta: string | null;
  /** Dónde se resuelve. */
  boton?: [texto: string, ruta: string];
  detalle?: string;
}

function requisitos(h: Hoja): Requisito[] {
  const o = h.operacion;
  const lista: Requisito[] = [
    { titulo: "Producto aprobado", falta: h.bloqueo, boton: ["Ir a Aceptar y homologar", `/produccion/liberacion?id=${h.orden_produccion.id}`] },
    { titulo: "Aprobado por el Jefe de Producción", falta: h.ruta_aprobada ? null : "Avísale que falta aprobar la ruta." },
  ];
  if (o.mezcla) {
    lista.push({
      titulo: "Mezcla recibida", falta: o.mezcla.impide_iniciar, boton: ["Ir a recibir la mezcla", "/produccion/materiales?vista=distribucion"],
      detalle: num(o.mezcla.disponible) > 0 ? `${fmt(o.mezcla.disponible, 2)} kg` : undefined,
    });
  }
  if (o.paso === "recibir") {
    lista.push({ titulo: "Material recibido", falta: `Vienen ${fmt(o.wip.por_recibir, 2)} kg en camino. Confirma que llegaron.`, boton: ["Ir a recibir el material", "/produccion/wip"] });
  } else if (o.paso === "esperar") {
    lista.push({ titulo: "Material recibido", falta: "El área anterior todavía no entregó nada.", boton: ["Ver las entregas", "/produccion/wip"] });
  } else if (num(o.wip.recibido) > 0) {
    lista.push({ titulo: "Material recibido", falta: null, detalle: `${fmt(o.wip.recibido, 2)} kg` });
  }
  if (o.ocupada_por) lista.push({ titulo: "Máquina libre", falta: faltaMaquina(o) });
  return lista;
}

export function ParaIniciar({ hoja: h, ocupado, onIniciar, onMaquina }: {
  hoja: Hoja;
  ocupado: boolean;
  onIniciar: () => void;
  onMaquina: (equipo: number) => void;
}) {
  const [cambia, setCambia] = useState(false);
  const o = h.operacion;
  const lista = requisitos(h);
  const faltan = lista.filter(r => r.falta);
  const resolver = faltan.find(r => r.boton)?.boton;
  return (
    <section className="pid-card reg-tarjeta" aria-label="Iniciar">
      <h2>{!faltan.length ? "Todo listo para iniciar" : faltan.length === 1 ? "Falta una cosa para iniciar" : `Faltan ${faltan.length} cosas para iniciar`}</h2>
      <ul className="reg-pasos">
        {lista.map(r => (
          <li key={r.titulo} className={r.falta ? "falta" : undefined}>
            {r.falta ? <CircleAlert aria-label="Falta" /> : <Check aria-label="Listo" />}
            <span><b>{r.titulo}</b>{(r.falta ?? r.detalle) && <small>{r.falta ?? r.detalle}</small>}</span>
          </li>
        ))}
      </ul>
      {resolver && <Link className="reg-boton azul" to={resolver[1]}>{resolver[0]}</Link>}
      {h.puede_ejecutar && <button type="button" className="reg-boton verde" disabled={ocupado || faltan.length > 0} onClick={onIniciar}>Iniciar en {o.equipo.codigo}</button>}
      {h.ruta_aprobada && h.puede_gestionar && o.alternativas.length > 1 && (cambia ? (
        <Campo label="Máquina en la que se trabajará">
          <select className="pid-select" value={o.equipo.id} disabled={ocupado} onChange={e => onMaquina(Number(e.target.value))}>
            {o.alternativas.map(a => <option key={a.id} value={a.id}>{opcionMaquina(a)}</option>)}
          </select>
        </Campo>
      ) : (
        <p className="reg-resumen"><span>¿Vas a usar otra máquina?</span><button type="button" className="reg-enlace" onClick={() => setCambia(true)}>Cambiar máquina</button></p>
      ))}
    </section>
  );
}
