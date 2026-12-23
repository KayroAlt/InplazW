/** Importa productos desde Excel: primero muestra qué haría y solo guarda al confirmar. */
import { useState } from "react";
import { Download, LoaderCircle, Upload, X } from "lucide-react";

import { productosApi } from "./productos.api";
import { useImportarProductos } from "./productos.hooks";
import type { ResultadoImportacionProductos } from "./productos.types";

const ESTADOS: Record<ResultadoImportacionProductos["detalle"][number]["estado"], string> = {
  error: "No se importa", nuevo: "Nuevo", actualizado: "Se actualiza", sin_cambios: "Sin cambios",
};

export default function ImportarProductosModal({ onClose }: { onClose: () => void }) {
  const importar = useImportarProductos();
  const [archivo, setArchivo] = useState<File | null>(null);
  const [resultado, setResultado] = useState<ResultadoImportacionProductos | null>(null);
  const [errorPlantilla, setErrorPlantilla] = useState(false);

  const enviar = (elegido: File, simular: boolean) =>
    importar.mutate({ archivo: elegido, simular }, { onSuccess: setResultado });

  const descargarPlantilla = async () => {
    setErrorPlantilla(false);
    try {
      const url = URL.createObjectURL(await productosApi.plantilla());
      const enlace = document.createElement("a");
      enlace.href = url;
      enlace.download = "plantilla-productos.xlsx";
      enlace.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch {
      setErrorPlantilla(true);
    }
  };

  const porGuardar = resultado ? resultado.nuevo + resultado.actualizado : 0;
  const cifras = resultado ? [
    ["Nuevos", resultado.nuevo], ["Se actualizan", resultado.actualizado],
    ["Sin cambios", resultado.sin_cambios], ["Fotos", resultado.fotos], ["Con error", resultado.error],
  ] as const : [];

  return (
    <div className="fixed inset-0 z-[60] flex items-center justify-center bg-slate-950/60 p-3 backdrop-blur-sm sm:p-5">
      <section role="dialog" aria-modal="true" aria-labelledby="importar-productos-title" className="flex max-h-[92vh] w-full max-w-4xl flex-col overflow-hidden rounded-2xl border border-border bg-card shadow-2xl">
        <header className="flex items-start justify-between gap-4 border-b border-border px-5 py-4 sm:px-6">
          <div>
            <h2 id="importar-productos-title" className="text-lg font-bold text-foreground">Importar productos desde Excel</h2>
            <p className="mt-1 text-sm text-muted-foreground">CODIGO es el número de homologación: los productos quedan homologados y no se editan a mano. Para completar o corregir uno, cambia el Excel y vuelve a importarlo: se actualiza solo lo que cambió. Una celda vacía no borra nada, y el fuelle, el troquel y la pestaña ya registrados no cambian. El precio sale del color, no de la columna PRECIO. Cada foto debe estar en la columna FOTO DEL PRODUCTO, con su borde superior dentro de la fila del producto; no reemplaza una foto subida a mano.</p>
          </div>
          <button type="button" aria-label="Cerrar" onClick={onClose} className="rounded-lg p-2 text-muted-foreground hover:bg-secondary"><X className="h-5 w-5" /></button>
        </header>

        <div className="space-y-4 overflow-y-auto p-5 sm:p-6">
          <div className="flex flex-col gap-3 sm:flex-row sm:items-end">
            <label className="block flex-1">
              <span className="mb-1.5 block text-xs font-semibold text-muted-foreground">Archivo .xlsx</span>
              <input
                type="file"
                accept=".xlsx"
                className="input w-full"
                disabled={importar.isPending}
                onChange={e => {
                  const elegido = e.target.files?.[0] ?? null;
                  setArchivo(elegido);
                  setResultado(null);
                  importar.reset();
                  if (elegido) enviar(elegido, true);
                }}
              />
            </label>
            <button type="button" onClick={() => void descargarPlantilla()} className="inline-flex items-center justify-center gap-2 rounded-lg border border-border px-4 py-2.5 text-sm font-semibold text-foreground hover:bg-secondary">
              <Download className="h-4 w-4" /> Descargar plantilla
            </button>
          </div>

          {errorPlantilla && <p role="alert" className="text-sm text-red-600">No se pudo descargar la plantilla.</p>}
          {importar.isPending && <p role="status" className="flex items-center gap-2 text-sm text-muted-foreground"><LoaderCircle className="h-4 w-4 animate-spin" />{resultado ? "Importando…" : "Revisando el archivo…"}</p>}
          {importar.error && <p role="alert" className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">{importar.error.message}</p>}

          {resultado && (
            <>
              <p role="status" className={`rounded-lg border px-4 py-3 text-sm font-medium ${resultado.simulado ? "border-blue-200 bg-blue-50 text-blue-800" : "border-emerald-200 bg-emerald-50 text-emerald-800"}`}>
                {resultado.simulado
                  ? `Vista previa de ${resultado.total} filas. Todavía no se guardó nada.`
                  : `Importación terminada: ${resultado.nuevo} nuevos y ${resultado.actualizado} actualizados.`}
              </p>
              <dl className="grid grid-cols-2 gap-3 sm:grid-cols-5">
                {cifras.map(([label, valor]) => (
                  <div key={label} className="rounded-lg border border-border bg-background px-3 py-2">
                    <dt className="text-xs text-muted-foreground">{label}</dt>
                    <dd className={`text-xl font-bold ${label === "Con error" && valor ? "text-red-600" : "text-foreground"}`}>{valor}</dd>
                  </div>
                ))}
              </dl>
              {resultado.detalle.length > 0 && (
                <div className="max-h-80 overflow-auto rounded-lg border border-border">
                  <table className="w-full text-sm">
                    <thead className="sticky top-0 bg-secondary text-left text-xs text-muted-foreground">
                      <tr><th className="px-3 py-2">Código</th><th className="px-3 py-2">Producto</th><th className="px-3 py-2">Resultado</th><th className="px-3 py-2">Observaciones</th></tr>
                    </thead>
                    <tbody className="divide-y divide-border">
                      {resultado.detalle.map((fila, i) => (
                        <tr key={`${fila.codigo}-${i}`}>
                          <td className="px-3 py-2 align-top font-mono text-xs">{fila.codigo || "—"}</td>
                          <td className="px-3 py-2 align-top">{fila.nombre || "—"}</td>
                          <td className={`whitespace-nowrap px-3 py-2 align-top font-semibold ${fila.estado === "error" ? "text-red-600" : ""}`}>{ESTADOS[fila.estado]}</td>
                          <td className="px-3 py-2 align-top text-muted-foreground">{fila.mensajes.join(" ")}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </>
          )}
        </div>

        <footer className="flex justify-end gap-2 border-t border-border px-5 py-4 sm:px-6">
          <button type="button" onClick={onClose} className="rounded-lg border border-border px-4 py-2 text-sm font-semibold text-foreground hover:bg-secondary">{resultado && !resultado.simulado ? "Cerrar" : "Cancelar"}</button>
          {archivo && resultado?.simulado && (
            <button type="button" disabled={!porGuardar || importar.isPending} onClick={() => enviar(archivo, false)} className="inline-flex items-center gap-2 rounded-lg bg-primary px-4 py-2 text-sm font-semibold text-primary-foreground hover:opacity-90 disabled:opacity-50">
              <Upload className="h-4 w-4" /> Importar {porGuardar} {porGuardar === 1 ? "producto" : "productos"}
            </button>
          )}
        </footer>
      </section>
    </div>
  );
}
