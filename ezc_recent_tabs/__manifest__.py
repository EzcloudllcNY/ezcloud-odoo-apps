{
    "name": "Recent Records Tabs",
    "version": "19.0.1.0.0",
    "summary": "Browser-like tabs of recently opened records under the main menu: "
    "one click to go back, pin the ones you need, close the rest",
    "description": """
Adds a compact tab bar under the main menu with the records you opened recently
(sales orders, contacts, products, invoices, any form). Click a tab to jump back,
pin the records you work with every day, close the ones you no longer need.
Tabs are saved per user on the server, so they follow you across browsers and devices.
""",
    "category": "Productivity",
    "author": "EZ Cloud Labs",
    "website": "https://ezcloudlabs.com",
    "maintainer": "EZ Cloud Labs",
    "support": "support@ezcloudlabs.com",
    "license": "LGPL-3",
    "depends": ["web", "base_setup"],
    "data": [
        "security/ir.model.access.csv",
        "security/recent_tab_security.xml",
        "views/res_config_settings_views.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "ezc_recent_tabs/static/src/**/*",
        ],
    },
    "images": ["static/description/banner.png"],
    "installable": True,
    "application": False,
    "auto_install": False,
}
