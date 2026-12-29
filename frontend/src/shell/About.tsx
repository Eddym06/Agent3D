/** «Acerca de»: autoría, licencia y código. Son los avisos legales de la AGPL; NOTICE.md explica qué debe conservar una versión modificada. */
import { ArrowSquareOut } from "@phosphor-icons/react";
import { create } from "zustand";
import { version } from "../../package.json";
import { t } from "../core/i18n";
import { Button, Dialog } from "../ui";
import { Mark } from "../ui/brand";

const useAbout = create<{ open: boolean }>(() => ({ open: false }));
export const openAbout = () => useAbout.setState({ open: true });
const close = () => useAbout.setState({ open: false });

/** Quien reparta una versión modificada pone aquí la dirección de su propio código, y conserva la atribución al original. */
const SOURCE = "https://github.com/Eddym06/Agent3D";
const AUTHOR_EMAIL = "eddym062806@gmail.com";
const LINKS = [["about.code", ""], ["about.licence", "/blob/main/LICENSE"], ["about.notice", "/blob/main/NOTICE.md"], ["about.third", "/blob/main/docs/LICENSES.md"]] as const;

export function About() {
  const open = useAbout((s) => s.open);
  return (
    <Dialog open={open} onClose={close} title={t("about.title")} actions={<Button onClick={close}>{t("ui.close")}</Button>}>
      <div className="about">
        <Mark size={56} />
        <p><strong>Agent3D by Eddy Manuel</strong><small>{t("about.version", { v: version })} · Copyright © 2026 Eddy Manuel</small><small>{t("about.with", { who: "Niko-Vanetti" })}</small></p>
        <p>{t("about.free")}</p>
        <p>{t("about.yours")}</p>
        <p>{t("about.commercial")} <a href={`mailto:${AUTHOR_EMAIL}`}>{AUTHOR_EMAIL}</a></p>
        <ul>{LINKS.map(([key, path]) => <li key={key}><a href={SOURCE + path} target="_blank" rel="noreferrer">{t(key)}<ArrowSquareOut size={12} aria-hidden /></a></li>)}</ul>
      </div>
    </Dialog>
  );
}
