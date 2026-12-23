import { describe, expect, it } from "vitest";

import type { MaterialCotizador } from "@/features/cotizador/cotizador.types";

import { opcionesColor, precioDeMargen } from "./productos.model";
import type { PrecioProducto } from "./productos.types";

const fila = (nombre: string, extra: Partial<MaterialCotizador> = {}) =>
  ({ nombre, activo: true, categoria: "COLOR", tipo_material: "PEBD", ...extra }) as MaterialCotizador;
const filas = [
  fila("Rojo"), fila("Café"), fila("Negro alta", { tipo_material: "PEAD" }),
  fila("PP", { categoria: "ESPECIAL", tipo_material: "PP" }), fila("Lila", { activo: false }),
];

describe("opcionesColor", () => {
  it("lista solo los colores activos de baja", () => {
    expect(opcionesColor(filas, "").opciones).toEqual(["Café", "Rojo"]);
  });
  it("reconoce el color actual sin tildes ni mayúsculas", () => {
    expect(opcionesColor(filas, "CAFE")).toEqual({ valor: "Café", opciones: ["Café", "Rojo"] });
  });
  it("conserva un color que no está en el Cotizador", () => {
    expect(opcionesColor(filas, "Fuxia")).toEqual({ valor: "Fuxia", opciones: ["Café", "Rojo", "Fuxia"] });
  });
});

describe("precioDeMargen", () => {
  const precio = { precios: [{ margen: "Mayorista", porcentaje: "15.00" }, { margen: "Cliente final", porcentaje: "25.00" }] } as PrecioProducto;
  it("usa el margen elegido o, si no hay, el más alto", () => {
    expect(precioDeMargen(precio, "Mayorista")?.margen).toBe("Mayorista");
    expect(precioDeMargen(precio, "")?.margen).toBe("Cliente final");
    expect(precioDeMargen({ ...precio, precios: [] }, "")).toBeUndefined();
  });
});
