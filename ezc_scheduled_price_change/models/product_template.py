from odoo import fields, models


class ProductTemplate(models.Model):
    _inherit = "product.template"

    price_schedule_line_ids = fields.One2many(
        "ezc.price.schedule.line",
        "product_tmpl_id",
        string="Scheduled Price Changes",
    )
    price_schedule_count = fields.Integer(
        compute="_compute_price_schedule_count",
        string="Price Changes",
    )

    def _compute_price_schedule_count(self):
        data = self.env["ezc.price.schedule.line"]._read_group(
            [("product_tmpl_id", "in", self.ids)],
            groupby=["product_tmpl_id"],
            aggregates=["schedule_id:count_distinct"],
        )
        counts = {product.id: count for product, count in data}
        for product in self:
            product.price_schedule_count = counts.get(product.id, 0)

    def action_view_price_schedules(self):
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id(
            "ezc_scheduled_price_change.action_price_schedule"
        )
        action["domain"] = [("line_ids.product_tmpl_id", "=", self.id)]
        action["context"] = {}
        return action
