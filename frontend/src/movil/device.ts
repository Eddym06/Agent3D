/** Qué aparato abrió la página. Con «ver como ordenador», un celular se presenta como uno de mesa: lo delatan los dedos. */
export interface Device { quickLook: boolean; agent: string; platform: string; touches: number; coarse: boolean }

export function deviceOf({ quickLook, agent, platform, touches, coarse }: Device): "ios" | "android" | "desk" {
  if (quickLook || /iPhone|iPad|iPod/.test(agent) || (/^Mac/.test(platform) && touches > 1)) return "ios";
  if (/Android/i.test(agent)) return "android";
  // Un portátil táctil es Windows o Chrome OS; un celular disfrazado dice Linux
  return touches > 0 && coarse && /Linux|arm|aarch/i.test(platform) && !/CrOS/.test(agent) ? "android" : "desk";
}
