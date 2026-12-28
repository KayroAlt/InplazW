import "@testing-library/jest-dom/vitest";

import { afterEach } from "vitest";
import { cleanup } from "@testing-library/react";

// jsdom no desplaza la página y avisa por consola cada vez que se le pide.
window.scrollTo = () => {};

afterEach(() => {
  cleanup();
});
