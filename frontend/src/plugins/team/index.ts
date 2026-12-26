/** Varias IA a la vez: la isla que las enseña, su color y el destello de lo que cambia cada una. */
import { UsersThree } from "@phosphor-icons/react";
import { t } from "../../core/i18n";
import { definePlugin } from "../../core/plugins";
import { Island } from "./Island";
import { messages } from "./messages";
import { onTeamEvent, useTeam } from "./state";

export default definePlugin({
  id: "team",
  messages,
  over: Island,
  actions: () => [{ id: "team.toggle", label: t("team.title"), icon: UsersThree, keywords: "ia equipo parar pausar varias team stop", when: () => useTeam.getState().team.active, run: () => useTeam.setState((s) => ({ open: !s.open })) }],
  onEvent: onTeamEvent,
});
