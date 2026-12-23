import { useState } from "react";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it } from "vitest";

import type { CapacidadRefiladoCreate } from "../../../maquinaria.types";
import CapacidadRefiladoForm from "./CapacidadRefiladoForm";

function Formulario() {
  const [value, setValue] = useState<CapacidadRefiladoCreate | null>(null);
  return <CapacidadRefiladoForm value={value} onChange={setValue} maquinariaId={1} />;
}

it("conserva el foco mientras se escribe un número", async () => {
  const user = userEvent.setup();
  render(<Formulario />);
  await user.click(screen.getByRole("button", { name: "Configurar capacidad" }));
  const campo = screen.getByLabelText("Ancho máximo de entrada");
  await user.clear(campo);
  await user.type(campo, "200");
  expect(campo).toHaveFocus();
  expect(campo).toHaveValue(200);
});
