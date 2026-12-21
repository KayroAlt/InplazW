import type { ReactNode } from "react";
import { useEffect, useState } from "react";
import {
  ordenesTrabajoApi,
  type CatalogoDisolvente,
  type CatalogoRodilloFlexografia,
  type CatalogoDiseno,
  type CatalogoPintura,
  type ParametrosExtrusionOT,
  type ParametrosFlexografiaOT,
  type ColorParametroFlexografiaOT,
  type ParametrosConfeccionOT,
} from "../ordenes-trabajo-api";

type Change<T> = (
  field: keyof T,
  value: string | number | boolean | string[] | ColorParametroFlexografiaOT[] | null
) => void;

function Field({
  label,
  value,
  onChange,
  type = "text",
  suffix,
  min,
  step,
  children,
}: {
  label: string;
  value: string | number | null | undefined;
  onChange?: (v: string) => void;
  type?: string;
  suffix?: string;
  min?: number;
  step?: number | "any";
  children?: ReactNode;
}) {
  return (
    <label className="block min-w-0 space-y-1.5 text-sm">
      <span className="font-medium">{label}</span>
      {children ?? (
        <span className="flex h-10 items-center rounded-md border border-border bg-background focus-within:border-primary">
          <input
            type={type}
            step={type === "number" ? step ?? "any" : undefined}
            min={type === "number" ? min : undefined}
            value={value ?? ""}
            onChange={(e) => onChange?.(e.target.value)}
            className="h-full min-w-0 flex-1 rounded-md bg-transparent px-3 outline-none"
          />
          {suffix && (
            <span className="px-3 text-xs text-muted-foreground">{suffix}</span>
          )}
        </span>
      )}
    </label>
  );
}

function SelectField({
  label,
  value,
  options,
  onChange,
  placeholder = "Seleccionar",
  disabled = false,
}: {
  label: string;
  value: string | number | null | undefined;
  options: { value: string | number; label: string }[];
  onChange: (v: string) => void;
  placeholder?: string;
  disabled?: boolean;
}) {
  return (
    <Field label={label} value={value}>
      <select
        value={value ?? ""}
        disabled={disabled}
        onChange={(e) => onChange(e.target.value)}
        className="h-10 w-full rounded-md border border-border bg-background px-3 disabled:cursor-not-allowed disabled:opacity-70"
      >
        <option value="">{placeholder}</option>
        {options.map((option) => (
          <option key={option.value} value={option.value}>
            {option.label}
          </option>
        ))}
      </select>
    </Field>
  );
}

function ThreeColumnLayout({ children }: { children: ReactNode }) {
  return (
    <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">{children}</div>
  );
}

function TwoColumnLayout({ children }: { children: ReactNode }) {
  return (
    <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">{children}</div>
  );
}

function Column({ children }: { children: ReactNode }) {
  return <div className="min-w-0 space-y-3">{children}</div>;
}

type ModoFuelle = "ninguno" | "simetrico" | "asimetrico";

function determinarModoFuelle(
  izquierdo: string | null,
  derecho: string | null,
): ModoFuelle {
  const leerMedida = (medida: string | null): number | null => {
    if (medida === null || medida.trim() === "") return null;
    const numero = Number(medida);
    return Number.isFinite(numero) ? numero : null;
  };
  const medidaIzquierda = leerMedida(izquierdo);
  const medidaDerecha = leerMedida(derecho);
  if (medidaIzquierda === null && medidaDerecha === null) return "ninguno";
  if (medidaIzquierda !== null && medidaDerecha !== null && medidaIzquierda === medidaDerecha) {
    return "simetrico";
  }
  return "asimetrico";
}

