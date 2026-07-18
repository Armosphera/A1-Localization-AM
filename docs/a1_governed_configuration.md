# A1 Governed Configuration

## Product decision

`a1_suite_configuration` is the safe Community-native configuration baseline
for A1 Suite. It is not a clone of Odoo Enterprise Studio and makes no generic
low-code parity claim. It covers the common production need to add multilingual
operational metadata without admitting arbitrary code, user-authored XML,
server actions, accounting mutations, or identity-model changes.

The module creates real stored Odoo `ir.model.fields` records. Values therefore
use the target model's existing access controls, record rules, search, export,
and reporting behavior. The schema is database-wide and may be activated only
by a platform configuration owner; field values are company-dependent.

## Admitted contract

| Surface | Admitted values |
|---|---|
| Target models | `res.partner`, `product.template`, `sale.order`, `purchase.order`, `stock.picking`, `mrp.production`, `project.task`, `maintenance.request`, `helpdesk.ticket`, `fsm.order` |
| Field types | Boolean, short text, long text, integer, decimal, date, datetime, and fixed choice |
| Languages | Required English, Armenian, and Russian labels; optional help text in all three languages |
| Technical names | Deterministic `x_a1_<profile>_<field>` names, bounded to PostgreSQL's identifier limit |
| Values | Stored and company-dependent; existing model ACLs and record rules continue to apply |
| Views | One fixed inherited form section generated from approved field names only |

Everything outside this allowlist fails closed. In particular, the module does
not admit relational, binary, HTML, computed, related, or required fields. It
does not accept Python expressions, `safe_eval`, server actions, automation
rules, user XML, model creation, menu creation, or access-rule creation.
`account.*`, payment, `res.users`, and `ir.*` targets are absent from the model
selection and rejected by the server contract.

## Approval lifecycle

```mermaid
flowchart LR
    D["Manager drafts profile revision"] --> V["Validate exact allowlist and field contract"]
    V --> S["Submit immutable content hash"]
    S --> O["Configuration owner approves or rejects"]
    O -->|approve| A["Create or update namespaced manual fields"]
    A --> W["Generate multilingual inherited form view"]
    W --> E["Append immutable audit event hash"]
    O -->|reject| R["Reopen as a new draft decision"]
```

The submitted hash covers profile identity, revision number, predecessor hash,
notes, every field definition, every choice code, order, label, and help text.
Only the owner group may approve, reject, retire, or reactivate. Internal state
transitions require a superuser-only context; a client-supplied context cannot
self-approve or assign managed field identities.

Approved revisions are immutable. A later change copies the previous
definition into a new revision and preserves each generated field identity.
Applied field types cannot change, and approved choice codes cannot be removed.
Retiring a profile disables its generated view but does not delete database
columns or existing values. Corrections therefore remain additive and
traceable.

## Security and operations

- `Configuration Manager` may draft and submit revisions.
- `Configuration Owner Approver` implies manager access and is the only role
  that may activate a revision.
- Configuration records are database-wide by design. Assign these groups only
  to A1 platform administrators, not ordinary per-company users.
- Metadata inspection and writes use narrowly scoped `sudo`; values on business
  records never bypass their model ACLs or record rules.
- Audit events are system-created and cannot be edited or deleted through ORM.
- Generated view architecture contains only a fixed `//sheet` insertion and
  approved technical field names.
- No action touches native Odoo accounting, payments, bank statements,
  valuation, or analytic entries.

Production uninstall is not a field-removal mechanism. Retire profiles first
and use a separately reviewed migration if physical column deletion is ever
required. Normal A1 updates preserve profile, revision, field, and audit
identities and are covered by clean-install and clone-upgrade gates.

## Verification

The addon test suite proves owner-only approval, context-spoof denial,
multilingual dynamic metadata, deterministic field naming, company-dependent
storage, submitted-revision and audit immutability, type-change refusal,
retire/reactivate behavior, and zero `account.move` changes. The default Odoo
install matrix includes the addon, and its Armenian and Russian catalogs cover
all identities from the exact Odoo 19 exporter.

Design references: [Odoo 19 ORM fields](https://www.odoo.com/documentation/19.0/developer/reference/backend/orm.html),
[Odoo 19 view architectures](https://www.odoo.com/documentation/19.0/developer/reference/user_interface/view_architectures.html),
and the reviewed [OCA server-ux 19.0 branch](https://github.com/OCA/server-ux/tree/19.0).
