{
    "name": "A1 Suite by Odoo - Brand",
    "version": "0.1.0",
    "category": "Tools",
    "summary": "A1 Suite co-brand layer: A1 mark on login + letterhead, brand colors per company.",
    "description": """
A1 Suite by Odoo — Brand Layer
==============================

Self-contained rebrand layer for the A1 Suite by Odoo deployment. Adds the
A1 mark on the login page, configures per-company brand colors, and wires
the document footer used by report letterheads.

What this module does
---------------------

* Inherits ``res.company`` with ``a1_logo`` (logo binary), brand colors
  ``a1_brand_color_primary`` (default ``#1E3A3A``) and
  ``a1_brand_color_accent`` (default ``#6D28D9``), and
  ``a1_document_footer_text``.
* Inherits the ``res.company`` form view so the operator can set these in
  Settings → Companies.
* Inherits ``web.login`` to render the A1 mark above the login form with a
  ``by Odoo`` caption.
* Sets ``web_debranding.icon_url`` as a default system parameter pointing to
  the A1 favicon.
* Adds a backend SCSS that exposes the brand colors as CSS custom
  properties so brand customization is per-company and not global.

Out of scope
------------

* Functional changes to accounting, sales, purchase, or any core workflow.
* Replacement of any Odoo wordmark in technical surfaces (HTTP headers,
  copyright, system-name) — those stay Odoo-branded for license hygiene
  (see ``docs/a1-suite-by-odoo-plan-20260709-v2.md`` §D1).

Co-brand, never de-brand.
""",
    "depends": [
        "web",
        "base",
    ],
    "data": [
        "views/brand_views.xml",
        "views/web_login.xml",
        "data/default_brand_data.xml",
        "security/ir.model.access.csv",
    ],
    "assets": {
        "web.assets_backend": [
            "a1_suite_brand/static/src/scss/a1_brand.scss",
        ],
    },
    "author": "Samvel Stepanyan / Armosphera",
    "license": "LGPL-3",
    "installable": True,
}
