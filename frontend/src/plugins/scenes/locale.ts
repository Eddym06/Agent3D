import { useStore } from "../../core/store";
import type { Locale } from "../../core/i18n";

/** Idioma de la interfaz, para que los rótulos de un ejemplo salgan en el mismo. */
export const getLocale = (): Locale => useStore.getState().ui.locale;
