import type { Locale, Messages } from "../../core/i18n";

export const messages: Record<Locale, Messages> = {
  es: {
    "phone.connect": "Conectar al celular",
    "phone.title": "Celular",
    "phone.how": "Lee el código con la cámara del celular, en la misma Wi-Fi que este equipo.",
    "phone.firewall": "Si Windows pregunta, permite tu tipo de red. Si no conecta, pon tu Wi-Fi de casa como privada.",
    "phone.on": "{n} celulares conectados", "phone.on.one": "Celular conectado",
    "phone.only": "El celular solo mira. Se cierra a la media hora sin usarlo.",
    "phone.stop": "Cerrar el enlace",
    "phone.code": "Código QR del enlace para el celular",
  },
  en: {
    "phone.connect": "Connect your phone",
    "phone.title": "Phone",
    "phone.how": "Scan the code with your phone's camera, on the same Wi-Fi as this computer.",
    "phone.firewall": "If Windows asks, allow your network type. If it does not connect, set your home Wi-Fi to private.",
    "phone.on": "{n} phones connected", "phone.on.one": "Phone connected",
    "phone.only": "The phone can only look. It closes after half an hour without use.",
    "phone.stop": "Close the link",
    "phone.code": "QR code of the link for the phone",
  },
};
