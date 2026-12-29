// Primero la base: las hojas de los plugins y del marco se cargan después y mandan.
import "./ui/tokens.css";
import "./ui/ui.css";
import { ArrowClockwise, ArrowCounterClockwise, Command, FilePlus, FloppyDisk, FolderOpen, Info, Moon, SlidersHorizontal, Translate } from "@phosphor-icons/react";
import { createRoot } from "react-dom/client";
import { connect, run } from "./core/api";
import { offerBasics } from "./core/downloads";
import { addMessages, setLocale, t } from "./core/i18n";
import { definePlugin, loadPlugins } from "./core/plugins";
import { useStore } from "./core/store";
import { openAbout } from "./shell/About";
import { App } from "./shell/App";
import { newProject, pickFiles, save } from "./shell/files";
import { found } from "./shell/found";
import { en, es } from "./shell/messages";
import { togglePalette } from "./shell/Palette";

addMessages({ es, en });
// Antes de cargar los plugins: sus títulos se leen una sola vez.
setLocale(useStore.getState().ui.locale);
if (useStore.getState().ui.locale === "en") void import("./core/avisos").then((m) => m.speakEnglish());

const isDark = () => {
  const theme = useStore.getState().ui.theme;
  return theme === "dark" || (theme === "system" && matchMedia("(prefers-color-scheme: dark)").matches);
};

const shell = definePlugin({
  id: "shell",
  actions: () => [
    { id: "shell.palette", label: t("shell.palette"), icon: Command, keys: "mod+k", run: togglePalette },
    { id: "files.open", label: t("files.open"), icon: FolderOpen, keys: "mod+o", keywords: "step a3d importar", run: pickFiles },
    { id: "files.save", label: t("files.save"), icon: FloppyDisk, keys: "mod+s", run: () => void save() },
    { id: "files.new", label: t("files.new"), icon: FilePlus, run: () => void newProject() },
    { id: "shell.undo", label: t("shell.undo"), icon: ArrowCounterClockwise, keys: "mod+z", when: (s) => s.history.can_undo ?? false, run: () => void run("project.undo") },
    { id: "shell.redo", label: t("shell.redo"), icon: ArrowClockwise, keys: "mod+shift+z", when: (s) => s.history.can_redo ?? false, run: () => void run("project.redo") },
    { id: "shell.theme", label: t("shell.theme"), icon: Moon, keywords: "tema noche dia", run: () => useStore.getState().setUi({ theme: isDark() ? "light" : "dark" }) },
    { id: "shell.themeSystem", label: t("shell.themeSystem"), icon: Moon, keywords: "tema automatico", run: () => useStore.getState().setUi({ theme: "system" }) },
    { id: "shell.advanced", label: t(useStore.getState().ui.advanced ? "shell.simple" : "shell.advanced"), icon: SlidersHorizontal, keywords: "avanzada sencilla paneles bancos advanced simple",
      run: () => { const ui = useStore.getState(); ui.setUi({ advanced: !ui.ui.advanced }); location.reload(); } },
    { id: "shell.language", label: t("shell.language"), icon: Translate, keywords: "idioma language english español",
      run: () => { const ui = useStore.getState(); ui.setUi({ locale: ui.ui.locale === "es" ? "en" : "es" }); location.reload(); } },
    { id: "shell.about", label: t("about.title"), icon: Info, keywords: "licencia autor creditos version codigo license credits", run: openAbout },
  ],
});

loadPlugins([shell, ...found]);
connect();
void offerBasics();
createRoot(document.getElementById("root")!).render(<App />);
