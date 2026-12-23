/** Sube o cambia la foto del producto. Sirve también para productos homologados. */
import { useRef } from "react";
import { Camera, LoaderCircle } from "lucide-react";

import { mensajeError } from "@/features/produccion/programacion/programacion.model";
import { useSubirFoto } from "./productos.hooks";

export default function SubirFotoButton({ productoId, tieneFoto }: { productoId: number; tieneFoto: boolean }) {
  const entrada = useRef<HTMLInputElement>(null);
  const subir = useSubirFoto();
  const texto = subir.isPending ? "Subiendo…" : tieneFoto ? "Cambiar foto" : "Subir foto";

  return (
    <div className="flex flex-wrap items-center gap-2">
      <input
        ref={entrada}
        type="file"
        accept="image/jpeg,image/png,image/webp"
        aria-label="Foto del producto"
        className="hidden"
        onChange={e => {
          const foto = e.target.files?.[0];
          e.target.value = ""; // permite elegir de nuevo el mismo archivo
          if (foto) subir.mutate({ id: productoId, foto });
        }}
      />
      <button
        type="button"
        disabled={subir.isPending}
        onClick={() => entrada.current?.click()}
        className="inline-flex items-center gap-2 rounded-lg border border-border px-4 py-2 text-sm font-semibold text-foreground hover:bg-secondary disabled:opacity-50"
      >
        {subir.isPending ? <LoaderCircle className="h-4 w-4 animate-spin" /> : <Camera className="h-4 w-4" />}
        {texto}
      </button>
      {subir.error && <p role="alert" className="text-sm text-red-600">{mensajeError(subir.error)}</p>}
    </div>
  );
}
