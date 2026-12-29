/** Pregunta antes de salir de una pantalla con cambios sin guardar: por un enlace, con «Atrás» o al cerrar o recargar. */
import { useEffect } from "react";

/** Lugar de la entrada actual en el historial, que lleva el enrutador. */
const lugar = (estado: unknown) => (estado as { idx?: number } | null)?.idx;

/*
 * Con «Atrás» hay que enterarse antes que el enrutador, y los avisos llegan en el orden en que se piden:
 * por eso se pide al cargar este archivo, y `router.tsx` lo importa.
 */
let alRetroceder: ((e: PopStateEvent) => void) | null = null;
window.addEventListener("popstate", e => alRetroceder?.(e));

export function useSalidaSinGuardar(hayCambios: boolean, pregunta: string) {
  useEffect(() => {
    if (!hayCambios) return;
    const aqui = lugar(window.history.state);
    let volviendo = false;

    const alPulsar = (e: MouseEvent) => {
      const enlace = (e.target as Element).closest?.("a[href]") as HTMLAnchorElement | null;
      const aparte = e.button !== 0 || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey;
      if (!enlace || aparte || (enlace.target && enlace.target !== "_self") || enlace.hasAttribute("download")) return;
      // Otro sitio recarga la página: de eso avisa el navegador.
      if (enlace.origin !== window.location.origin || enlace.pathname === window.location.pathname) return;
      if (window.confirm(pregunta)) return;
      e.preventDefault();
      e.stopPropagation();
    };

    // Si se queda, el enrutador no se entera y se deshace el paso.
    alRetroceder = e => {
      if (volviendo) {
        volviendo = false;
        e.stopImmediatePropagation();
        return;
      }
      const destino = lugar(e.state);
      if (aqui === undefined || destino === undefined || window.confirm(pregunta)) return;
      e.stopImmediatePropagation();
      volviendo = true;
      window.history.go(aqui - destino);
    };

    // El texto de este aviso lo pone el navegador.
    const alCerrar = (e: BeforeUnloadEvent) => e.preventDefault();

    document.addEventListener("click", alPulsar, true);
    window.addEventListener("beforeunload", alCerrar);
    return () => {
      document.removeEventListener("click", alPulsar, true);
      alRetroceder = null;
      window.removeEventListener("beforeunload", alCerrar);
    };
  }, [hayCambios, pregunta]);
}
