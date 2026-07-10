# License compliance governance

## Conclusion
A1 Suite must remain distributable as an on-premise Community/OCA/custom package without copying Odoo Enterprise code. License review is therefore a release gate, not an afterthought.

## Policy
A1 custom Odoo modules currently use `LGPL-3` in their manifests. OCA modules may use AGPL, LGPL or other open-source licenses depending on the repository. Each OCA candidate must be reviewed before inclusion.

## Decision records
Use `data/governance/oca_license_decision_register_template.csv` to document candidate module decisions.

## Minimum fields

- repository and module
- Odoo version branch
- license
- license source
- compatibility status
- security status
- decision
- reviewer
- review date

## Production rule
No external module may move to production unless its license and version pin are recorded.
