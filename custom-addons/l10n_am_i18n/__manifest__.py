{
    "name": "Armenia - Armenian i18n",
    "version": "0.1.0",
    "category": "Tools",
    "summary": "Registers the hy_AM locale (Eastern Armenian) for A1 Suite by Odoo.",
    "description": """
Armenia - Armenian i18n
========================

Registers the Eastern Armenian locale (``hy_AM``) so Odoo knows how to
format dates, decimals, and thousands separators for Armenian companies.

* File naming: PO files in A1 Suite modules use the ``hy`` prefix
  (ISO 639-1) to match Odoo's upstream convention. The locale record
  below uses the BCP 47 tag ``hy_AM`` because locale-formatted fields
  need a regional variant. See
  ``docs/armenian-translation-audit.md`` §2 for the language-code
  decision rationale.
""",
    "depends": [
        "base",
    ],
    "data": [
        "data/res.lang.csv",
    ],
    "author": "Samvel Stepanyan / Armosphera",
    "license": "LGPL-3",
    "installable": True,
}
