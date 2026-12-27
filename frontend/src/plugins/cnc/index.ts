/** La fresadora y el láser de Producir: siguen el archivo final antes de llevarlo a la máquina de verdad. */
import { t } from "../../core/i18n";
import { run } from "../../core/api";
import { definePlugin } from "../../core/plugins";
import { useStore } from "../../core/store";
import { messages } from "./messages";
import { CutBar, MachinePanel, ProgramPanel, ResultPanel, ToolsPanel } from "./panels";
import { Marks } from "./Marks";
import { Stage } from "./Stage";
import { choose, isMill, load, onCncEvent, setSetup, useCnc } from "./state";

const modes = ["produce"], tools = () => done() && useCnc.getState().report?.kind !== "laser", done = () => isMill() && useCnc.getState().cut !== null;
const bench = async () => { useStore.getState().patchSession({ mode: "produce" }); await run("view.set", { mode: "produce" }); if (!isMill()) choose("mill"); };

export default definePlugin({
  id: "cnc",
  messages,
  onEvent: onCncEvent,
  files: () => [{
    extensions: [".nc", ".cnc", ".ngc", ".tap"],
    open: async ([file]) => { await load(file!); await bench(); },
    openPath: async (path) => { setSetup({ file: path, fileName: path.split(/[\\/]/).at(-1)!, diameters: {} }); await bench(); },
  }],
  panels: () => [
    { id: "cnc.machine", slot: "right", title: t("cnc.machine"), order: 0, component: MachinePanel, modes },
    { id: "cnc.marks", slot: "overlay", title: t("cnc.marks"), order: 9, component: Marks },
    { id: "cnc.stage", slot: "overlay", title: t("cnc.mill"), order: 10, component: Stage, modes, when: isMill },
    { id: "cnc.program", slot: "right", title: t("cnc.program"), order: 1, component: ProgramPanel, modes, when: isMill },
    { id: "cnc.result", slot: "right", title: t("cnc.result"), order: 2, component: ResultPanel, modes, when: done },
    { id: "cnc.tools", slot: "right", simple: "fold", title: t("cnc.tools"), order: 3, component: ToolsPanel, modes, when: tools },
    { id: "cnc.track", slot: "bottom", title: t("cnc.track"), order: 10, component: CutBar, modes, when: done },
  ],
});
