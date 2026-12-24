/** Versión del diseño impreso: historial y «Cambiar diseño» (1.0 → 1.1, mismo N.º de homologación). */
import { useEffect, useMemo, useState } from "react";
import { ImageOff, LoaderCircle, Palette } from "lucide-react";

import { mensajeError } from "@/features/produccion/programacion/programacion.model";
import { useCambiarDiseno } from "./productos.hooks";
import { siguienteVersion, versionDiseno } from "./productos.model";
import type { ProductoComercialDetalle } from "./productos.types";

const CAMPO = "w-full rounded-lg border border-border bg-background px-3 py-2 text-sm text-foreground";

function FormularioDiseno({ producto, onCerrar }: { producto: ProductoComercialDetalle; onCerrar: () => void }) {
  const [arte, setArte] = useState<File | null>(null);
  const [cambio, setCambio] = useState("");
  const cambiar = useCambiarDiseno();
  const vistaPrevia = useMemo(() => (arte ? URL.createObjectURL(arte) : null), [arte]);
  useEffect(() => () => { if (vistaPrevia) URL.revokeObjectURL(vistaPrevia); }, [vistaPrevia]);
  const nueva = siguienteVersion(producto);

  return (
    <form
      className="mt-3 space-y-3 rounded-lg border border-border bg-background p-4"
      onSubmit={e => {
        e.preventDefault();
        if (arte) cambiar.mutate({ id: producto.id, arte, cambio: cambio.trim() }, { onSuccess: onCerrar });
      }}
    >
      <p className="text-sm text-foreground">
        El producto sigue con el N.º <strong>{producto.numero_homologacion}</strong> y pasa a la versión <strong>{nueva}</strong>.
        Los pedidos ya hechos siguen con la {versionDiseno(producto)}.
      </p>
      <label className="block">
        <span className="mb-1 block text-xs font-medium text-muted-foreground">Arte nuevo (JPG o PNG)</span>
        <input type="file" required accept="image/jpeg,image/png,image/webp" className={CAMPO} onChange={e => setArte(e.target.files?.[0] ?? null)} />
      </label>
      {vistaPrevia && <img src={vistaPrevia} alt="Vista previa del arte nuevo" className="h-40 w-full rounded-lg border border-border object-contain" />}
      <label className="block">
        <span className="mb-1 block text-xs font-medium text-muted-foreground">¿Qué cambió?</span>
        <textarea required rows={2} maxLength={500} value={cambio} placeholder="Ej. El cliente cambió su logo" className={CAMPO} onChange={e => setCambio(e.target.value)} />
      </label>
      {cambiar.error && <p role="alert" className="text-sm text-red-600">{mensajeError(cambiar.error)}</p>}
      <div className="flex justify-end gap-2">
        <button type="button" disabled={cambiar.isPending} onClick={onCerrar} className="rounded-lg border border-border px-4 py-2 text-sm font-semibold text-foreground hover:bg-secondary disabled:opacity-50">Cancelar</button>
        <button type="submit" disabled={!arte || !cambio.trim() || cambiar.isPending} className="inline-flex items-center gap-2 rounded-lg bg-primary px-4 py-2 text-sm font-semibold text-primary-foreground hover:opacity-90 disabled:opacity-50">
          {cambiar.isPending && <LoaderCircle className="h-4 w-4 animate-spin" />}Guardar como {nueva}
        </button>
      </div>
    </form>
  );
}

export default function VersionesDiseno({ producto, impreso }: { producto: ProductoComercialDetalle; impreso: boolean }) {
  const [abierto, setAbierto] = useState(false);
  const puedeCambiar = impreso && producto.estado_homologacion === "homologado";
  if (!puedeCambiar && !producto.disenos.length) return null;

  return (
    <section className="mt-5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="text-sm font-semibold text-foreground">Diseño impreso · versión {versionDiseno(producto)}</h3>
        {puedeCambiar && !abierto && (
          <button type="button" onClick={() => setAbierto(true)} className="inline-flex items-center gap-2 rounded-lg border border-border px-3 py-2 text-sm font-semibold text-foreground hover:bg-secondary">
            <Palette className="h-4 w-4" />Cambiar diseño
          </button>
        )}
      </div>
      {abierto && <FormularioDiseno producto={producto} onCerrar={() => setAbierto(false)} />}
      {producto.disenos.length > 0 && (
        <ul className="mt-3 divide-y divide-border rounded-lg border border-border">
          {producto.disenos.map((d, i) => (
            <li key={d.id} className="flex items-center gap-3 p-3">
              {d.arte
                ? <a href={d.arte} target="_blank" rel="noreferrer" title="Abrir el arte en grande"><img src={d.arte} alt={`Arte de la versión ${d.version}`} className="h-14 w-14 rounded-md border border-border bg-white object-contain" /></a>
                : <span title="Sin imagen guardada" className="flex h-14 w-14 shrink-0 items-center justify-center rounded-md border border-border text-muted-foreground"><ImageOff className="h-5 w-5" /></span>}
              <div className="min-w-0 text-sm">
                <p className="font-semibold text-foreground">{d.version}{i === 0 && <span className="ml-2 text-xs font-medium text-success">Vigente</span>}</p>
                <p className="break-words text-foreground">{d.cambio}</p>
                <p className="text-xs text-muted-foreground">{new Date(d.fecha).toLocaleDateString("es-BO")}{d.usuario && ` · ${d.usuario}`}</p>
              </div>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
