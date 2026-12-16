from odoo import api, fields, models
from odoo.exceptions import AccessError, MissingError

DEFAULT_MAX_TABS = 12
MAX_TABS_PARAM = "ezc_recent_tabs.max_tabs"
# Models that make no sense as a tab.
EXCLUDED_MODELS = {"ezc.recent.tab", "res.config.settings"}


class EzcRecentTab(models.Model):
    _name = "ezc.recent.tab"
    _description = "Recent Record Tab"
    _order = "pinned desc, pin_date, id"

    user_id = fields.Many2one(
        "res.users",
        required=True,
        index=True,
        ondelete="cascade",
        default=lambda self: self.env.user,
    )
    res_model = fields.Char(string="Model", required=True)
    res_id = fields.Integer(string="Record ID", required=True)
    name = fields.Char(string="Title")
    model_name = fields.Char(string="Model Name")
    menu_id = fields.Many2one("ir.ui.menu", string="App", ondelete="set null")
    pinned = fields.Boolean()
    pin_date = fields.Datetime()
    visit_seq = fields.Integer(
        string="Visit Order",
        help="Increases on every visit; used to close the least recently used tabs first.",
    )

    _record_uniq = models.Constraint(
        "UNIQUE(user_id, res_model, res_id)",
        "A record can only have one tab per user.",
    )

    # ------------------------------------------------------------------
    # API used by the web client. Everything works on the current user.
    # ------------------------------------------------------------------

    @api.model
    def get_tabs(self):
        tabs = self.search([("user_id", "=", self.env.uid)])
        return [tab._to_client() for tab in tabs]

    @api.model
    def open_record(self, res_model, res_id, name=False, menu_id=False):
        """Register a visit of a record and return the updated tab list."""
        if self._is_trackable(res_model, res_id):
            tab = self.search(
                [("user_id", "=", self.env.uid), ("res_model", "=", res_model), ("res_id", "=", res_id)],
                limit=1,
            )
            last = self.search([("user_id", "=", self.env.uid)], order="visit_seq desc", limit=1)
            values = {"visit_seq": last.visit_seq + 1}
            if name:
                values["name"] = name[:120]
            menu = self.env["ir.ui.menu"].browse(menu_id).exists() if menu_id else None
            if not menu and not (tab and tab.menu_id):
                menu = self._guess_app(res_model)
            if menu:
                values["menu_id"] = menu.id
            if tab:
                tab.write(values)
            else:
                tab = self.create(
                    {
                        **values,
                        "res_model": res_model,
                        "res_id": res_id,
                        "model_name": self.env["ir.model"]._get(res_model).name,
                    }
                )
            self._trim(keep=tab)
        return self.get_tabs()

    @api.model
    def close_tab(self, tab_id):
        self.search([("id", "=", tab_id), ("user_id", "=", self.env.uid)]).unlink()
        return self.get_tabs()

    @api.model
    def close_unpinned(self):
        self.search([("user_id", "=", self.env.uid), ("pinned", "=", False)]).unlink()
        return self.get_tabs()

    @api.model
    def toggle_pin(self, tab_id):
        tab = self.search([("id", "=", tab_id), ("user_id", "=", self.env.uid)])
        if tab:
            pin = not tab.pinned
            tab.write({"pinned": pin, "pin_date": fields.Datetime.now() if pin else False})
            if not tab.pinned:
                self._trim()
        return self.get_tabs()

    @api.model
    def check_tab(self, tab_id):
        """Return True if the record behind the tab can still be opened; drop the tab otherwise."""
        tab = self.search([("id", "=", tab_id), ("user_id", "=", self.env.uid)])
        if not tab:
            return False
        if self._is_trackable(tab.res_model, tab.res_id):
            return True
        tab.unlink()
        return False

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @api.model
    def _get_max_tabs(self):
        value = self.env["ir.config_parameter"].sudo().get_param(MAX_TABS_PARAM)
        try:
            value = int(value) if value else 0
        except (TypeError, ValueError):
            value = 0
        return value if value > 0 else DEFAULT_MAX_TABS

    @api.model
    def _is_trackable(self, res_model, res_id):
        if not isinstance(res_id, int) or res_id <= 0 or res_model in EXCLUDED_MODELS:
            return False
        if res_model not in self.env:
            return False
        model = self.env[res_model]
        if model._transient or model._abstract:
            return False
        record = model.browse(res_id)
        try:
            record.check_access("read")
            return bool(record.exists())
        except (AccessError, MissingError):
            return False

    @api.model
    def _guess_app(self, res_model):
        """Find the app (top-level menu) the user would open this model from."""
        actions = self.env["ir.actions.act_window"].sudo().search([("res_model", "=", res_model)])
        if not actions:
            return self.env["ir.ui.menu"]
        # ir.ui.menu.search only returns menus visible to the current user.
        menus = self.env["ir.ui.menu"].search(
            [("action", "in", [f"ir.actions.act_window,{action.id}" for action in actions])],
            limit=1,
        )
        if not menus or not menus.parent_path:
            return menus
        return self.env["ir.ui.menu"].browse(int(menus.parent_path.split("/")[0])).exists()

    @api.model
    def _trim(self, keep=None):
        """Close the least recently visited unpinned tabs above the limit."""
        unpinned = self.search(
            [("user_id", "=", self.env.uid), ("pinned", "=", False)],
            order="visit_seq desc, id desc",
        )
        if keep:
            unpinned = keep.filtered(lambda t: not t.pinned) | (unpinned - keep)
        unpinned[self._get_max_tabs():].unlink()

    def _to_client(self):
        self.ensure_one()
        return {
            "id": self.id,
            "res_model": self.res_model,
            "res_id": self.res_id,
            "name": self.name or f"{self.model_name or self.res_model} #{self.res_id}",
            "model_name": self.model_name or self.res_model,
            "menu_id": self.menu_id.id,
            "pinned": self.pinned,
        }
