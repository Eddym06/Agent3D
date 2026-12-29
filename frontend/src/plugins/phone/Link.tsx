/** Isla de arriba para llevar el diseño al celular: un botón que se pliega solo y, al abrirlo, el código QR con la conexión dibujada. */
import { DeviceMobileCamera, QrCode } from "@phosphor-icons/react";
import { useEffect, useId, useMemo, useRef, useState } from "react";
import { create } from "zustand";
import { run } from "../../core/api";
import { t } from "../../core/i18n";
import { useStore } from "../../core/store";
import { Button } from "../../ui";
import { Mark } from "../../ui/brand";
import "./phone.css";
import { qr } from "./qr";

export const usePhone = create<{ url: string; shown: boolean; phones: number }>(() => ({ url: "", shown: false, phones: 0 }));

/** Lo que se lee el mensaje antes de quedarse en el icono. ms */
const HINT = 7000;
/** Con el celular ya conectado, lo que tarda en plegarse: la línea verde llega y se ve un momento. ms */
const ARRIVED = 2600;

export async function openLink() {
  if (usePhone.getState().url) usePhone.setState({ shown: true });
  else await run("phone.open", {});
}
const hide = () => usePhone.setState({ shown: false });

function Code({ url }: { url: string }) {
  const { n, d } = useMemo(() => { const cells = qr(url); return { n: cells.length + 8, d: cells.flatMap((row, r) => row.map((on, c) => (on ? `M${c + 4} ${r + 4}h1v1h-1z` : ""))).join("") }; }, [url]);
  return (
    <svg className="phone-code" viewBox={`0 0 ${n} ${n}`} role="img" aria-label={t("phone.code")} shapeRendering="crispEdges">
      <rect width={n} height={n} fill="#fff" />
      <path fill="#000" d={d} />
    </svg>
  );
}

/** Agent3D, la línea y el celular. Gris mientras espera; al conectarse, el verde corre hasta el celular. */
function Flow({ on }: { on: boolean }) {
  return (
    <div className="phone-flow" data-on={on || undefined} aria-hidden>
      <span className="phone-end"><Mark size={42} /></span>
      <span className="phone-line"><i /></span>
      <span className="phone-end"><DeviceMobileCamera size={30} /></span>
    </div>
  );
}

export function Link() {
  const { url, shown, phones } = usePhone(), ref = useRef<HTMLElement>(null), id = useId(), [hint, setHint] = useState(true);
  const any = useStore((s) => s.status === "online" && Object.keys(s.document?.parts ?? {}).length > 0), advanced = useStore((s) => s.ui.advanced), project = useStore((s) => s.document?.id);
  const open = shown && !!url, on = phones > 0;
  useEffect(() => {
    if (!any) return;
    setHint(true);
    const timer = window.setTimeout(() => setHint(false), HINT);
    return () => clearTimeout(timer);
  }, [any, project]);
  // Conectado: deja ver cómo llega y se aparta sola.
  useEffect(() => {
    if (!open || !on) return;
    const timer = window.setTimeout(hide, ARRIVED);
    return () => clearTimeout(timer);
  }, [open, on]);
  useEffect(() => {
    if (!open) return;
    const away = (e: PointerEvent) => { if (!ref.current?.contains(e.target as Node)) hide(); };
    const key = (e: KeyboardEvent) => { if (e.key === "Escape") { e.stopPropagation(); hide(); } };
    window.addEventListener("pointerdown", away);
    window.addEventListener("keydown", key, true);
    return () => { window.removeEventListener("pointerdown", away); window.removeEventListener("keydown", key, true); };
  }, [open]);
  if (!any) return null;
  const text = on ? t("phone.on", { n: phones }) : t("phone.connect"), Icon = on ? DeviceMobileCamera : QrCode;
  return (
    <section ref={ref} className="phone-island" data-open={open || undefined} data-on={on || undefined} data-advanced={advanced || undefined} aria-label={t("phone.title")}>
      <button type="button" className="phone-pill" data-hint={hint || open || undefined} aria-label={text} aria-expanded={open} aria-controls={open ? id : undefined} onClick={() => (open ? hide() : void openLink())}>
        <Icon size={18} aria-hidden /><span>{text}</span>
      </button>
      {open && (
        <div id={id} className="phone-body">
          <div className="phone-left">
            <Flow on={on} />
            <p role="status">{on ? t("phone.on", { n: phones }) : t("phone.how")}</p>
            {!on && <p className="muted">{t("phone.firewall")}</p>}
          </div>
          <div className="phone-right">
            <Code url={url} />
            <p className="phone-link">{url}</p>
          </div>
          <footer><span className="muted">{t("phone.only")}</span><Button variant="ghost" onClick={() => void run("phone.close", {})}>{t("phone.stop")}</Button></footer>
        </div>
      )}
    </section>
  );
}
