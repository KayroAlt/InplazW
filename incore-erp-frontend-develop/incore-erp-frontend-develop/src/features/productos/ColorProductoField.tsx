/** Color de un producto: lista del Cotizador, con el costo que le corresponde según el material. */
import { useMemo, useState } from "react";
import { Plus } from "lucide-react";

import MaterialCotizadorModal from "@/features/cotizador/components/MaterialCotizadorModal";
import { useMaterialesCotizador } from "@/features/cotizador/cotizador.hooks";

import { useCostoColor } from "./productos.hooks";
import { opcionesColor } from "./productos.model";

interface ColorProductoFieldProps {
  material: string;
  color: string;
  onChange: (color: string) => void;
}

export default function ColorProductoField({ material, color, onChange }: ColorProductoFieldProps) {
  const [agregando, setAgregando] = useState(false);
  const { data: filas, isLoading, isError } = useMaterialesCotizador();
  const { data: costo } = useCostoColor(material, color);
  const { opciones, valor } = useMemo(() => opcionesColor(filas ?? [], color), [filas, color]);

  return (
    <div>
      <label className="block">
        <span className="mb-1.5 block text-xs font-semibold text-slate-600">Color<b className="text-red-500"> *</b></span>
        <select
          className="w-full rounded-lg border border-slate-200 bg-white px-3 py-2.5 text-sm text-slate-700 outline-none focus:border-blue-500 focus:ring-2 focus:ring-blue-100"
          value={valor}
          required
          disabled={isLoading}
          onChange={e => onChange(e.target.value)}
        >
          <option value="">{isLoading ? "Cargando colores…" : "Seleccionar"}</option>
          {opciones.map(nombre => <option key={nombre} value={nombre}>{nombre}</option>)}
        </select>
      </label>
      {isError && <p className="mt-1 text-xs text-red-600" role="alert">No se pudieron cargar los colores del Cotizador.</p>}
      {valor && material && costo && (
        <p className={`mt-1 text-xs ${costo.costo_kg ? "text-slate-500" : "text-amber-700"}`}>
          {costo.costo_kg ? <>Costo: <strong>{costo.nombre}</strong>, {costo.costo_kg} Bs/kg</> : `Sin costo en el Cotizador para ${valor} de ${material}: el precio queda pendiente.`}
        </p>
      )}
      <button type="button" onClick={() => setAgregando(true)} className="mt-1 inline-flex items-center gap-1 text-xs font-semibold text-blue-700 hover:underline">
        <Plus className="h-3 w-3" /> Agregar color al Cotizador
      </button>
      <MaterialCotizadorModal
        open={agregando}
        material={null}
        onClose={() => setAgregando(false)}
        onSuccess={nuevo => {
          if (nuevo.categoria === "COLOR" && nuevo.tipo_material === "PEBD") onChange(nuevo.nombre);
          setAgregando(false);
        }}
      />
    </div>
  );
}
