/** Ver el montaje sobre la mesa con la cámara del móvil: aquí se enseña el código; la página del móvil está en src/movil. */
import { DeviceMobileCamera } from "@phosphor-icons/react";
import { t } from "../../core/i18n";
import { definePlugin } from "../../core/plugins";
import { Link, openLink, usePhone } from "./Link";
import { messages } from "./messages";

export default definePlugin({
  id: "phone",
  messages,
  over: Link,
  actions: () => [{ id: "phone.open", label: t("phone.connect"), icon: DeviceMobileCamera, keywords: "movil telefono celular realidad aumentada ar camara mesa qr", when: (s) => Object.keys(s.document?.parts ?? {}).length > 0, run: () => void openLink() }],
  onEvent: (e) => {
    if (e.type === "phone.opened") usePhone.setState({ url: String(e.data.url), shown: true, phones: Number(e.data.phones ?? 0) });
    else if (e.type === "phone.seen") usePhone.setState({ phones: Number(e.data.phones) });
    else if (e.type === "phone.closed") usePhone.setState({ url: "", shown: false, phones: 0 });
  },
});
