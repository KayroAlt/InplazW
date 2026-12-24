import { describe, expect, it } from "vitest";

import { datosFicha, textoFuelles } from "./fichaTecnica.model";
import { crearFichaPDF } from "./fichaTecnica.pdf";
import { siguienteVersion } from "./productos.model";
import type { ProductoComercialDetalle } from "./productos.types";

const producto = {
  nombre: "BLS. PEBD 35X42X80 - BLANCO", codigo: "900001", descripcion: "Bolsa", pais_origen: "", numero_homologacion: null,
  subcategoria_nombre: "Tipo boutique", ficha_tecnica: null, presentacion: null,
  versiones: [{
    numero_version: 1, material: "PEBD", color_bolsa: "Blanco", micraje: "80.00", impresion: false, color_impresion: [], capas: "monocapa",
    especificacion_bolsa: { ancho_doblado: "35.00", ancho_desdoblado: "35.00", largo_doblado: "36.00", largo_desdoblado: "42.00", fuelle_inferior: "6.00", tipo_sello: "lateral", tipo_troquel: "boutique", pestana: "sin_pestana" },
  }],
} as unknown as ProductoComercialDetalle;
const valor = (p: ProductoComercialDetalle, etiqueta: string) =>
  datosFicha(p, "Bolsas").secciones.flatMap(s => s.filas).find(([e]) => e === etiqueta)?.[1];

describe("datosFicha", () => {
  it("muestra PENDIENTE hasta que se registra el número de homologación", () => {
    expect(datosFicha(producto, "Bolsas").control).toBe("PENDIENTE");
    expect(datosFicha({ ...producto, numero_homologacion: "301872" }, "Bolsas").control).toBe("301872");
  });
  it("escribe las medidas y deja vacío lo que no se registró", () => {
    expect(valor(producto, "LARGO (DOBLADO)")).toBe("36 cm");
    expect(valor(producto, "ESPESOR (MICRONAJE)")).toBe("80 micras");
    expect(valor(producto, "DETALLES DE FUELLE/PLIEGUE")).toBe("6 cm parte inferior");
    expect(valor(producto, "CONTENIDO POR JABA")).toBeNull();
  });
  it("la versión sale del diseño, no de las correcciones de datos", () => {
    const corregido = { ...producto, versiones: [{ ...producto.versiones[0], numero_version: 4 }] };
    expect(datosFicha(corregido, "Bolsas").version).toBe("1.0");
    const disenos = [{ version: "1.10" }, { version: "1.9" }] as ProductoComercialDetalle["disenos"];
    expect(datosFicha({ ...corregido, disenos }, "Bolsas").version).toBe("1.10");
    expect(siguienteVersion({ disenos })).toBe("1.11");
  });
  it("junta los fuelles laterales iguales", () => {
    expect(textoFuelles({ fuelle_izquierdo: "7.50", fuelle_derecho: "7.50" })).toBe("7,5 cm a cada lado");
    expect(textoFuelles({})).toBeNull();
  });
});

describe("crearFichaPDF", () => {
  it("entra en una hoja aunque los textos sean largos", () => {
    const largo = "Texto largo de prueba para la ficha técnica. ".repeat(8);
    const ficha = { marca: "", area_cobertura: "", presentacion: "Fajo", contenido_base: "", diseno_impresion: "", area_impresion: "",
      proteccion_uv: largo, temperatura: largo, apilamiento: largo, danos_mecanicos: "", limpieza: "", usos: [largo, largo], ventajas: [largo] };
    expect(crearFichaPDF(datosFicha({ ...producto, ficha_tecnica: ficha }, "Bolsas")).getNumberOfPages()).toBe(1);
  });
});
