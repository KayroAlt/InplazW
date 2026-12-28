/** Listas largas: que la pantalla lleve sola a donde se va a trabajar y que al volver se siga en el mismo punto. */
import { useEffect, useLayoutEffect, useRef } from "react";
import { useLocation, useNavigationType } from "react-router-dom";

/** Alto que tapa la cabecera fija, con un respiro. */
const CABECERA = 80;
const RESPIRO = 16;

/** Mueve la página lo justo para ver el elemento. Si no cabe entero, manda su comienzo. */
export function aLaVista(el: Element | null | undefined) {
  if (!el) return;
  const { top, bottom } = el.getBoundingClientRect();
  if (top >= CABECERA && bottom <= window.innerHeight) return;
  const cabe = bottom - top <= window.innerHeight - CABECERA - RESPIRO;
  window.scrollTo(0, window.scrollY + (top < CABECERA || !cabe ? top - CABECERA : bottom - window.innerHeight + RESPIRO));
}

/** Como `aLaVista`, pero solo pide ver el comienzo: para detalles más altos que la pantalla. */
function comienzoALaVista(el: Element | null) {
  if (!el) return;
  const { top } = el.getBoundingClientRect();
  if (top < CABECERA || top > window.innerHeight / 2) window.scrollTo(0, window.scrollY + top - CABECERA);
}

/** Lleva la vista a lo que se abre dentro de una lista. `selector` lo encuentra ya abierto. */
export function useAbiertoALaVista(abierto: unknown, selector: string) {
  useEffect(() => { if (abierto) aLaVista(document.querySelector(selector)); }, [abierto, selector]);
}

/** Dónde quedó cada pantalla del historial del navegador. */
const puntos = new Map<string, number>();

/** Al entrar a la pantalla o cambiar de vista empieza arriba; con «Atrás» vuelve al punto donde estaba. */
export function usePosicion() {
  const { key } = useLocation();
  const atras = useNavigationType() === "POP";
  useLayoutEffect(() => {
    const punto = atras ? puntos.get(key) ?? 0 : 0;
    let intentos = 0;
    let espera = 0;
    const ir = () => {
      window.scrollTo(0, punto);
      // La lista puede tardar un momento en tener su alto.
      if (window.scrollY < punto - 1 && intentos++ < 20) espera = window.setTimeout(ir, 50);
    };
    ir();
    const anotar = () => { puntos.set(key, window.scrollY); };
    window.addEventListener("scroll", anotar, { passive: true });
    return () => { window.clearTimeout(espera); window.removeEventListener("scroll", anotar); };
  }, [key, atras]);
}

/**
 * Lista con su detalle. En la computadora están lado a lado y la lista tiene su propio desplazamiento;
 * en el celular se ve uno a la vez. `elegido` es lo que eligió la persona, no lo que se abre solo.
 */
export function useListaDetalle(elegido: number | null, listo: boolean) {
  const lista = useRef<HTMLDivElement>(null);
  const detalle = useRef<HTMLDivElement>(null);
  const punto = useRef(0);
  const entro = useRef(false);
  useLayoutEffect(() => {
    if (!listo) return;
    if (!entro.current) {
      entro.current = true;
      window.scrollTo(0, 0);
      const caja = lista.current;
      const fila = caja?.querySelector("[data-elegida=true]");
      if (caja && fila) caja.scrollTop += fila.getBoundingClientRect().top - caja.getBoundingClientRect().top - caja.clientHeight / 3;
    } else if (elegido !== null) {
      comienzoALaVista(detalle.current);
    } else {
      window.scrollTo(0, punto.current);
    }
    if (elegido !== null) return;
    const anotar = () => { punto.current = window.scrollY; };
    window.addEventListener("scroll", anotar, { passive: true });
    return () => window.removeEventListener("scroll", anotar);
  }, [elegido, listo]);
  return { lista, detalle };
}
