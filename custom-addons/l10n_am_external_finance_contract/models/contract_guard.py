"""Helpers for the l10n_am_external_finance_contract module.

Exposes the ``is_external_finance_caller`` predicate used by
``account.move`` / ``account.journal`` overrides to allow writes from
the import wizard while blocking every other caller in import_only
mode.
"""

import sys

# Trusted caller module families.
#
# ``l10n_am_external_finance`` — the import wizard itself (always trusted).
#
# ``l10n_am`` — trusted only for ``account.journal`` because the chart
#     template installer (rollback-only chart-load proofs, chart
#     replacement tests) creates journals with non-allowlisted codes
#     as part of admin-only audit actions. We do **not** trust
#     ``l10n_am`` for ``account.move`` — chart-load proofs must never
#     post moves (that would defeat the import-only invariant for real
#     companies).
_MOVE_TRUSTED_CALLER_PREFIXES = (
    "odoo.addons.l10n_am_external_finance",
)
_JOURNAL_TRUSTED_CALLER_PREFIXES = (
    "odoo.addons.l10n_am_external_finance",
    "odoo.addons.l10n_am",
)


def _walk_caller_modules(max_depth=20):
    """Yield ``__name__`` for every Python frame from this function upward.

    Stops when we run out of frames or hit ``max_depth``.
    """
    frame = sys._getframe(0)
    # Skip this helper's frame.
    frame = frame.f_back
    depth = 0
    while frame is not None and depth < max_depth:
        module_name = (frame.f_globals or {}).get("__name__", "")
        yield module_name
        frame = frame.f_back
        depth += 1


def _is_trusted_module(module_name, prefixes):
    if not module_name:
        return False
    return any(
        module_name == prefix or module_name.startswith(prefix + ".")
        for prefix in prefixes
    )


def is_external_finance_caller(prefixes=None):
    """Return True if any caller frame is inside a trusted module family.

    When ``prefixes`` is None we default to the move trusted set
    (``l10n_am_external_finance`` only). The journal override passes
    its own set that also trusts ``l10n_am``.
    """
    if prefixes is None:
        prefixes = _MOVE_TRUSTED_CALLER_PREFIXES
    for module_name in _walk_caller_modules():
        if _is_trusted_module(module_name, prefixes):
            return True
    return False


def first_external_finance_caller_module(prefixes=None):
    """Return the first matched trusted caller module name, or ''."""
    if prefixes is None:
        prefixes = _MOVE_TRUSTED_CALLER_PREFIXES
    for module_name in _walk_caller_modules():
        if _is_trusted_module(module_name, prefixes):
            return module_name
    return ""