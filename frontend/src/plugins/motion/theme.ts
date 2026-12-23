import { useEffect, useState } from "react";
import { useStore } from "../../core/store";

/** Cambia cuando los colores del tema ya están aplicados: hasta el siguiente fotograma se leerían los anteriores. */
export function useSettledTheme(): number {
  const theme = useStore((s) => s.ui.theme);
  const [n, setN] = useState(0);
  useEffect(() => {
    const bump = () => { requestAnimationFrame(() => setN((x) => x + 1)); };
    bump();
    const scheme = matchMedia("(prefers-color-scheme: dark)");
    scheme.addEventListener("change", bump);
    return () => scheme.removeEventListener("change", bump);
  }, [theme]);
  return n;
}

/** Color de un token tal como se ve, en rgb. */
export function themed(name: string): [number, number, number] {
  const probe = document.createElement("i");
  probe.style.color = `var(${name})`;
  document.body.append(probe);
  const c = document.createElement("canvas").getContext("2d")!;
  c.fillStyle = getComputedStyle(probe).color;
  probe.remove();
  c.fillRect(0, 0, 1, 1);
  const [r, g, b] = c.getImageData(0, 0, 1, 1).data;
  return [r!, g!, b!];
}
export const themedHex = (name: string) => { const [r, g, b] = themed(name); return (r << 16) | (g << 8) | b; };
