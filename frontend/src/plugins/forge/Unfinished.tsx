/** Sobre la escena, en todos los bancos: a este conjunto le falta algo. Así se sabe antes de exportar, imprimir o simular. */
import { CaretDown, Warning } from "@phosphor-icons/react";
import { useMemo, useState } from "react";
import { t } from "../../core/i18n";
import { useStore } from "../../core/store";
import { select } from "../viewer/state";
import { unfinished } from "./pending";

export function UnfinishedNotice() {
  const doc = useStore((s) => s.document), all = useMemo(() => unfinished(doc), [doc]), [open, setOpen] = useState(false);
  if (!all.length) return null;
  const failed = all.reduce((n, x) => n + x.failed.length, 0), crossed = all.reduce((n, x) => n + x.overlaps.length, 0);
  return (
    <section className="forge-unfinished" aria-label={t("forge.unfinished")} data-open={open || undefined}>
      <button type="button" className="forge-unfinished-head" aria-expanded={open} onClick={() => setOpen(!open)}>
        <Warning size={16} weight="fill" aria-hidden /><b>{t("forge.unfinished")}</b>
        <span>{[failed && t("forge.failed", { n: failed }), crossed && t("forge.crossed", { n: crossed })].filter(Boolean).join(" · ")}</span>
        <CaretDown size={14} aria-hidden />
      </button>
      {open && <div className="forge-unfinished-body">
        <p className="muted">{t("forge.unfinishedHint")}</p>
        {all.map((x) => <div key={x.id}>
          {all.length > 1 && <h4>{x.name}</h4>}
          <ul>
            {x.failed.map((f) => <li key={`${f.line}${f.error}`}><b>{f.what}</b><span>{f.error}</span>{f.hint && <small>{f.hint}</small>}</li>)}
            {x.overlaps.map((o) => <li key={o.pieces.join()}><button type="button" onClick={() => select(o.parts)}><b>{t("forge.cross", { a: doc!.parts[o.parts[0]!]!.name, b: doc!.parts[o.parts[1]!]!.name })}</b></button><small>{o.hint}</small></li>)}
            {x.waiting.map((w) => <li key={w.id}><button type="button" onClick={() => select([w.id])}><b>{w.name}</b></button><small>{t("forge.waiting")}</small></li>)}
          </ul>
          {!!x.omitted.length && <><h4>{t("forge.omitted")}</h4><ul>{x.omitted.map((o) => <li key={o.what}><span>{o.what}</span><small>{t("forge.because", { what: o.because })}</small></li>)}</ul></>}
        </div>)}
      </div>}
    </section>
  );
}
