/** El código QR. Se abre igual si lo pide la persona o la IA. */
import { create } from "zustand";
import { run } from "../../core/api";
import { t } from "../../core/i18n";
import { Button, Dialog } from "../../ui";
import "./phone.css";
import { qr } from "./qr";

export const usePhone = create<{ url: string; shown: boolean; phones: number }>(() => ({ url: "", shown: false, phones: 0 }));

export async function openLink() {
  if (usePhone.getState().url) usePhone.setState({ shown: true });
  else await run("phone.open", {});
}

function Code({ url }: { url: string }) {
  const cells = qr(url), n = cells.length + 8;
  return (
    <svg className="phone-code" viewBox={`0 0 ${n} ${n}`} role="img" aria-label={t("phone.code")} shapeRendering="crispEdges">
      <rect width={n} height={n} fill="#fff" />
      <path fill="#000" d={cells.flatMap((row, r) => row.map((on, c) => (on ? `M${c + 4} ${r + 4}h1v1h-1z` : ""))).join("")} />
    </svg>
  );
}

export function Link() {
  const { url, shown, phones } = usePhone(), hide = () => usePhone.setState({ shown: false });
  return (
    <Dialog open={shown && !!url} onClose={hide} title={t("phone.title")} actions={<><Button onClick={() => void run("phone.close", {})}>{t("phone.stop")}</Button><span style={{ flex: 1 }} /><Button variant="primary" autoFocus onClick={hide}>{t("phone.hide")}</Button></>}>
      <p>{t("phone.how")}</p>
      {url && <Code url={url} />}
      <p className="phone-link">{url}</p>
      <p role="status">{phones ? t("phone.on", { n: phones }) : t("phone.waiting")}</p>
      <p className="muted">{t("phone.firewall")} {t("phone.only")}</p>
    </Dialog>
  );
}
