import logging

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError

_logger = logging.getLogger(__name__)


class EzcPriceSchedule(models.Model):
    _name = "ezc.price.schedule"
    _description = "Scheduled Price Change"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "date_start desc, id desc"
    _check_company_auto = True

    name = fields.Char(
        string="Reference",
        required=True,
        copy=False,
        readonly=True,
        default=lambda self: self.env._("New"),
    )
    description = fields.Char(
        string="Description",
        tracking=True,
        help="Short label for this change, e.g. 'Black Friday' or '2027 price increase'.",
    )
    state = fields.Selection(
        selection=[
            ("draft", "Draft"),
            ("scheduled", "Scheduled"),
            ("active", "Active"),
            ("done", "Done"),
            ("cancel", "Cancelled"),
        ],
        default="draft",
        required=True,
        copy=False,
        tracking=True,
        index=True,
        help="Draft: prices can still be reviewed and edited.\n"
        "Scheduled: new prices will be applied automatically on the start date.\n"
        "Active: new prices are applied and will be reverted on the end date.\n"
        "Done: the change is finished (applied, or applied and reverted).",
    )
    date_start = fields.Datetime(
        string="Apply On",
        required=True,
        tracking=True,
        index=True,
        help="Date and time when the new prices are applied.",
    )
    date_end = fields.Datetime(
        string="Revert On",
        tracking=True,
        index=True,
        help="Optional. Date and time when the previous prices are restored "
        "(useful for promotions). Leave empty for a permanent change.",
    )
    date_applied = fields.Datetime(string="Applied At", readonly=True, copy=False)
    date_reverted = fields.Datetime(string="Reverted At", readonly=True, copy=False)
    user_id = fields.Many2one(
        "res.users",
        string="Responsible",
        default=lambda self: self.env.user,
        tracking=True,
    )
    company_id = fields.Many2one(
        "res.company",
        string="Company",
        required=True,
        default=lambda self: self.env.company,
        index=True,
    )
    line_ids = fields.One2many(
        "ezc.price.schedule.line",
        "schedule_id",
        string="Products",
        copy=True,
    )
    line_count = fields.Integer(compute="_compute_line_count", string="Products Count")
    note = fields.Html(string="Notes")

    _check_dates = models.Constraint(
        "CHECK(date_end IS NULL OR date_end > date_start)",
        "The revert date must be later than the apply date.",
    )

    @api.depends("line_ids")
    def _compute_line_count(self):
        for schedule in self:
            schedule.line_count = len(schedule.line_ids)

    @api.depends("name", "description")
    def _compute_display_name(self):
        for schedule in self:
            schedule.display_name = (
                f"{schedule.name} - {schedule.description}"
                if schedule.description
                else schedule.name
            )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get("name") or vals["name"] == self.env._("New"):
                vals["name"] = self.env["ir.sequence"].next_by_code("ezc.price.schedule") or "/"
        return super().create(vals_list)

    def unlink(self):
        if any(schedule.state in ("active", "done") for schedule in self):
            raise UserError(
                self.env._("You cannot delete a price change that has already been applied.")
            )
        return super().unlink()

    # ------------------------------------------------------------------
    # Actions
    # ------------------------------------------------------------------

    def action_schedule(self):
        for schedule in self:
            if schedule.state != "draft":
                continue
            if not schedule.line_ids:
                raise UserError(
                    self.env._("Add at least one product to %s before scheduling it.", schedule.name)
                )
            schedule._check_overlaps()
            schedule.state = "scheduled"
        # Anything already due is applied right away instead of waiting for the cron.
        self.filtered(
            lambda s: s.state == "scheduled" and s.date_start <= fields.Datetime.now()
        )._apply_prices()
        return True

    def action_apply_now(self):
        for schedule in self:
            if schedule.state not in ("draft", "scheduled"):
                raise UserError(self.env._("Only draft or scheduled price changes can be applied."))
            if schedule.state == "draft":
                schedule.action_schedule()
        to_apply = self.filtered(lambda s: s.state == "scheduled")
        to_apply.write({"date_start": fields.Datetime.now()})
        to_apply._apply_prices()
        return True

    def action_revert_now(self):
        if any(schedule.state != "active" for schedule in self):
            raise UserError(self.env._("Only active price changes can be reverted."))
        self._revert_prices()
        return True

    def action_cancel(self):
        if any(schedule.state in ("active", "done") for schedule in self):
            raise UserError(
                self.env._(
                    "An applied price change cannot be cancelled. "
                    "Use 'Revert Now' to restore the previous prices."
                )
            )
        self.write({"state": "cancel"})
        return True

    def action_draft(self):
        self.filtered(lambda s: s.state in ("scheduled", "cancel")).write({"state": "draft"})
        return True

    def action_view_products(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Products"),
            "res_model": "product.template",
            "view_mode": "list,form",
            "domain": [("id", "in", self.line_ids.product_tmpl_id.ids)],
        }

    # ------------------------------------------------------------------
    # Business logic
    # ------------------------------------------------------------------

    def _check_overlaps(self):
        """Refuse to schedule a product in two changes whose periods overlap."""
        self.ensure_one()
        products = self.line_ids.product_tmpl_id
        others = self.search(
            [
                ("id", "!=", self.id),
                ("state", "in", ("scheduled", "active")),
                ("line_ids.product_tmpl_id", "in", products.ids),
            ]
        )
        my_end = self.date_end or fields.Datetime.to_datetime("9999-12-31")
        conflicts = []
        for other in others:
            other_end = other.date_end or fields.Datetime.to_datetime("9999-12-31")
            if other.date_start < my_end and self.date_start < other_end:
                shared = other.line_ids.product_tmpl_id & products
                conflicts.append(
                    f"{other.display_name}: {', '.join(shared[:5].mapped('display_name'))}"
                    + ("..." if len(shared) > 5 else "")
                )
        if conflicts:
            raise ValidationError(
                self.env._(
                    "Some products are already in another scheduled price change "
                    "for an overlapping period:\n%s",
                    "\n".join(conflicts),
                )
            )

    def _apply_prices(self):
        now = fields.Datetime.now()
        for schedule in self:
            for line in schedule.line_ids:
                product = line.product_tmpl_id
                line.write({"old_price": product.list_price, "state": "applied"})
                product.list_price = line.new_price
            schedule.write(
                {
                    "state": "active" if schedule.date_end else "done",
                    "date_applied": now,
                }
            )
            schedule.message_post(
                body=self.env._("New prices applied to %s product(s).", len(schedule.line_ids))
            )

    def _revert_prices(self):
        now = fields.Datetime.now()
        for schedule in self:
            reverted = skipped = 0
            for line in schedule.line_ids.filtered(lambda l: l.state == "applied"):
                product = line.product_tmpl_id
                # Leave the price alone if someone changed it manually in the meantime.
                if product.currency_id.compare_amounts(product.list_price, line.new_price) == 0:
                    product.list_price = line.old_price
                    line.state = "reverted"
                    reverted += 1
                else:
                    line.state = "skipped"
                    skipped += 1
            schedule.write({"state": "done", "date_reverted": now})
            body = self.env._("Previous prices restored on %s product(s).", reverted)
            if skipped:
                body += " " + self.env._(
                    "%s product(s) were skipped because their price was changed manually "
                    "after the change was applied.",
                    skipped,
                )
            schedule.message_post(body=body)

    @api.model
    def _cron_process_schedules(self):
        now = fields.Datetime.now()
        to_apply = self.search([("state", "=", "scheduled"), ("date_start", "<=", now)])
        to_revert = self.search([("state", "=", "active"), ("date_end", "<=", now)])
        for method, schedules in (("_apply_prices", to_apply), ("_revert_prices", to_revert)):
            for schedule in schedules:
                try:
                    with self.env.cr.savepoint():
                        getattr(schedule, method)()
                except Exception as error:  # noqa: BLE001 - one failure must not block the others
                    _logger.exception("Scheduled price change %s failed", schedule.name)
                    schedule.message_post(
                        body=self.env._("Automatic processing failed: %s", error)
                    )
