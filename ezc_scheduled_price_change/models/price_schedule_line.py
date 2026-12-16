from odoo import api, fields, models


class EzcPriceScheduleLine(models.Model):
    _name = "ezc.price.schedule.line"
    _description = "Scheduled Price Change Line"
    _order = "schedule_id, id"
    _check_company_auto = True

    schedule_id = fields.Many2one(
        "ezc.price.schedule",
        string="Price Change",
        required=True,
        ondelete="cascade",
        index=True,
    )
    company_id = fields.Many2one(related="schedule_id.company_id", store=True)
    schedule_state = fields.Selection(related="schedule_id.state", string="Change Status")
    product_tmpl_id = fields.Many2one(
        "product.template",
        string="Product",
        required=True,
        index=True,
        check_company=True,
    )
    current_price = fields.Float(
        related="product_tmpl_id.list_price",
        string="Current Price",
        digits="Product Price",
    )
    cost = fields.Float(
        compute="_compute_cost",
        string="Cost",
        digits="Product Price",
        help="Product cost. For products with several variants, the average variant cost.",
    )
    new_price = fields.Float(string="New Price", digits="Product Price", required=True)
    old_price = fields.Float(
        string="Price Before",
        digits="Product Price",
        readonly=True,
        copy=False,
        help="Sales price of the product at the moment the change was applied.",
    )
    change_percent = fields.Float(
        string="Change %",
        compute="_compute_change_percent",
        help="Difference between the new price and the price it replaces.",
    )
    new_margin_percent = fields.Float(
        string="Margin %",
        compute="_compute_new_margin_percent",
        help="Margin on the new price, based on the product cost.",
    )
    state = fields.Selection(
        selection=[
            ("pending", "Pending"),
            ("applied", "Applied"),
            ("reverted", "Reverted"),
            ("skipped", "Not Reverted"),
        ],
        default="pending",
        required=True,
        copy=False,
        readonly=True,
    )

    _product_uniq = models.Constraint(
        "UNIQUE(schedule_id, product_tmpl_id)",
        "A product can only appear once in a price change.",
    )

    @api.depends_context("company")
    @api.depends("product_tmpl_id.standard_price", "product_tmpl_id.product_variant_ids.standard_price")
    def _compute_cost(self):
        for line in self:
            variants = line.product_tmpl_id.product_variant_ids
            # The template only exposes a cost when it has exactly one variant.
            if len(variants) > 1:
                line.cost = sum(variants.mapped("standard_price")) / len(variants)
            else:
                line.cost = line.product_tmpl_id.standard_price

    @api.depends("new_price", "old_price", "current_price", "state")
    def _compute_change_percent(self):
        for line in self:
            base = line.old_price if line.state != "pending" else line.current_price
            line.change_percent = (line.new_price - base) / base * 100 if base else 0.0

    @api.depends("new_price", "cost")
    def _compute_new_margin_percent(self):
        for line in self:
            line.new_margin_percent = (
                (line.new_price - line.cost) / line.new_price * 100 if line.new_price else 0.0
            )