export function ExtrusionOTFields({
  value,
  onChange,
}: {
  value: ParametrosExtrusionOT;
  onChange: Change<ParametrosExtrusionOT>;
}) {
  const text = (key: keyof ParametrosExtrusionOT, v: string) =>
    onChange(key, v);

  const num = (key: keyof ParametrosExtrusionOT, v: string) =>
    onChange(key, v === "" ? null : Number(v));

  const widthChange = (key: keyof ParametrosExtrusionOT, v: string) => {
    const n = v === "" ? null : Number(v);
    onChange(key, n);
    if (
      (key === "fuelle_izquierdo" || key === "fuelle_derecho") &&
      v !== ""
    ) {
      onChange("fuelle", true);
    }

    const desdoblado =
      key === "ancho_desdoblado" ? n : Number(value.ancho_desdoblado);
    const izquierdo =
      key === "fuelle_izquierdo" ? n : Number(value.fuelle_izquierdo);
    const derecho =
      key === "fuelle_derecho" ? n : Number(value.fuelle_derecho);

    if (
      desdoblado !== null &&
      Number.isFinite(desdoblado) &&
      Number.isFinite(izquierdo) &&
      Number.isFinite(derecho)
    ) {
      onChange(
        "ancho_extrusion",
        Math.max(0, desdoblado - (izquierdo || 0) - (derecho || 0))
      );
    }
  };

  const modoFuelleLateral = determinarModoFuelle(
    value.fuelle_izquierdo,
    value.fuelle_derecho,
  );
  const modoFuelleSuperiorInferior = determinarModoFuelle(
    value.fuelle_superior,
    value.fuelle_inferior,
  );

  const cambiarFuelleLateralSimetrico = (v: string) => {
    widthChange("fuelle_izquierdo", v);
    widthChange("fuelle_derecho", v);
    if (v !== "") onChange("fuelle", true);
  };

  const cambiarFuelleSuperiorInferiorSimetrico = (v: string) => {
    const medida = v === "" ? null : Number(v);
    onChange("fuelle_superior", medida);
    onChange("fuelle_inferior", medida);
    if (v !== "") onChange("fuelle", true);
  };

  return (
    <ThreeColumnLayout>
      {/* Columna 1: dimensiones y datos principales de extrusión */}
      <Column>
        <Field
          label="Ancho desdoblado"
          value={value.ancho_desdoblado}
          type="number"
          suffix="cm"
          onChange={(v) => widthChange("ancho_desdoblado", v)}
        />
        <Field
          label="Espesor (micraje)"
          value={value.micraje}
          type="number"
          suffix="µm"
          onChange={(v) => num("micraje", v)}
        />
        <Field
          label="Metros"
          value={value.metros}
          type="number"
          suffix="m"
          onChange={(v) => num("metros", v)}
        />
        <Field
          label="Material"
          value={value.material}
          onChange={(v) => text("material", v)}
        />
      </Column>

      {/* Columna 2: tratamientos y procesos */}
      <Column>
        <SelectField
          label="Tratado"
          value={value.tratado}
          disabled
          options={[
            ...(value.tratado &&
            !["1 CARA", "2 CARAS", "NO"].includes(value.tratado)
              ? [{ value: value.tratado, label: `${value.tratado} (histórico)` }]
              : []),
            { value: "1 CARA", label: "1 Cara" },
            { value: "2 CARAS", label: "2 Caras" },
            { value: "NO", label: "No" },
          ]}
          onChange={(v) => text("tratado", v)}
        />
        <Field
          label="Refilado"
          value={value.refilado}
          onChange={(v) => text("refilado", v)}
        />
        <Field
          label="Laminado"
          value={value.laminado}
          onChange={(v) => text("laminado", v)}
        />
        <Field
          label="Medio"
          value={value.medio}
          onChange={(v) => text("medio", v)}
        />
      </Column>

      {/* Columna 3: fuelles y ancho plegado */}
      <Column>
        {modoFuelleLateral === "simetrico" && (
          <Field
            label="Fuelle"
            value={value.fuelle_izquierdo}
            type="number"
            min={0}
            suffix="cm"
            onChange={cambiarFuelleLateralSimetrico}
          />
        )}
        {modoFuelleLateral === "asimetrico" && (
          <>
            <Field
              label="Fuelle 1 (izquierdo)"
              value={value.fuelle_izquierdo}
              type="number"
              min={0}
              suffix="cm"
              onChange={(v) => widthChange("fuelle_izquierdo", v)}
            />
            <Field
              label="Fuelle 2 (derecho)"
              value={value.fuelle_derecho}
              type="number"
              min={0}
              suffix="cm"
              onChange={(v) => widthChange("fuelle_derecho", v)}
            />
          </>
        )}
        {modoFuelleSuperiorInferior === "simetrico" && (
          <Field
            label="Fuelle superior/inferior"
            value={value.fuelle_superior}
            type="number"
            min={0}
            suffix="cm"
            onChange={cambiarFuelleSuperiorInferiorSimetrico}
          />
        )}
        {modoFuelleSuperiorInferior === "asimetrico" && (
          <>
            <Field
              label="Fuelle superior"
              value={value.fuelle_superior}
              type="number"
              min={0}
              suffix="cm"
              onChange={(v) => num("fuelle_superior", v)}
            />
            <Field
              label="Fuelle inferior"
              value={value.fuelle_inferior}
              type="number"
              min={0}
              suffix="cm"
              onChange={(v) => num("fuelle_inferior", v)}
            />
          </>
        )}
        {modoFuelleLateral === "ninguno" && modoFuelleSuperiorInferior === "ninguno" && (
          <SelectField
            label="Fuelle"
            value={
              value.fuelle === null ? "" : value.fuelle ? "true" : "false"
            }
            options={[
              { value: "true", label: "Sí" },
              { value: "false", label: "No" },
            ]}
            onChange={(v) =>
              onChange("fuelle", v === "" ? null : v === "true")
            }
          />
        )}
        <Field
          label="Ancho plegado (ancho doblado)"
          value={value.ancho_extrusion}
          type="number"
          suffix="cm"
          onChange={(v) => num("ancho_extrusion", v)}
        />
      </Column>
    </ThreeColumnLayout>
  );
}

