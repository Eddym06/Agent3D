/** Los diseños de ForgeDown que lleva el documento. El texto de un conjunto se guarda una sola vez, en `sets`, y lo comparten sus piezas. */
export interface Design { source?: string; geometry?: string; set?: string; piece?: string }

type Forge = { parts?: Record<string, Design>; sets?: Record<string, { source?: string }> } | undefined;
const forge = (ext: Record<string, unknown> | undefined) => ext?.forge as Forge;

export const designsOf = (ext: Record<string, unknown> | undefined): Record<string, Design> => forge(ext)?.parts ?? {};
export const designText = (ext: Record<string, unknown> | undefined, part: string): string | undefined => {
  const kept = forge(ext), mine = kept?.parts?.[part];
  return mine?.source ?? kept?.sets?.[mine?.set ?? ""]?.source;
};
