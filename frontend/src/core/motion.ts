/** Tiempos de la escena, iguales a docs/design.md. */
export const DUR = { camera: 650, explode: 900, reveal: 700 } as const;

const query = typeof matchMedia === "undefined" ? null : matchMedia("(prefers-reduced-motion: reduce)");
export const reducedMotion = () => query?.matches ?? false;
/** Multiplica las duraciones decorativas de la escena por esto. */
export const motionScale = () => (reducedMotion() ? 0 : 1);

export const easeInOutCubic = (x: number) => (x < 0.5 ? 4 * x ** 3 : 1 - (-2 * x + 2) ** 3 / 2);
export const easeOutExpo = (x: number) => (x >= 1 ? 1 : 1 - 2 ** (-10 * x));