export function FlexografiaOTFields({
  value,
  onChange,
  carasImpresion,
  tipoImpresionProducto = "",
  readOnly = false,
}: {
  value: ParametrosFlexografiaOT;
  onChange: Change<ParametrosFlexografiaOT>;
  carasImpresion: "una_cara" | "dos_caras" | "";
  tipoImpresionProducto?: string;
  readOnly?: boolean;
}) {
  const [solventes, setSolventes] = useState<CatalogoDisolvente[]>([]);
  const [rodillos, setRodillos] = useState<CatalogoRodilloFlexografia[]>([]);
  const [disenos, setDisenos] = useState<CatalogoDiseno[]>([]);
  const [pinturas, setPinturas] = useState<CatalogoPintura[]>([]);

  useEffect(() => {
    let active = true;

    Promise.all([
      ordenesTrabajoApi.obtenerDisolventes("solvente"),
      ordenesTrabajoApi.obtenerRodillosFlexografia(),
      ordenesTrabajoApi.obtenerDisenos(),
      ordenesTrabajoApi.obtenerPinturas(),
    ])
      .then(([s, r, d, p]) => {
        if (active) {
          setSolventes(s);
          setRodillos(r);
          setDisenos(d);
          setPinturas(p);
        }
      })
      .catch(() => {});

    return () => {
      active = false;
    };
  }, []);

  const txt = (key: keyof ParametrosFlexografiaOT, v: string) =>
    onChange(key, v);

  const num = (key: keyof ParametrosFlexografiaOT, v: string) =>
    onChange(key, v === "" ? null : Number(v));

  const solventSelect = (
    label: string,
    key: keyof ParametrosFlexografiaOT,
    selectedValue: number | null,
    items: CatalogoDisolvente[]
  ) => (
    <SelectField
      label={label}
      value={selectedValue}
      options={items.map((item) => ({
        value: item.id,
        label: `${item.codigo} · ${item.nombre}`,
      }))}
      onChange={(v) => onChange(key, v ? Number(v) : null)}
    />
  );

  const choiceGroup = (
    label: string,
    key: "tipo_tratado" | "tipo_trabajo" | "modalidad_impresion",
    options: { value: string; label: string }[],
  ) => (
    <fieldset className="min-w-0 space-y-2">
      <legend className="text-sm font-medium">{label}</legend>
      <div className="flex flex-wrap gap-x-4 gap-y-2">
        {options.map((option) => (
          <label key={option.value} className="inline-flex items-center gap-2 text-sm">
            <input
              type="radio"
              name={`flexografia-${key}`}
              value={option.value}
              checked={value[key] === option.value}
              onChange={() => txt(key, option.value)}
              className="h-4 w-4 accent-primary"
            />
            {option.label}
          </label>
        ))}
      </div>
    </fieldset>
  );

  const [caraActiva, setCaraActiva] = useState<"cara_a" | "cara_b">("cara_a");
  const caraTabla = carasImpresion === "dos_caras" ? caraActiva : "cara_a";
  const colorVacio = (numero: number): ColorParametroFlexografiaOT => ({
    cara: caraTabla,
    numero_color: numero,
    color: value.colores_impresion?.[numero - 1] ?? "",
    lpi: null,
    bcm: null,
    peso_inicial: null,
    peso_final: null,
    aplicacion: "",
    viscosidad: null,
  });
  const rowForColor = (numero: number): ColorParametroFlexografiaOT => {
    const stored = value.detalles_color?.find(
      (row) => row.cara === caraTabla && row.numero_color === numero,
    );
    if (stored) return stored;
    const legacy = caraTabla === "cara_a" && !value.detalles_color?.length;
    return legacy
      ? {
          ...colorVacio(numero),
          lpi: value.lpi,
          bcm: value.bcm,
          peso_inicial: value.peso_inicial,
          peso_final: value.peso_final,
          aplicacion: value.aplicacion_placa,
          viscosidad: value.viscosidad,
        }
      : colorVacio(numero);
  };
  const updateColorRow = (
    numero: number,
    field: keyof ColorParametroFlexografiaOT,
    raw: string,
  ) => {
    const current = rowForColor(numero);
    const numericFields = new Set(["lpi", "bcm", "peso_inicial", "peso_final", "viscosidad"]);
    const nextRow = {
      ...current,
      [field]: numericFields.has(field)
        ? raw === "" ? null : raw
        : raw,
    } as ColorParametroFlexografiaOT;
    const allRows = (value.detalles_color ?? []).filter(
      (row) => !(row.cara === caraTabla && row.numero_color === numero),
    );
    const rowsOnActiveFace = (value.detalles_color ?? []).filter((row) => row.cara === caraTabla);
    const seedRows = rowsOnActiveFace.length === 0 && caraTabla === "cara_a"
      ? Array.from({ length: 6 }, (_, index) => rowForColor(index + 1))
      : [];
    const preservedRows = seedRows.length
      ? [...(value.detalles_color ?? []).filter((row) => row.cara !== caraTabla), ...seedRows]
      : allRows;
    onChange("detalles_color", [...preservedRows.filter(
      (row) => !(row.cara === caraTabla && row.numero_color === numero),
    ), nextRow].sort(
      (a, b) => a.cara.localeCompare(b.cara) || a.numero_color - b.numero_color,
    ));
    if (caraTabla === "cara_a" && field === "color") {
      const names = Array.from({ length: 6 }, (_, index) =>
        index + 1 === numero ? raw.trim() : rowForColor(index + 1).color.trim(),
      ).filter(Boolean);
      onChange("colores_impresion", names);
    }
  };

  return (
    <div className="space-y-4">
      <section className="space-y-4 rounded-lg border border-border p-4">
        <div className="grid gap-3 lg:grid-cols-[minmax(0,1.5fr)_minmax(0,1fr)_minmax(0,1fr)]">
          <div className="space-y-3">
            <h4 className="text-sm font-semibold">Diseño y colores de impresión</h4>
            <SelectField
              label="Diseño cara A"
              value={value.arte_a}
              options={disenos.map((diseno) => ({ value: diseno.id, label: `${diseno.nombre} · V${diseno.version}` }))}
              onChange={(v) => onChange("arte_a", v ? Number(v) : null)}
            />
            {carasImpresion === "dos_caras" && (
              <SelectField
                label="Diseño cara B"
                value={value.arte_b}
                options={disenos.map((diseno) => ({ value: diseno.id, label: `${diseno.nombre} · V${diseno.version}` }))}
                onChange={(v) => onChange("arte_b", v ? Number(v) : null)}
              />
            )}
          </div>
          <div className="space-y-3">
            <SelectField
              label="Rodillo cara A"
              value={value.rodillo_cara_a}
              options={rodillos.map((rodillo) => ({ value: rodillo.id, label: `${rodillo.codigo} · ${rodillo.identificacion}` }))}
              onChange={(v) => onChange("rodillo_cara_a", v ? Number(v) : null)}
            />
            {carasImpresion === "dos_caras" && (
              <SelectField
                label="Rodillo cara B"
                value={value.rodillo_cara_b}
                options={rodillos.map((rodillo) => ({ value: rodillo.id, label: `${rodillo.codigo} · ${rodillo.identificacion}` }))}
                onChange={(v) => onChange("rodillo_cara_b", v ? Number(v) : null)}
              />
            )}
            <SelectField
              label="Tipo de tinta"
              value={value.pintura}
              options={pinturas.map((pintura) => ({ value: pintura.id, label: `${pintura.codigo} · ${pintura.nombre}` }))}
              onChange={(v) => onChange("pintura", v ? Number(v) : null)}
            />
          </div>
          <div className="space-y-3">
            <Field label="Metros/min" value={value.metros_min} type="number" min={0} step="any" onChange={(v) => num("metros_min", v)} />
            {solventSelect("Solvente", "solvente", value.solvente, solventes)}
            {tipoImpresionProducto && <p className="text-xs text-muted-foreground">Tipo comercial: {tipoImpresionProducto === "corrida" ? "Corrida" : tipoImpresionProducto === "dimensionada" ? "Dimensionada" : tipoImpresionProducto}</p>}
          </div>
        </div>
        <div className="grid gap-4 border-t border-border pt-4 md:grid-cols-3">
          {choiceGroup("Tratado", "tipo_tratado", [
            { value: "interno", label: "Interno" }, { value: "externo", label: "Externo" }, { value: "ambas", label: "Ambas" },
          ])}
          {choiceGroup("Trabajo", "tipo_trabajo", [
            { value: "nuevo", label: "Nuevo" }, { value: "repeticion", label: "Repetición" }, { value: "con_cambios", label: "Con cambios" },
          ])}
          {choiceGroup("Tipo de impresión", "modalidad_impresion", [
            { value: "superficie", label: "Superficie" }, { value: "laminacion", label: "Laminación" },
          ])}
        </div>
      </section>

      <section className="overflow-x-auto rounded-lg border border-border">
        {carasImpresion === "dos_caras" && (
          <div className="flex gap-2 border-b border-border p-3">
            {(["cara_a", "cara_b"] as const).map((cara) => (
              <button
                key={cara}
                type="button"
                onClick={() => setCaraActiva(cara)}
                className={`rounded-md px-3 py-2 text-sm ${caraActiva === cara ? "bg-primary text-primary-foreground" : "border border-border hover:bg-muted"}`}
                aria-pressed={caraActiva === cara}
              >
                {cara === "cara_a" ? "Cara A" : "Cara B"}
              </button>
            ))}
          </div>
        )}
        <table className="w-full min-w-[900px] border-collapse text-sm">
          <thead className="bg-muted/60 text-left">
            <tr>
              {["COLOR", "ANILOX LINEATURA Y BCM", "PESO INICIAL", "PESO FINAL", "APLICACIÓN", "VISCOSIDAD"].map((heading) => (
                <th key={heading} className="border-b border-border px-3 py-2 font-semibold">{heading}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {Array.from({ length: 6 }, (_, index) => {
              const numero = index + 1;
              const row = rowForColor(numero);
              const inputClass = "h-9 w-full min-w-0 rounded-md border border-border bg-background px-2 read-only:bg-muted/50";
              const numberInput = (field: "lpi" | "bcm" | "peso_inicial" | "peso_final" | "viscosidad", label: string) => (
                <input aria-label={`${label} color ${numero}`} type="number" step="any" min={0} readOnly={readOnly} value={row[field] ?? ""} onChange={(e) => updateColorRow(numero, field, e.target.value)} className={inputClass} />
              );
              return <tr key={numero}>
                <td className="border-b border-r border-border p-2">
                  <div className="flex items-center gap-2"><span className="font-semibold">{numero}</span><input aria-label={`Nombre color ${numero}`} readOnly={readOnly} value={row.color} onChange={(e) => updateColorRow(numero, "color", e.target.value)} className={inputClass} /></div>
                </td>
                <td className="border-b border-r border-border p-2"><div className="grid grid-cols-2 gap-2">{numberInput("lpi", "LPI")}{numberInput("bcm", "BCM")}</div></td>
                <td className="border-b border-r border-border p-2">{numberInput("peso_inicial", "Peso inicial")}</td>
                <td className="border-b border-r border-border p-2">{numberInput("peso_final", "Peso final")}</td>
                <td className="border-b border-r border-border p-2"><input aria-label={`Aplicación color ${numero}`} readOnly={readOnly} value={row.aplicacion} onChange={(e) => updateColorRow(numero, "aplicacion", e.target.value)} className={inputClass} /></td>
                <td className="border-b border-border p-2">{numberInput("viscosidad", "Viscosidad")}</td>
              </tr>;
            })}
          </tbody>
        </table>
      </section>
    </div>
  );
}

export function ConfeccionOTFields({
  value,
  onChange,
}: {
  value: ParametrosConfeccionOT;
  onChange: Change<ParametrosConfeccionOT>;
}) {
  const txt = (key: keyof ParametrosConfeccionOT, v: string) =>
    onChange(key, v);

  const num = (key: keyof ParametrosConfeccionOT, v: string) =>
    onChange(key, v === "" ? null : Number(v));

  return (
    <TwoColumnLayout>
      {/* Columna 1: tipo de confección */}
      <Column>
        <Field
          label="Tipo (troquel)"
          value={value.tipo_troquel}
          onChange={(v) => txt("tipo_troquel", v)}
        />
        <Field
          label="Sello"
          value={value.tipo_sello}
          onChange={(v) => txt("tipo_sello", v)}
        />
      </Column>

      {/* Columna 2: medidas y troquel */}
      <Column>
        <Field
          label="Ancho desdoblado"
          value={value.ancho_confeccion}
          type="number"
          suffix="cm"
          onChange={(v) => num("ancho_confeccion", v)}
        />
        <Field
          label="Largo desdoblado"
          value={value.largo_confeccion}
          type="number"
          suffix="cm"
          onChange={(v) => num("largo_confeccion", v)}
        />
        <Field
          label="Asa (número de troquel)"
          value={value.asa}
          type="number"
          onChange={(v) => num("asa", v)}
        />
        <Field
          label="Nro. troquel"
          value={value.numero_troquel}
          onChange={(v) => txt("numero_troquel", v)}
        />
      </Column>
    </TwoColumnLayout>
  );
}
