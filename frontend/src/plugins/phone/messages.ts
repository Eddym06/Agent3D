import type { Locale, Messages } from "../../core/i18n";

export const messages: Record<Locale, Messages> = {
  es: {
    "phone.open": "Ver en mi mesa con el móvil",
    "phone.title": "Ver en tu mesa",
    "phone.how": "Lee este código con la cámara del móvil, conectado a la misma Wi-Fi que este equipo.",
    "phone.firewall": "Si Windows pregunta, permite el tipo de red de tu Wi-Fi. Si no conecta, mira en Configuración que tu Wi-Fi de casa esté como privada.",
    "phone.waiting": "Esperando al móvil",
    "phone.on": "{n} móviles conectados", "phone.on.one": "Móvil conectado",
    "phone.only": "El móvil solo mira. El enlace se cierra a la media hora sin usarlo.",
    "phone.stop": "Cerrar el enlace", "phone.hide": "Seguir trabajando",
    "phone.code": "Código QR del enlace para el móvil",
  },
  en: {
    "phone.open": "View on my table with my phone",
    "phone.title": "View on your table",
    "phone.how": "Scan this code with your phone's camera, on the same Wi-Fi as this computer.",
    "phone.firewall": "If Windows asks, allow your Wi-Fi's network type. If it does not connect, check in Settings that your home Wi-Fi is set to private.",
    "phone.waiting": "Waiting for the phone",
    "phone.on": "{n} phones connected", "phone.on.one": "Phone connected",
    "phone.only": "The phone can only look. The link closes after half an hour without use.",
    "phone.stop": "Close the link", "phone.hide": "Keep working",
    "phone.code": "QR code of the link for the phone",
  },
};
