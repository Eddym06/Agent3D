/** Los plugins que hay en la carpeta. Va en su propio módulo porque Vite sube los `import.meta.glob` por delante de los
 *  demás imports: en main.tsx, las hojas de los plugins se cargaban antes que ui.css y sus ajustes no valían. */
import type { Plugin } from "../core/plugins";

const modules = import.meta.glob<{ default: Plugin }>("../plugins/*/index.{ts,tsx}", { eager: true });
export const found: Plugin[] = Object.values(modules).map((m) => m.default);
