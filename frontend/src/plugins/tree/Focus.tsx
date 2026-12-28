import { X } from "@phosphor-icons/react";
import { t } from "../../core/i18n";
import { useStore } from "../../core/store";
import { clearSelection, focused, useViewer } from "../viewer/state";

/** Sobre la escena: qué pieza se mira a solas y cómo volver a verlas todas. */
export function Focus() {
  const v = useViewer(), key = useStore((s) => focused(s, v)?.join("|") ?? "");
  const parts = useStore((s) => s.document?.parts);
  if (!key || !parts) return null;
  const ids = key.split("|");
  return (
    <div className="tree-focus">
      <span>{ids.length === 1 ? parts[ids[0]!]?.name : t("tree.selected", { n: ids.length })}</span>
      <button type="button" data-tip-keys="Esc" onClick={clearSelection}><X size={14} aria-hidden />{t("tree.seeAll")}</button>
    </div>
  );
}
