import { onMounted, onWillUnmount, status } from "@odoo/owl";
import { useService } from "@web/core/utils/hooks";
import { effect } from "@web/core/utils/reactive";
import { patch } from "@web/core/utils/patch";
import { FormController } from "@web/views/form/form_controller";

patch(FormController.prototype, {
    setup() {
        super.setup(...arguments);
        if (this.env.inDialog) {
            return;
        }
        const recentTabs = useService("recent_tabs");
        onMounted(() => {
            effect(
                (model) => {
                    if (status(this) !== "mounted") {
                        return;
                    }
                    const root = model.root;
                    if (root.isNew || !root.resId) {
                        recentTabs.setCurrent(null);
                        return;
                    }
                    recentTabs.trackRecord({
                        resModel: root.resModel,
                        resId: root.resId,
                        name: root.data.display_name,
                    });
                },
                [this.model]
            );
        });
        onWillUnmount(() => recentTabs.setCurrent(null));
    },
});
