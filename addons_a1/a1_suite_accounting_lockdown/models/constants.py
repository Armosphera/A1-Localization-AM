AUDIT_WRITE_CONTEXT = "a1_lockdown_audit_write"

PROTECTED_MUTATION_MODEL_NAMES = (
    "account.account",
    "account.bank.statement",
    "account.bank.statement.line",
    "account.full.reconcile",
    "account.journal",
    "account.move",
    "account.move.line",
    "account.partial.reconcile",
    "account.payment",
    "account.reconcile.model",
    "account.reconcile.model.line",
    "payment.token",
    "payment.transaction",
)

PROTECTED_WIZARD_MODEL_NAMES = (
    "account.automatic.entry.wizard",
    "account.move.reversal",
    "account.payment.register",
    "account.resequence.wizard",
    "account.secure.entries.wizard",
    "payment.refund.wizard",
    "validate.account.move",
)

PROTECTED_ACL_MODEL_NAMES = (
    *PROTECTED_MUTATION_MODEL_NAMES,
    *PROTECTED_WIZARD_MODEL_NAMES,
)

OPERATION_SELECTION = (
    ("create", "Create"),
    ("write", "Modify"),
    ("unlink", "Delete"),
    ("post", "Post"),
    ("draft", "Reset to Draft"),
    ("cancel", "Cancel"),
    ("reconcile", "Reconcile"),
    ("unreconcile", "Unreconcile"),
    ("payment", "Create Payment"),
    ("reverse", "Reverse"),
    ("automatic_entry", "Create Automatic Entry"),
    ("resequence", "Resequence"),
    ("secure", "Secure Entries"),
    ("invoice", "Create Invoice or Vendor Bill"),
    ("valuation", "Create or Adjust Stock Value"),
)
