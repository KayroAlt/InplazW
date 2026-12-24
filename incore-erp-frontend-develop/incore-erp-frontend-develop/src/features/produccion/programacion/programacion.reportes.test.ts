import { describe, expect, it } from "vitest";

import { construirPdfAvance, construirPdfCola, construirPdfCronograma, construirPdfEvaluacion, nombreArchivo } from "./programacion-pdf";
import {
  avanceDeId, etapaActual, etiquetaJornada, faltaMaterial, lineasHabilitar, plazoEntrega, resumenEvaluacion, totalBorrador,
} from "./programacion.reportes";
import type { CandidatoCola, ColaTrabajo, Cronograma, DocumentoCronograma, EvaluacionCronograma, IdBasico } from "./programacion.types";

const maquina = { id: 1, codigo: "EXT-01", nombre: "Extrusora 1", estado: "operativo" };
const orden = { id: 7, numero: "OT-7", estado: "en_proceso" };
const pedido = { id: 3, numero: "PED-3", cliente: "Cliente Andino", fecha_entrega: "2026-12-24T12:00:00Z" };
const producto = { detalle_id: 1, nombre: "Bolsa impresa", medida: "40×60×50", material: "bd negro", unidad: "kg" };

const id = (extra: Partial<IdBasico> = {}): IdBasico => ({
  orden_produccion: orden, pedido, producto, avance_id: 37, importe_bs: "7200", kg_objetivo: "250", sin_kg_objetivo: false,
  ruta: ["Extrusión", "Confección"], objetivo: "250", kg_pt: "50",
  fases: [
    { etapa: "Extrusión", objetivo_kg: "250", hecho_kg: "185", pendiente_kg: "65", avance: 74, estado: "en_curso" },
    { etapa: "Confección", objetivo_kg: "250", hecho_kg: "0", pendiente_kg: "250", avance: 0, estado: "pendiente" },
  ],
  ...extra,
});

const cronograma: Cronograma = {
  id: 50, numero: 100, area: { id: 1, nombre: "Extrusión" }, fecha_inicio: "2026-12-21", fecha_fin: "2026-12-27", semana_iso: 52,
  corte_inicio: null, corte_fin: null, version: 1, estado: "publicado", estado_visual: "vigente", estado_visual_label: "Vigente",
  observaciones: "", motivo_ultimo_cambio: "", origen: null, creado_por: null, publicado_por: null, publicado_en: null,
  cerrado_por: null, cerrado_en: null, puede_cerrar: false, puede_reprogramar: true, puede_editar: false,
};

const candidato = (habilitable: string): CandidatoCola => ({
  linea_id: 1, equipo: maquina, orden_produccion: orden, pedido, producto,
  kg_plan: "100", kg_procesados: "0", kg_no_conformes: "0", kg_en_cola: "0", kg_habilitable: habilitable,
});

describe("reportes de programación", () => {
  it("calcula pendiente y cumplimiento de producto terminado", () => {
    expect(avanceDeId(id())).toEqual({ objetivo: 250, pt: 50, pendiente: 200, cumplimientoPt: 20 });
    expect(avanceDeId(id({ kg_objetivo: null })).pendiente).toBeNull();
    expect(avanceDeId(id({ kg_pt: null })).pt).toBe(0);
  });

  it("describe la etapa actual del ID", () => {
    expect(etapaActual(id())).toBe("En proceso · Extrusión");
    expect(etapaActual(id({ fases: [], ruta_origen: "comercial" }))).toBe("En proceso · Extrusión → Confección · ruta prevista (sin ruta de producción creada)");
    expect(etapaActual(id({ fases: [{ etapa: "Extrusión", objetivo_kg: "1", hecho_kg: "1", pendiente_kg: "0", avance: 100, estado: "finalizado" }] }))).toBe("En proceso · Ruta completa");
  });

  it("indica el plazo de entrega", () => {
    expect(plazoEntrega("2026-12-21", "2026-12-21").texto).toBe("Vence hoy");
    expect(plazoEntrega("2026-12-22T10:00:00Z", "2026-12-21").texto).toBe("Vence mañana");
    expect(plazoEntrega("2026-12-19", "2026-12-21")).toEqual({ texto: "Vencido hace 2 d", tono: "late" });
    expect(plazoEntrega(null, "2026-12-21").tono).toBe("none");
  });

  it("valida los kg de la cola antes de enviarlos", () => {
    expect(lineasHabilitar([candidato("60")], {}).error).toMatch(/al menos un ID/);
    expect(lineasHabilitar([candidato("60")], { 7: "70" }).error).toBe("OT-7: máximo habilitable 60 kg.");
    expect(lineasHabilitar([candidato("60")], { 7: "abc" }).error).toBe("Kg inválidos en OT-7.");
    expect(lineasHabilitar([candidato("60")], { 7: "12,5" })).toEqual({ error: null, lineas: [{ orden_produccion: 7, kg: "12.50" }] });
    expect(totalBorrador({ 1: "10", 2: "2,5", 3: "", 4: "-3" })).toBe(12.5);
  });

  it("etiqueta la jornada de 07:00 a 07:00", () => {
    expect(etiquetaJornada("2026-12-31")).toBe("2026-12-31 07:00 → 2027-01-01 07:00");
    expect(nombreArchivo("Cronograma_N100_V1_Extrusión")).toBe("Cronograma_N100_V1_Extrusion");
  });
});

