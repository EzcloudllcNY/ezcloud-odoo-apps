from odoo.tests import TransactionCase, tagged

from ..models.recent_tab import MAX_TABS_PARAM


@tagged("post_install", "-at_install")
class TestRecentTab(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Tab = cls.env["ezc.recent.tab"]
        cls.partners = cls.env["res.partner"].create([{"name": f"Partner {i}"} for i in range(6)])
        cls.user = cls.env["res.users"].create({
            "name": "Tabs User",
            "login": "ezc_tabs_user",
            "group_ids": [(6, 0, [cls.env.ref("base.group_user").id])],
        })
        cls.other_user = cls.env["res.users"].create({
            "name": "Other User",
            "login": "ezc_tabs_other",
            "group_ids": [(6, 0, [cls.env.ref("base.group_user").id])],
        })
        cls.env["ir.config_parameter"].sudo().set_param(MAX_TABS_PARAM, 3)

    def _open(self, partner, user=None):
        Tab = self.Tab.with_user(user or self.user)
        return Tab.open_record("res.partner", partner.id, partner.name)

    def _ids(self, tabs):
        return [t["res_id"] for t in tabs]

    def test_open_creates_tab_once(self):
        self._open(self.partners[0])
        tabs = self._open(self.partners[0])
        self.assertEqual(self._ids(tabs), [self.partners[0].id])
        self.assertEqual(tabs[0]["name"], "Partner 0")
        self.assertEqual(tabs[0]["model_name"], "Contact")

    def test_tabs_keep_opening_order(self):
        for partner in self.partners[:3]:
            self._open(partner)
        tabs = self._open(self.partners[0])  # revisit does not move the tab
        self.assertEqual(self._ids(tabs), self.partners[:3].ids)

    def test_limit_closes_least_recently_visited(self):
        for partner in self.partners[:3]:
            self._open(partner)
        self._open(self.partners[0])  # partner 0 is now the most recent
        tabs = self._open(self.partners[3])
        self.assertEqual(self._ids(tabs), [self.partners[0].id, self.partners[2].id, self.partners[3].id])

    def test_pinned_tabs_first_and_not_counted(self):
        for partner in self.partners[:3]:
            self._open(partner)
        tab_id = self.Tab.with_user(self.user).get_tabs()[2]["id"]
        tabs = self.Tab.with_user(self.user).toggle_pin(tab_id)
        self.assertTrue(tabs[0]["pinned"])
        self.assertEqual(tabs[0]["res_id"], self.partners[2].id)
        for partner in self.partners[3:6]:
            tabs = self._open(partner)
        self.assertEqual(len(tabs), 4, "1 pinned + 3 unpinned")
        self.assertEqual(tabs[0]["res_id"], self.partners[2].id)

    def test_close_and_close_unpinned(self):
        for partner in self.partners[:3]:
            self._open(partner)
        Tab = self.Tab.with_user(self.user)
        tabs = Tab.get_tabs()
        Tab.toggle_pin(tabs[0]["id"])
        tabs = Tab.close_tab(tabs[1]["id"])
        self.assertEqual(len(tabs), 2)
        tabs = Tab.close_unpinned()
        self.assertEqual(self._ids(tabs), [self.partners[0].id])

    def test_tabs_are_private(self):
        self._open(self.partners[0])
        other_tabs = self._open(self.partners[1], user=self.other_user)
        self.assertEqual(self._ids(other_tabs), [self.partners[1].id])
        my_tab_id = self.Tab.with_user(self.user).get_tabs()[0]["id"]
        # Another user cannot close or pin my tab.
        self.Tab.with_user(self.other_user).close_tab(my_tab_id)
        self.Tab.with_user(self.other_user).toggle_pin(my_tab_id)
        tabs = self.Tab.with_user(self.user).get_tabs()
        self.assertEqual(len(tabs), 1)
        self.assertFalse(tabs[0]["pinned"])

    def test_untrackable_records_are_ignored(self):
        Tab = self.Tab.with_user(self.user)
        self.assertEqual(Tab.open_record("res.config.settings", 1, "Settings"), [])
        self.assertEqual(Tab.open_record("no.such.model", 1, "x"), [])
        self.assertEqual(Tab.open_record("res.partner", 999999999, "Ghost"), [])

    def test_check_tab_drops_deleted_record(self):
        partner = self.env["res.partner"].create({"name": "Temporary"})
        tab_id = self._open(partner)[0]["id"]
        Tab = self.Tab.with_user(self.user)
        self.assertTrue(Tab.check_tab(tab_id))
        partner.unlink()
        self.assertFalse(Tab.check_tab(tab_id))
        self.assertEqual(Tab.get_tabs(), [])

    def test_settings_limit(self):
        settings = self.env["res.config.settings"].create({"ezc_recent_tabs_max": 5})
        settings.execute()
        self.assertEqual(self.Tab._get_max_tabs(), 5)

    def test_default_limit_when_not_configured(self):
        self.env["ir.config_parameter"].sudo().search([("key", "=", MAX_TABS_PARAM)]).unlink()
        self.assertEqual(self.Tab._get_max_tabs(), 12)
        for partner in self.partners:
            tabs = self._open(partner)
        self.assertEqual(len(tabs), 6)

    def test_app_is_guessed_when_unknown(self):
        tabs = self._open(self.partners[0])
        menu = self.env["ir.ui.menu"].browse(tabs[0]["menu_id"])
        self.assertTrue(menu, "Contacts are reachable from a menu, so an app is found")
        self.assertFalse(menu.parent_id, "The tab stores the top-level app, not a submenu")
