import { useState, type FormEvent } from "react";

import { Ventana } from "../programacion/components/Reportes";
import { fmt, num } from "../programacion/programacion.model";
import { materialesApi, useAccion, useNecesidades } from "./materiales.api";
import { leerNumero } from "./materiales.model";
import type { MezclaRef } from "./materiales.types";
import { Aviso, Campo } from "./partes";

const kg = (n: number | string | null) => fmt(n, 3);

/** Entrega mezcla del saldo a un ID; queda en tránsito hasta que Extrusión la recibe. */
export function FormSalida({ mezcla, saldo, idInicial, onCerrar }: { mezcla: MezclaRef; saldo: number; idInicial?: number; onCerrar: () => void }) {
  const accion = useAccion();
  const q = useNecesidades();
  const [id, setId] = useState(idInicial ? String(idInicial) : "");
  // null: todavía propone el máximo del ID elegido.
  const [escrita, setEscrita] = useState<string | null>(null);
  const [observaciones, setObservaciones] = useState("");
  const ids = (q.data?.ids ?? []).filter(i => i.mezcla === mezcla.id && num(i.kg_por_suministrar) > 0);
  const elegido = ids.find(i => String(i.orden_produccion.id) === id);
  const maximo = elegido ? Math.min(num(elegido.kg_por_suministrar), saldo) : 0;
  const cantidad = escrita ?? (elegido ? String(maximo) : "");
  const valor = leerNumero(cantidad);
  const excede = valor !== null && elegido !== undefined && valor > maximo;

  const enviar = (e: FormEvent) => {
    e.preventDefault();
    accion.mutate(() => materialesApi.salida(Number(id), String(valor), observaciones.trim()), { onSuccess: onCerrar });
  };

  return (
    <Ventana abierta onCerrar={onCerrar} titulo={`Salida de ${mezcla.nombre}`} subtitulo={`${mezcla.codigo} · saldo ${kg(saldo)} kg`}>
      <form className="mat-form" onSubmit={enviar}>
        <Aviso error={accion.error ?? q.error} />
        {q.isLoading ? <p>Cargando…</p> : ids.length === 0 ? (
          <p>Ningún ID con esta mezcla necesita material hoy según la cola de Extrusión.</p>
        ) : (
          <>
            <Campo label="ID que recibe">
              <select
                className="pid-select"
                value={id}
                onChange={e => { setId(e.target.value); setEscrita(null); }}
              >
                <option value="">Elegir ID…</option>
                {ids.map(i => <option key={i.orden_produccion.id} value={i.orden_produccion.id}>{i.orden_produccion.numero} · {i.producto?.nombre ?? "Producto"} · necesita {kg(i.kg_por_suministrar)} kg</option>)}
              </select>
            </Campo>
            <Campo label="Kg"><input className="pid-input" inputMode="decimal" value={cantidad} onChange={e => setEscrita(e.target.value)} /></Campo>
            <Campo label="Observaciones"><input className="pid-input" maxLength={255} value={observaciones} onChange={e => setObservaciones(e.target.value)} /></Campo>
            {excede && <p className="eje-error">Máximo para este ID: {kg(maximo)} kg.</p>}
            <button type="submit" className="pid-btn blue" disabled={!elegido || !valor || excede || accion.isPending}>Registrar salida</button>
          </>
        )}
      </form>
    </Ventana>
  );
}
