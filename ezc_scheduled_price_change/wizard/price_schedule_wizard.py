import math
from datetime import datetime, time, timedelta

import pytz

from odoo import Command, api, fields, models
from odoo.exceptions import UserError
from odoo.tools import float_round


class EzcPriceScheduleWizard(models.TransientModel):
    _name = "ezc.price.schedule.wizard"
    _description = "Schedule a Bulk Price Change"

    description = fields.Char(string="Description", help="e.g. 'Black Friday' or 'Spring price update'")
    product_tmpl_ids = fields.Many2many(
        "product.template",
        string="Products",
        default=lambda self: self._default_product_tmpl_ids(),
    )
    categ_ids = fields.Many2many(
        "product.category",
        string="Product Categories",
        help="All products in these categories (and their subcategories) are added too.",
    )
    method = fields.Selection(
        selection=[
            ("percent_increase", "Increase by %"),
            ("percent_decrease", "Decrease by %"),
            ("amount_increase", "Increase by amount"),
            ("amount_decrease", "Decrease by amount"),
            ("fixed", "Set a fixed price"),
        ],
        string="Change",
        required=True,
        default="percent_increase",
    )
    value = fields.Float(string="Value", digits="Product Price", required=True)
    rounding = fields.Selection(
        selection=[
            ("none", "No rounding"),
            ("whole", "Whole number (e.g. 25.00)"),
            ("99", "Ends in .99 (e.g. 24.99)"),
            ("95", "Ends in .95 (e.g. 24.95)"),
            ("90", "Ends in .90 (e.g. 24.90)"),
        ],
        string="Price Rounding",
        required=True,
        default="none",
        help="Charm pricing: round each new price to the nearest price with this ending.",
    )
    date_start = fields.Datetime(
        string="Apply On",
        required=True,
        default=lambda self: self._default_date_start(),
    )
    date_end = fields.Datetime(
        string="Revert On",
        help="Optional. Restore the previous prices on this date (for promotions).",
    )

    @api.model
    def _default_product_tmpl_ids(self):
        active_model = self.env.context.get("active_model")
        active_ids = self.env.context.get("active_ids") or []
        if active_model == "product.template":
            return [Command.set(active_ids)]
        if active_model == "product.product":
            templates = self.env["product.product"].browse(active_ids).product_tmpl_id
            return [Command.set(templates.ids)]
        return []

    @api.model
    def _default_date_start(self):
        """Tomorrow at midnight in the user's timezone, stored in UTC."""
        tz = pytz.timezone(self.env.user.tz or "UTC")
        tomorrow = datetime.now(tz).date() + timedelta(days=1)
        local_midnight = tz.localize(datetime.combine(tomorrow, time.min))
        return local_midnight.astimezone(pytz.utc).replace(tzinfo=None)

    def _get_products(self):
        self.ensure_one()
        products = self.product_tmpl_ids
        if self.categ_ids:
            products |= self.env["product.template"].search(
                [("categ_id", "child_of", self.categ_ids.ids)]
            )
        return products

    def _compute_new_price(self, price):
        """Return the new price for an old one, following the wizard settings."""
        self.ensure_one()
        if self.method == "percent_increase":
            new_price = price * (1 + self.value / 100)
        elif self.method == "percent_decrease":
            new_price = price * (1 - self.value / 100)
        elif self.method == "amount_increase":
            new_price = price + self.value
        elif self.method == "amount_decrease":
            new_price = price - self.value
        else:
            new_price = self.value
        new_price = self._round_price(new_price)
        precision = self.env["decimal.precision"].precision_get("Product Price")
        return max(float_round(new_price, precision_digits=precision), 0.0)

    def _round_price(self, price):
        if self.rounding == "none" or price <= 0:
            return price
        if self.rounding == "whole":
            return math.floor(price + 0.5)
        ending = int(self.rounding) / 100
        # Nearest price with this ending; never go to zero or below.
        rounded = math.floor(price - ending + 0.5) + ending
        if rounded <= 0:
            rounded = math.ceil(price - ending) + ending
        return rounded

    def action_preview(self):
        self.ensure_one()
        if self.date_end and self.date_end <= self.date_start:
            raise UserError(self.env._("The revert date must be later than the apply date."))
        if self.method != "fixed" and self.value <= 0:
            raise UserError(self.env._("Enter a value greater than zero."))
        products = self._get_products()
        if not products:
            raise UserError(self.env._("Select at least one product or category."))

        schedule = self.env["ezc.price.schedule"].create(
            {
                "description": self.description,
                "date_start": self.date_start,
                "date_end": self.date_end,
                "line_ids": [
                    Command.create(
                        {
                            "product_tmpl_id": product.id,
                            "new_price": self._compute_new_price(product.list_price),
                        }
                    )
                    for product in products
                ],
            }
        )
        return {
            "type": "ir.actions.act_window",
            "res_model": "ezc.price.schedule",
            "res_id": schedule.id,
            "view_mode": "form",
            "target": "current",
        }
