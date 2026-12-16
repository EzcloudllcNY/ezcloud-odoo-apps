{
    "name": "Scheduled Price Changes",
    "version": "19.0.1.0.0",
    "summary": "Plan product price changes in advance: bulk update by % or amount, "
    "preview, apply on a date and auto-revert after a promotion",
    "description": """
Schedule product sales price changes for a future date and time.
Bulk increase or decrease prices by percentage or fixed amount, round to
charm prices (.99 / .95 / .90), preview every new price and margin before
confirming, and automatically restore the old prices when a promotion ends.
""",
    "category": "Sales/Sales",
    "author": "EZ Cloud Labs",
    "website": "https://ezcloudlabs.com",
    "maintainer": "EZ Cloud Labs",
    "support": "support@ezcloudlabs.com",
    "license": "LGPL-3",
    "depends": ["sale"],
    "data": [
        "security/ir.model.access.csv",
        "security/price_schedule_security.xml",
        "data/ir_sequence_data.xml",
        "data/ir_cron_data.xml",
        "views/price_schedule_views.xml",
        "views/product_template_views.xml",
        "wizard/price_schedule_wizard_views.xml",
        "views/menus.xml",
    ],
    "images": [
        "static/description/banner.png",
        "static/description/screenshot_1_wizard.png",
        "static/description/screenshot_2_preview.png",
    ],
    "installable": True,
    "application": False,
    "auto_install": False,
}
