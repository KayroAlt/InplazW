
import { useEffect, useMemo, useState } from "react";
import { X, Download, FileText, LoaderCircle } from "lucide-react";

import { datosFicha } from "./fichaTecnica.model";
import { crearFichaPDF } from "./fichaTecnica.pdf";
import { useFotoProducto, useProductoAlDia } from "./productos.hooks";
import SubirFotoButton from "./SubirFotoButton";
import type { Producto } from "./productos.types";
import "./productos-oscuro.css";

interface FichaTecnicaPDFProps {
  producto: Producto;
  categoria: string;
  onClose: () => void;
}

export default function FichaTecnicaPDF({ producto, categoria, onClose }: FichaTecnicaPDFProps) {
  const [urlPDF, setUrlPDF] = useState<string | null>(null);
  const [errorPDF, setErrorPDF] = useState(false);
  // Se pide de nuevo al abrir: el número de homologación pudo registrarse en otra pantalla o equipo.
  const { data, isFetchedAfterMount, isError } = useProductoAlDia(producto.id);

  const urlFoto = isFetchedAfterMount ? data?.imagen : null;
  const { data: foto, isLoading: cargandoFoto, isError: errorFoto } = useFotoProducto(urlFoto);

  const nombreArchivo = `FT_${producto.codigo || producto.id}.pdf`;

  const pdf = useMemo(
    () => (data && isFetchedAfterMount && !isError && !cargandoFoto ? crearFichaPDF(datosFicha(data, categoria), foto) : null),
    [data, isFetchedAfterMount, isError, categoria, cargandoFoto, foto],
  );

  useEffect(() => {
    if (!pdf) return;
    let url: string | null = null;

    try {
      url = URL.createObjectURL(pdf.output("blob"));
      setUrlPDF(url);
      setErrorPDF(false);
    } catch {
      setErrorPDF(true);
      setUrlPDF(null);
    }

    return () => {
      if (url) URL.revokeObjectURL(url);
    };
  }, [pdf]);

  return (
    <div
      className="tema-productos fixed inset-0 z-[100] flex items-center justify-center bg-black/60 p-3 sm:p-6"
      onClick={onClose}
    >
      <section
        role="dialog"
        aria-modal="true"
        aria-label="Vista previa de ficha técnica"
        className="flex max-h-[95vh] w-full max-w-5xl flex-col overflow-hidden rounded-2xl bg-white shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        <header className="flex items-center justify-between gap-3 border-b px-5 py-3">
          <div className="flex items-center gap-3">
            <FileText className="text-emerald-700" size={22} />
            <div>
              <h2 className="text-sm font-semibold text-slate-900">
                Vista previa · {nombreArchivo}
              </h2>
              <p className="text-xs text-slate-500">
                Ficha técnica de {producto.nombre}
              </p>
            </div>
          </div>

          <button
            type="button"
            onClick={onClose}
            aria-label="Cerrar"
            className="rounded-lg p-2 hover:bg-slate-100"
          >
            <X size={20} />
          </button>
        </header>

        <main className="min-h-0 flex-1 overflow-auto bg-slate-100 p-4">
          {errorFoto && <p role="alert" className="mb-3 text-sm text-red-600">No se pudo cargar la foto: la ficha sale sin ella.</p>}
          {errorPDF || isError ? (
            <p className="p-8 text-center text-sm text-red-600">
              No se pudo generar el PDF.
            </p>
          ) : urlPDF ? (
            <iframe
              title={`Ficha técnica ${producto.codigo}`}
              src={urlPDF}
              className="h-[65vh] min-h-[400px] w-full rounded-lg bg-white"
            />
          ) : (
            <div className="flex min-h-64 items-center justify-center gap-2 text-sm text-slate-500">
              <LoaderCircle size={18} className="animate-spin" />
              Generando PDF...
            </div>
          )}
        </main>

        <footer className="flex flex-wrap justify-end gap-2 border-t px-5 py-3">
          {data && <div className="mr-auto"><SubirFotoButton productoId={producto.id} tieneFoto={Boolean(data.imagen)} /></div>}
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg border px-4 py-2 text-sm font-semibold text-slate-700 hover:bg-slate-50"
          >
            Cerrar
          </button>

          <button
            type="button"
            disabled={!pdf || !urlPDF || errorPDF}
            onClick={() => pdf?.save(nombreArchivo)}
            className="inline-flex items-center gap-2 rounded-lg bg-emerald-700 px-4 py-2 text-sm font-semibold text-white hover:bg-emerald-800 disabled:opacity-50"
          >
            <Download size={17} />
            Descargar PDF
          </button>
        </footer>
      </section>
    </div>
  );
}