describe("PDFs de programación", () => {
  it("genera el cronograma, el avance, la cola y la evaluación sin errores", () => {
    const linea = { posicion: 1, fecha_programada: null, orden_produccion: orden, pedido, producto, kg_plan: "100", kg_procesados: "40", kg_no_conformes: "0", kg_saldo: "60" };
    const documento: DocumentoCronograma = {
      cronograma, version: 1, historico: false, estado_label: "Vigente", motivo: "",
      maquinas: [{ equipo: maquina, lineas: Array.from({ length: 40 }, () => linea), totales: { kg_plan: "4000", kg_procesados: "1600", kg_saldo: "2400" } }],
      totales: { kg_plan: "4000", kg_procesados: "1600", kg_saldo: "2400" },
    };
    const pdf = construirPdfCronograma(documento);
    expect(pdf.doc.getNumberOfPages()).toBeGreaterThan(1);

    expect(construirPdfAvance(id(), "21/12/2026").doc.getNumberOfPages()).toBe(1);

    const cola: ColaTrabajo = {
      cronograma, version_consultada: 1, historico: false, jornada: "2026-12-21", jornada_etiqueta: "",
      jornadas: [{ fecha: "2026-12-21", etiqueta: "", hoy: true, pasada: false }],
      maquinas: [{ equipo: maquina, dias: { "2026-12-21": "30" }, total: "30" }],
      equipo_filtrado: null, puede_habilitar: true, motivo_bloqueo: null, candidatos: [],
      trabajos: [{ id: 1, referencia: "COLA-00001", jornada: "2026-12-21", version: 1, equipo: maquina, equipo_real: null, orden_produccion: orden, pedido, producto,
        kg_habilitados: "30", kg_hechos: "10", kg_saldo: "20", estado: "parcial", estado_label: "Parcial", arrastre: false, posicion: 1, puede_retirar: true,
        creado_por: null, creado_en: "", liberado_en: null, motivo_liberacion: "" }],
      resumen: { kg_habilitados: "30", kg_hechos: "10", kg_saldo: "20", kg_arrastre: "0", kg_habilitable: "0", kg_cola_dia: "100", kg_hechos_dia: "68", cumplimiento_dia: 68 },
    };
    expect(construirPdfCola(cola).doc.getNumberOfPages()).toBe(1);

    const evaluacion: EvaluacionCronograma = {
      cronograma, versiones: 2,
      resumen: { kg_plan_inicial: "160", kg_plan_final: "120", kg_procesados: "100", kg_conformes: "90", kg_no_conformes: "10", area_kg_inicial: "500",
        area_kg_ingresos: "680", area_kg_hechos: "300", avance_area: 25.42, kg_falta_material: "40", kg_saldo: "30", kg_habilitados: "30", cumplimiento: 75 },
      filas: [{ equipo: maquina, orden_produccion: orden, pedido, producto, kg_inicial: "100", kg_final: "120", kg_procesados: "90", kg_conformes: "80", kg_no_conformes: "10",
        cumplimiento: 66.67, kg_entrado: "600", kg_salido: "580", avance_id_area: 96.67, kg_falta_material: "40", origen_material: "Extrusión",
        kg_pendiente: "30", kg_habilitados: "30", kg_saldo_area: "150", retirado_del_plan: false }],
      cierre: { cerrado_en: "2026-12-28T12:00:00Z", cerrado_por: "Jefe", siguiente: { id: 2, numero: 101 } },
    };
    expect(construirPdfEvaluacion(evaluacion).doc.getNumberOfPages()).toBe(1);
    expect(resumenEvaluacion(evaluacion).slice(0, 3).map(k => [k.valor, k.detalle])).toEqual([
      ["75,0%", "90,0 conformes de 120,0 kg"], ["100,0 kg", "10,0 kg rechazados"], ["25,4%", "300,0 de 500,0 iniciales + 680,0 ingresados"],
    ]);
    expect(faltaMaterial(evaluacion.filas[0], true)).toBe("Faltaron 40,0 kg de Extrusión");
    expect(faltaMaterial(evaluacion.filas[0], false)).toBe("Falta recibir 40,0 kg de Extrusión");
    expect(faltaMaterial({ ...evaluacion.filas[0], kg_falta_material: "0.00" }, true)).toBeNull();
  });
});
