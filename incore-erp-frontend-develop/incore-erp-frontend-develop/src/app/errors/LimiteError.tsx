/** Si una pantalla no se puede abrir, lo dice en su lugar y deja el resto (el menú) como estaba. */
import { Component, useEffect, useState, type ReactNode } from "react";

/** Falla al bajar el archivo de la pantalla: sin red, o porque se instaló una versión nueva. Cada navegador lo dice distinto. */
const SIN_ARCHIVO = /dynamically imported module|importing a module script|loading chunk|failed to fetch/i;

function Aviso({ sinArchivo }: { sinArchivo: boolean }) {
  const [sigue, setSigue] = useState(false);
  // Recargar sin red cambiaría este aviso por la página de error del navegador.
  const recargar = () => {
    fetch(window.location.href, { method: "HEAD", cache: "no-store" }).then(() => window.location.reload(), () => setSigue(true));
  };
  useEffect(() => {
    if (!sinArchivo) return;
    window.addEventListener("online", recargar);
    return () => window.removeEventListener("online", recargar);
  }, [sinArchivo]);

  return (
    <div role="alert" className="mx-auto my-10 max-w-md rounded-lg border border-border bg-card p-6 text-center text-foreground">
      <h2 className="text-lg font-semibold">{sinArchivo ? "No se pudo abrir la pantalla" : "Esta pantalla tuvo una falla"}</h2>
      <p className="mt-2 text-sm text-muted-foreground">
        {sinArchivo ? "No hay conexión con el sistema. Se abrirá sola cuando vuelva." : "Vuelve a cargarla. Si sigue igual, avisa a quien administra el sistema."}
      </p>
      {sigue && <p className="mt-2 text-sm font-medium">Todavía no hay conexión.</p>}
      <button type="button" onClick={recargar} className="mt-4 rounded-md bg-primary px-4 py-2 text-sm font-medium text-primary-foreground">
        Volver a intentar
      </button>
    </div>
  );
}

/** Al cambiar `ruta` vuelve a intentarlo: ir a otra pantalla la abre con normalidad. */
export class LimiteError extends Component<{ ruta?: string; children: ReactNode }, { error: Error | null }> {
  state = { error: null as Error | null };

  static getDerivedStateFromError(error: Error) {
    return { error };
  }

  componentDidUpdate({ ruta }: { ruta?: string }) {
    if (this.state.error && ruta !== this.props.ruta) this.setState({ error: null });
  }

  render() {
    const { error } = this.state;
    return error ? <Aviso sinArchivo={SIN_ARCHIVO.test(error.message)} /> : this.props.children;
  }
}
