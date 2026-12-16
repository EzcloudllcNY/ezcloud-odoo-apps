import { reactive } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";

const MODEL = "ezc.recent.tab";

export const recentTabsService = {
    dependencies: ["orm", "action", "menu", "notification"],

    start(env, { orm, action, menu, notification }) {
        const state = reactive({ tabs: [], current: null });
        let lastTracked = null;

        const call = async (method, args = []) => {
            try {
                state.tabs = await orm.silent.call(MODEL, method, args);
            } catch {
                // The tab bar is a convenience: never break the page because of it.
            }
        };
        call("get_tabs");

        const keyOf = (resModel, resId) => `${resModel},${resId}`;

        return {
            state,

            /** Called by every form view that shows a saved record. */
            trackRecord({ resModel, resId, name }) {
                state.current = keyOf(resModel, resId);
                const signature = `${state.current}|${name}`;
                if (signature === lastTracked) {
                    return;
                }
                lastTracked = signature;
                const app = menu.getCurrentApp();
                return call("open_record", [resModel, resId, name || false, app ? app.id : false]);
            },

            setCurrent(resModel, resId) {
                state.current = resModel && resId ? keyOf(resModel, resId) : null;
                if (!state.current) {
                    lastTracked = null;
                }
            },

            isCurrent(tab) {
                return state.current === keyOf(tab.res_model, tab.res_id);
            },

            appIcon(tab) {
                const app = tab.menu_id && menu.getMenu(tab.menu_id);
                return (app && app.webIconData) || false;
            },

            async openTab(tab) {
                const stillThere = await orm.silent.call(MODEL, "check_tab", [tab.id]);
                if (!stillThere) {
                    notification.add(_t("This record no longer exists or you can no longer access it."), {
                        type: "warning",
                    });
                    return call("get_tabs");
                }
                await action.doAction(
                    {
                        type: "ir.actions.act_window",
                        res_model: tab.res_model,
                        res_id: tab.res_id,
                        views: [[false, "form"]],
                        target: "current",
                    },
                    {
                        clearBreadcrumbs: true,
                        onActionReady: () => {
                            if (tab.menu_id && menu.getMenu(tab.menu_id)) {
                                menu.setCurrentMenu(tab.menu_id);
                            }
                        },
                    }
                );
            },

            closeTab(tab) {
                if (this.isCurrent(tab)) {
                    lastTracked = null;
                }
                state.tabs = state.tabs.filter((t) => t.id !== tab.id);
                return call("close_tab", [tab.id]);
            },

            closeUnpinned() {
                lastTracked = null;
                state.tabs = state.tabs.filter((t) => t.pinned);
                return call("close_unpinned");
            },

            togglePin(tab) {
                return call("toggle_pin", [tab.id]);
            },
        };
    },
};

registry.category("services").add("recent_tabs", recentTabsService);
