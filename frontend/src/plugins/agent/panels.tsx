import { run } from "../../core/api";
import { t } from "../../core/i18n";
import { getScene } from "../../core/scene";
import { useStore } from "../../core/store";
import { tint } from "../team/state";
import { useAgent } from "./state";

const focusPart = (id: string) => { void run("view.select", { parts: [id] }); void getScene()?.fit([id]); };

export function Activity() {
  const log = useAgent((s) => s.log);
  const parts = useStore((s) => s.document?.parts);
  return (
    <ol className="agent-log">
      {log.slice(0, 12).map((x) => {
        const first = x.targets[0];
        const name = first && parts?.[first]?.name;
        return (
          <li key={x.id}>
            <span>{x.by && <b style={tint(x.by)} className="ai-name">{x.by}</b>} {x.title}</span>
            {name && <button type="button" onClick={() => focusPart(first)}>{name}{x.targets.length > 1 && ` +${x.targets.length - 1}`}</button>}
            {x.error && <span className="agent-error">{t("agent.failed")}: {x.error}</span>}
            <time dateTime={new Date(x.at).toISOString()}>{new Date(x.at).toLocaleTimeString("es", { hour: "2-digit", minute: "2-digit" })}</time>
          </li>
        );
      })}
    </ol>
  );
}
