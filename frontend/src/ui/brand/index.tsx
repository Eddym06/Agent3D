/** El logo quieto y el glifo de carga. */
import { type ReactNode, useEffect, useRef } from "react";
import { mark, swap } from "./mark";
import "./brand.css";

const STILL = mark(), CYCLE = 2800;
export const calm = () => matchMedia("(prefers-reduced-motion: reduce)").matches;

/** El logo, sin marco: se lee igual sobre claro y sobre oscuro. Junto al nombre no hace falta anunciarlo. */
export const Mark = ({ size = 22 }: { size?: number }) => <svg className="mark" viewBox="-2.05 -2.05 4.1 4.1" width={size} height={size} aria-hidden dangerouslySetInnerHTML={{ __html: STILL }} />;

/** Una espera de verdad, con su texto. No sale si dura menos de tres décimas, y por debajo de 24 px no se entiende. */
export function Loading({ children, size = 56 }: { children: ReactNode; size?: number }) {
  const art = useRef<SVGSVGElement>(null);
  useEffect(() => {
    if (calm()) return;
    const start = performance.now();
    let id = 0;
    const draw = (now: number) => {
      // Tapado (otra pestaña, una portada que ya se fue) no se dibuja.
      if (art.current?.checkVisibility?.({ visibilityProperty: true }) ?? true) art.current!.innerHTML = mark(swap(((now - start) % CYCLE) / CYCLE));
      id = requestAnimationFrame(draw);
    };
    id = requestAnimationFrame(draw);
    return () => cancelAnimationFrame(id);
  }, []);
  return <div className="loading"><svg ref={art} viewBox="-2.2 -3.4 4.4 5.5" height={size * 1.25} width={size} aria-hidden dangerouslySetInnerHTML={{ __html: STILL }} /><p>{children}</p></div>;
}
