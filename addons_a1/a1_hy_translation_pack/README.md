# a1_hy_translation_pack

Stores the controlled Armenian terminology memory and translation governance for A1 Suite. Runtime translations stay in the `i18n/hy.po` directory of the module that owns each source string, preserving normal Odoo installation, upgrade, and removal behavior.

Regenerate and verify catalogs with:

```bash
bash scripts/update_translations.sh
python3 scripts/sync_a1_hy_catalogs.py
```
