from datetime import timedelta

from odoo import fields
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestPriceSchedule(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Product = cls.env["product.template"]
        cls.Schedule = cls.env["ezc.price.schedule"]
        cls.Wizard = cls.env["ezc.price.schedule.wizard"]
        cls.product_a = cls.Product.create({"name": "Product A", "list_price": 100.0, "standard_price": 60.0})
        cls.product_b = cls.Product.create({"name": "Product B", "list_price": 37.40})
        cls.now = fields.Datetime.now()

    def _wizard(self, **vals):
        defaults = {
            "product_tmpl_ids": [(6, 0, (self.product_a | self.product_b).ids)],
            "date_start": self.now + timedelta(days=1),
        }
        defaults.update(vals)
        return self.Wizard.create(defaults)

    def _schedule_from_wizard(self, **vals):
        action = self._wizard(**vals).action_preview()
        return self.Schedule.browse(action["res_id"])

    def _line(self, schedule, product):
        return schedule.line_ids.filtered(lambda l: l.product_tmpl_id == product)

    # --- price computation -------------------------------------------------

    def test_methods(self):
        cases = [
            ("percent_increase", 10, 110.0),
            ("percent_decrease", 25, 75.0),
            ("amount_increase", 5, 105.0),
            ("amount_decrease", 5, 95.0),
            ("fixed", 42, 42.0),
        ]
        for method, value, expected in cases:
            wizard = self._wizard(method=method, value=value)
            self.assertAlmostEqual(wizard._compute_new_price(100.0), expected, msg=method)

    def test_price_never_negative(self):
        wizard = self._wizard(method="amount_decrease", value=500)
        self.assertEqual(wizard._compute_new_price(100.0), 0.0)

    def test_charm_rounding(self):
        cases = [
            ("99", 37.40, 36.99),
            ("99", 37.60, 37.99),
            ("95", 110.0, 109.95),
            ("90", 12.30, 11.90),
            ("whole", 24.49, 24.0),
            ("whole", 24.50, 25.0),
            ("99", 0.30, 0.99),
        ]
        for rounding, price, expected in cases:
            wizard = self._wizard(method="amount_increase", value=0.0001, rounding=rounding)
            self.assertAlmostEqual(wizard._compute_new_price(price), expected, msg=f"{rounding} {price}")

    # --- wizard -------------------------------------------------------------

    def test_wizard_creates_draft_preview(self):
        schedule = self._schedule_from_wizard(method="percent_increase", value=10, description="Spring")
        self.assertEqual(schedule.state, "draft")
        self.assertEqual(schedule.line_count, 2)
        self.assertAlmostEqual(self._line(schedule, self.product_a).new_price, 110.0)
        # Preview changes nothing yet.
        self.assertEqual(self.product_a.list_price, 100.0)

    def test_wizard_categories(self):
        categ = self.env["product.category"].create({"name": "Hats"})
        child = self.env["product.category"].create({"name": "Fur hats", "parent_id": categ.id})
        product_c = self.Product.create({"name": "Product C", "list_price": 10.0, "categ_id": child.id})
        schedule = self._schedule_from_wizard(
            product_tmpl_ids=[(5, 0, 0)], categ_ids=[(6, 0, categ.ids)], value=10,
        )
        self.assertEqual(schedule.line_ids.product_tmpl_id, product_c)

    def test_wizard_defaults_from_variants(self):
        wizard = self.Wizard.with_context(
            active_model="product.product", active_ids=self.product_a.product_variant_ids.ids,
        ).create({"value": 1})
        self.assertEqual(wizard.product_tmpl_ids, self.product_a)

    # --- lifecycle ----------------------------------------------------------

    def test_future_schedule_waits_for_cron(self):
        schedule = self._schedule_from_wizard(method="percent_increase", value=10)
        schedule.action_schedule()
        self.assertEqual(schedule.state, "scheduled")
        self.Schedule._cron_process_schedules()
        self.assertEqual(self.product_a.list_price, 100.0, "Not due yet")

        schedule.date_start = self.now - timedelta(minutes=1)
        self.Schedule._cron_process_schedules()
        self.assertEqual(schedule.state, "done", "Permanent change: no revert date")
        self.assertEqual(self.product_a.list_price, 110.0)
        self.assertEqual(self._line(schedule, self.product_a).old_price, 100.0)

    def test_due_schedule_applies_immediately(self):
        schedule = self._schedule_from_wizard(value=10, date_start=self.now - timedelta(hours=1))
        schedule.action_schedule()
        self.assertEqual(schedule.state, "done")
        self.assertEqual(self.product_a.list_price, 110.0)

    def test_promotion_reverts(self):
        schedule = self._schedule_from_wizard(
            method="percent_decrease", value=20,
            date_start=self.now - timedelta(hours=2), date_end=self.now + timedelta(days=3),
        )
        schedule.action_schedule()
        self.assertEqual(schedule.state, "active")
        self.assertEqual(self.product_a.list_price, 80.0)

        schedule.date_end = self.now - timedelta(minutes=1)
        self.Schedule._cron_process_schedules()
        self.assertEqual(schedule.state, "done")
        self.assertEqual(self.product_a.list_price, 100.0)
        self.assertEqual(self.product_b.list_price, 37.40)
        self.assertEqual(set(schedule.line_ids.mapped("state")), {"reverted"})

    def test_revert_skips_manually_changed_price(self):
        schedule = self._schedule_from_wizard(
            method="percent_decrease", value=20,
            date_start=self.now - timedelta(hours=2), date_end=self.now + timedelta(days=1),
        )
        schedule.action_schedule()
        self.product_a.list_price = 95.0  # someone edits the price during the promotion
        schedule.action_revert_now()
        self.assertEqual(self.product_a.list_price, 95.0)
        self.assertEqual(self._line(schedule, self.product_a).state, "skipped")
        self.assertEqual(self._line(schedule, self.product_b).state, "reverted")

    def test_apply_now(self):
        schedule = self._schedule_from_wizard(value=10)
        schedule.action_apply_now()
        self.assertEqual(schedule.state, "done")
        self.assertEqual(self.product_a.list_price, 110.0)

    def test_cancel_and_back_to_draft(self):
        schedule = self._schedule_from_wizard(value=10)
        schedule.action_schedule()
        schedule.action_cancel()
        self.assertEqual(schedule.state, "cancel")
        schedule.action_draft()
        self.assertEqual(schedule.state, "draft")

    # --- guards -------------------------------------------------------------

    def test_overlap_is_refused(self):
        start = self.now + timedelta(days=1)
        first = self._schedule_from_wizard(value=10, date_start=start, date_end=start + timedelta(days=5))
        first.action_schedule()
        second = self._schedule_from_wizard(value=5, date_start=start + timedelta(days=2))
        with self.assertRaises(ValidationError):
            second.action_schedule()
        # After the first one ends there is no conflict.
        second.date_start = start + timedelta(days=6)
        second.action_schedule()
        self.assertEqual(second.state, "scheduled")

    def test_cannot_cancel_or_delete_applied(self):
        schedule = self._schedule_from_wizard(value=10)
        schedule.action_apply_now()
        with self.assertRaises(UserError):
            schedule.action_cancel()
        with self.assertRaises(UserError):
            schedule.unlink()

    def test_empty_schedule_cannot_be_scheduled(self):
        schedule = self.Schedule.create({"date_start": self.now})
        with self.assertRaises(UserError):
            schedule.action_schedule()

    def test_cost_and_margin_for_multi_variant_product(self):
        attribute = self.env["product.attribute"].create({
            "name": "Size",
            "value_ids": [(0, 0, {"name": "S"}), (0, 0, {"name": "L"})],
        })
        product = self.Product.create({
            "name": "Hat",
            "list_price": 100.0,
            "attribute_line_ids": [(0, 0, {
                "attribute_id": attribute.id,
                "value_ids": [(6, 0, attribute.value_ids.ids)],
            })],
        })
        variant_s, variant_l = product.product_variant_ids
        variant_s.standard_price = 40.0
        variant_l.standard_price = 60.0
        schedule = self._schedule_from_wizard(product_tmpl_ids=[(6, 0, product.ids)], method="fixed", value=80)
        line = schedule.line_ids
        self.assertAlmostEqual(line.cost, 50.0)
        self.assertAlmostEqual(line.new_margin_percent, 37.5)

    def test_salesman_can_read_but_not_change(self):
        salesman = self.env["res.users"].create({
            "name": "Salesman",
            "login": "ezc_salesman",
            "group_ids": [(6, 0, [self.env.ref("sales_team.group_sale_salesman").id])],
        })
        schedule = self._schedule_from_wizard(value=10)
        as_salesman = schedule.with_user(salesman)
        self.assertEqual(as_salesman.line_count, 2)
        with self.assertRaises(AccessError):
            self.Schedule.with_user(salesman).create({"date_start": self.now})
        with self.assertRaises(AccessError):
            as_salesman.write({"description": "x"})
        with self.assertRaises(AccessError):
            self.Wizard.with_user(salesman).create({"value": 5})
        with self.assertRaises(AccessError):
            as_salesman.action_apply_now()
        self.assertEqual(self.product_a.list_price, 100.0)

    def test_product_smart_button_count(self):
        self._schedule_from_wizard(value=10)
        self._schedule_from_wizard(value=20)
        self.assertEqual(self.product_a.price_schedule_count, 2)
