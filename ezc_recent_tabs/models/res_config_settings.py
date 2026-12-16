from odoo import fields, models

from .recent_tab import DEFAULT_MAX_TABS, MAX_TABS_PARAM


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    ezc_recent_tabs_max = fields.Integer(
        string="Maximum Recent Tabs",
        config_parameter=MAX_TABS_PARAM,
        default=DEFAULT_MAX_TABS,
        help="How many unpinned tabs each user keeps. Older ones close automatically. "
        "Pinned tabs are not counted.",
    )
