# A1 v0.8 static Odoo addon lint rules

## Вывод

Static lint не заменяет настоящий Odoo registry install test, но отсекает типовые packaging mistakes до запуска контейнера.

## Проверки

1. `__manifest__.py` должен парситься через `ast.literal_eval`.
2. Manifest должен содержать `name`, `version`, `license`, `depends`, `data`, `installable`.
3. Version должен начинаться с `19.0.`.
4. Manifest `data` должен указывать только существующие файлы.
5. XML files должны быть well-formed.
6. `ir.model.access.csv` должен ссылаться на модели, объявленные через `_name` в Python.
7. A1 dependency graph не должен иметь циклов.
8. `odoo_install_matrix_v0.8.json` должен покрывать все modules.
9. `a1_legacy_bridge` не должен иметь default target на accounting models.
10. Security groups не должны зависеть от `base.module_category_accounting`, чтобы не затягивать accounting app ради категорий.

## Known limitations

Static lint не проверяет:

- реальную Odoo registry loading;
- существование external IDs из Odoo core;
- изменение Odoo 19 view semantics;
- ACL поведение в браузере;
- OCA dependency compatibility.

Эти проверки выполняются в Docker/Odoo режиме.
