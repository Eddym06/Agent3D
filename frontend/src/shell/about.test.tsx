import { act, cleanup, render, screen } from "@testing-library/react";
import { afterEach, beforeAll, expect, it, vi } from "vitest";
vi.mock("../core/api", () => ({ run: vi.fn(), call: vi.fn(), onEvent: vi.fn() }));
import { addMessages } from "../core/i18n";
import { About, openAbout } from "./About";
import { fileMenu } from "./files";
import { en, es } from "./messages";

beforeAll(() => {
  addMessages({ es, en });
  HTMLDialogElement.prototype.showModal = function () { this.open = true; };
});
afterEach(cleanup);

it("se abre desde el menú Archivo", () => {
  expect(fileMenu().at(-1)?.run).toBe(openAbout);
});

it("dice quién es el autor, la licencia y dónde está el código", () => {
  render(<About />);
  act(openAbout);
  expect(screen.getByRole("dialog").textContent).toContain("Agent3D by Eddy Manuel");
  expect(screen.getByRole("dialog").textContent).toMatch(/AGPL-3\.0/);
  const links = screen.getAllByRole("link").map((a) => a.getAttribute("href"));
  expect(links).toContain("https://github.com/Eddym06/Agent3D");
  expect(links).toContain("https://github.com/Eddym06/Agent3D/blob/main/LICENSE");
});
