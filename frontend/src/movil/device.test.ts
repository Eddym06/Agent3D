import { describe, expect, it } from "vitest";
import { deviceOf } from "./device";

const base = { quickLook: false, agent: "", platform: "", touches: 5, coarse: true };
describe("qué aparato abrió la página", () => {
  it.each([
    ["Android normal", { agent: "Mozilla/5.0 (Linux; Android 14; K) Chrome/140 Mobile", platform: "Linux armv81" }, "android"],
    ["Android en modo ordenador", { agent: "Mozilla/5.0 (X11; Linux x86_64) Chrome/140", platform: "Linux armv81" }, "android"],
    ["iPhone con Safari", { quickLook: true, agent: "iPhone", platform: "iPhone" }, "ios"],
    ["iPhone con otro navegador", { agent: "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) CriOS/140", platform: "iPhone" }, "ios"],
    ["iPhone en modo ordenador", { agent: "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)", platform: "MacIntel" }, "ios"],
    ["Mac", { agent: "Macintosh", platform: "MacIntel", touches: 0, coarse: false }, "desk"],
    ["Portátil táctil", { agent: "Windows NT 10.0", platform: "Win32", touches: 10 }, "desk"],
    ["Linux de mesa", { agent: "X11; Linux x86_64", platform: "Linux x86_64", touches: 0, coarse: false }, "desk"],
  ] as const)("%s", (_, given, want) => { expect(deviceOf({ ...base, ...given })).toBe(want); });
});
