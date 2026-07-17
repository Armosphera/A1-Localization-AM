{
    "name": "A1 Suite Stock Accounting Lockdown",
    "summary": "Keeps order and warehouse flows while disabling native valuation",
    "version": "19.0.1.0.0",
    "license": "LGPL-3",
    "author": "A1 Suite",
    "category": "A1 Suite/Security",
    "depends": [
        "a1_suite_accounting_lockdown",
        "purchase_stock",
        "sale_stock",
        "stock_account",
    ],
    "data": [
        "security/ir.model.access.csv",
        "data/stock_account_lockdown_data.xml",
    ],
    "post_init_hook": "post_init_hook",
    "application": False,
    "installable": True,
    "auto_install": False,
}
