/** Azar que se repite: la misma semilla da siempre la misma planta. */
export function seed(value: number) {
  return () => {
    value = (Math.imul(1664525, value) + 1013904223) >>> 0;
    return value / 4294967296;
  };
}
