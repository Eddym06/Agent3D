/** Autoría, licencia y código: un botón pequeño en la esquina y una tarjeta que solo sale al pulsarlo. Son los avisos legales de la AGPL; NOTICE.md explica qué debe conservar una versión modificada. */
import { Info } from "@phosphor-icons/react";
import { version } from "../../package.json";
import { t } from "../core/i18n";
import { Mark } from "../ui/brand";

const ID = "about";
export const openAbout = () => document.getElementById(ID)?.showPopover();

/** Quien reparta una versión modificada pone aquí la dirección de su propio código, y conserva la atribución al original. */
const SOURCE = "https://github.com/Eddym06/Agent3D";
const AUTHOR_EMAIL = "eddym062806@gmail.com";
const LINKS = [["about.code", ""], ["about.licence", "/blob/main/LICENSE"], ["about.notice", "/blob/main/NOTICE.md"], ["about.third", "/blob/main/docs/LICENSES.md"]] as const;

export const AboutButton = () => <button type="button" className="about-button" popoverTarget={ID} aria-label={t("about.title")} data-tip={t("about.title")}><Info size={14} aria-hidden /></button>;

export function About() {
  return (
    <div id={ID} className="ui-menu about" role="dialog" aria-label={t("about.title")} popover="auto">
      <header><Mark size={32} /><p><strong>Agent3D by Eddy Manuel</strong><small>{t("about.version", { v: version })} · © 2026 Eddy Manuel</small><small>{t("about.with", { who: "Niko-Vanetti" })}</small></p></header>
      <ul>{LINKS.map(([key, path]) => <li key={key}><a href={SOURCE + path} target="_blank" rel="noreferrer">{t(key)}</a></li>)}<li><a href={`mailto:${AUTHOR_EMAIL}`}>{t("about.commercial")}</a></li></ul>
      <small>{t("about.free")}</small>
    </div>
  );
}
