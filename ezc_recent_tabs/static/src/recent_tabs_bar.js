import { Component, useEffect, useRef, useState } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";

export class RecentTabsBar extends Component {
    static template = "ezc_recent_tabs.RecentTabsBar";
    static props = {};

    setup() {
        this.recentTabs = useService("recent_tabs");
        this.ui = useService("ui");
        this.state = useState(this.recentTabs.state);
        this.listRef = useRef("list");
        // Keep the active tab visible when the bar overflows.
        useEffect(
            () => {
                const active = this.listRef.el?.querySelector(".o_ezc_recent_tab.active");
                active?.scrollIntoView({ block: "nearest", inline: "nearest" });
            },
            () => [this.state.current, this.state.tabs.length]
        );
    }

    get visible() {
        return !this.ui.isSmall && this.state.tabs.length > 0;
    }

    get hasUnpinned() {
        return this.state.tabs.some((tab) => !tab.pinned);
    }

    pinLabel(tab) {
        return tab.pinned ? _t("Unpin") : _t("Pin");
    }

    url(tab) {
        return `/odoo/${tab.res_model}/${tab.res_id}`;
    }

    onTabClick(ev, tab) {
        // Ctrl/Cmd/Shift + click keeps the browser behaviour: open in a new browser tab.
        if (ev.ctrlKey || ev.metaKey || ev.shiftKey) {
            return;
        }
        ev.preventDefault();
        this.recentTabs.openTab(tab);
    }

    onTabAuxClick(ev, tab) {
        // Middle click closes the tab, like in a browser.
        if (ev.button === 1 && !tab.pinned) {
            ev.preventDefault();
            this.recentTabs.closeTab(tab);
        }
    }

    onTabMouseDown(ev) {
        // Prevent the auto-scroll cursor on middle click.
        if (ev.button === 1) {
            ev.preventDefault();
        }
    }
}
