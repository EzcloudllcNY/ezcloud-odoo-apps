import { patch } from "@web/core/utils/patch";
import { WebClient } from "@web/webclient/webclient";
import { RecentTabsBar } from "./recent_tabs_bar";

patch(WebClient, {
    components: { ...WebClient.components, RecentTabsBar },
});
