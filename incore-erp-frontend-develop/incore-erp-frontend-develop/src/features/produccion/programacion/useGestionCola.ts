import { useState } from "react";

import { useAccionesCola, useCola } from "./programacion.hooks";
import { mensajeError } from "./programacion.model";
import { lineasHabilitar } from "./programacion.reportes";
import type { ColaParams } from "./programacion.types";

/** Consulta de la cola de un cronograma y sus acciones: habilitar, retirar saldo y ordenar. */
export function useGestionCola(planId: number | null, params: ColaParams) {
  const [borrador, setBorrador] = useState<Record<number, string>>({});
  const [retiro, setRetiro] = useState<{ id: number; motivo: string } | null>(null);
  const [mensaje, setMensaje] = useState<{ tipo: "ok" | "error"; texto: string } | null>(null);

  const consulta = useCola(planId, params);
  const acciones = useAccionesCola();
  const cola = consulta.data && consulta.data.cronograma.id === planId ? consulta.data : undefined;
  // Mientras llega la jornada elegida se muestran los datos anteriores: no se permite escribir sobre ellos.
  const ocupado = acciones.habilitar.isPending || acciones.retirar.isPending || acciones.reordenar.isPending
    || consulta.isPlaceholderData;

  const limpiar = () => {
    setBorrador({});
    setRetiro(null);
    setMensaje(null);
  };
  const onError = (error: unknown) => setMensaje({ tipo: "error", texto: mensajeError(error) });

  const habilitar = () => {
    if (!cola || planId === null || consulta.isPlaceholderData) return;
    const r = lineasHabilitar(cola.candidatos, borrador);
    if (r.error) {
      setMensaje({ tipo: "error", texto: r.error });
      return;
    }
    setMensaje(null);
    acciones.habilitar.mutate({ id: planId, jornada: cola.jornada, lineas: r.lineas }, {
      onSuccess: data => {
        setBorrador({});
        setMensaje({ tipo: "ok", texto: data.mensaje ?? "Jornada habilitada." });
      },
      onError,
    });
  };

  const retirar = () => {
    if (!cola || !retiro || planId === null || consulta.isPlaceholderData) return;
    if (!retiro.motivo.trim()) {
      setMensaje({ tipo: "error", texto: "Indica el motivo para retirar el saldo." });
      return;
    }
    acciones.retirar.mutate({ id: planId, habilitacion: retiro.id, motivo: retiro.motivo, jornada: cola.jornada }, {
      onSuccess: data => {
        setRetiro(null);
        setMensaje({ tipo: "ok", texto: data.mensaje ?? "Saldo retirado." });
      },
      onError,
    });
  };

  /** Guarda el orden de una máquina: todos sus trabajos abiertos, del primero al último. */
  const reordenar = (equipo: number, habilitaciones: number[]) => {
    if (!cola || planId === null || ocupado) return;
    setMensaje(null);
    acciones.reordenar.mutate({ id: planId, jornada: cola.jornada, equipo, habilitaciones }, { onError });
  };

  return {
    consulta,
    cola,
    ocupado,
    habilitando: acciones.habilitar.isPending,
    borrador,
    setKg: (ordenId: number, kg: string) => setBorrador(b => ({ ...b, [ordenId]: kg })),
    retiro,
    setRetiro,
    mensaje,
    limpiar,
    habilitar,
    retirar,
    reordenar,
  };
}

export type GestionCola = ReturnType<typeof useGestionCola>;
