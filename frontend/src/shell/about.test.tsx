import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, beforeAll, expect, it, vi } from "vitest";
vi.mock("../core/api", () => ({ run: vi.fn(), call: vi.fn(), onEvent: vi.fn() }));
import { addMessages } from "../core/i18n";
import { About, AboutButton } from "./About";
import { fileMenu } from "./files";
import { en, es } from "./messages";

beforeAll(() => addMessages({ es, en }));
afterEach(cleanup);

it("espera cerrada detrás de un botón pequeño, y no ocupa el menú Archivo", () => {
  render(<><AboutButton /><About /></>);
  const button = screen.getByRole("button", { name: "Acerca de Agent3D" }), card = document.getElementById("about")!;
  expect(button.getAttribute("popovertarget")).toBe(card.id);
  expect(card.getAttribute("popover")).toBe("auto");
  expect(fileMenu().some((x) => x?.label === "Acerca de Agent3D")).toBe(false);
});

it("dice quién es el autor, la licencia y dónde está el código", () => {
  render(<About />);
  const card = document.getElementById("about")!, links = [...card.querySelectorAll("a")].map((a) => a.getAttribute("href"));
  expect(card.textContent).toContain("Agent3D by Eddy Manuel");
  expect(card.textContent).toMatch(/AGPL-3\.0.*Sin ninguna garantía/);
  expect(links).toContain("https://github.com/Eddym06/Agent3D");
  expect(links).toContain("https://github.com/Eddym06/Agent3D/blob/main/LICENSE");
});
