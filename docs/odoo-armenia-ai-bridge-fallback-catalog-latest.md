# Odoo Armenia AI Bridge/Fallback Catalog

Generated: `2026-07-04T18:19:21.955879+00:00`
Schema: `odoo_armenia_ai_bridge_fallback_catalog.v1`
Status: `pass`
AI backends: `10`
Unsafe seeded backends: `0`
Required source domains: `4` / `4`
Approval packets: `4`; metadata owner approved: `4`; unsafe packets: `0`
Code/test bridge evidence ready: `true`

## Official Odoo References

| Reference | Local implication |
| --- | --- |
| [Odoo 19 AI user documentation](https://www.odoo.com/documentation/19.0/applications/productivity/ai.html) | Use the paid Ask AI surface only through an approved bridge; the Armenia implementation keeps the default bridge advisory and read-only. |
| [Odoo 19 AI agents documentation](https://www.odoo.com/documentation/19.0/applications/productivity/ai/agents.html) | Mirror the agent/topics/sources/tools structure, but keep tools disabled until a separate execution approval exists. |
| [Odoo 19 AI API keys documentation](https://www.odoo.com/documentation/19.0/applications/productivity/ai/apikeys.html) | Credentials are policy-controlled; this catalog records no keys and does not activate provider credentials. |
| [Odoo 19 source install documentation](https://www.odoo.com/documentation/19.0/administration/on_premise/source.html) | Keep Community source and extra/custom add-ons separate so upstream and localization updates can be synchronized. |
| [Odoo 19 Community to Enterprise documentation](https://www.odoo.com/documentation/19.0/administration/on_premise/community_to_enterprise.html) | Enterprise capability is a licensed add-on path, not code vendored into the Community localization. |
| [Odoo 19 external JSON-2 API documentation](https://www.odoo.com/documentation/19.0/developer/reference/external_api.html) | Any remote bridge/API use remains plan and credential dependent, so the development default must fail closed. |

## Enterprise Bridge

- Requires lawful Odoo Enterprise/Odoo Online AI access: `true`.
- Requires proxy URL and credential storage policy: `true` / `true`.
- Proxy payload keeps tools disabled by default: `true`.
- Source scope: `l10n_am_ai`.

| Backend | Type | Role | Model | Network | Model calls | Approval |
| --- | --- | --- | --- | --- | --- | --- |
| `Odoo Enterprise AI agent` | `odoo_enterprise` | `enterprise_agent` | `odoo_enterprise_ai` | `false` | `false` | `pending` |

## Community RAG Fallback

- Required embedding model: `Metric-AI/armenian-text-embeddings-2-base`.
- Required generation model: `Tweeties/tweety-7b-armenian-v24a`.
- Requires source approval packets: `true`.

| Source | Domain | Type | Rank | Crawl | Index |
| --- | --- | --- | --- | --- | --- |
| `ARLIS official legal texts` | `arlis.am` | `law` | `10` | `false` | `false` |
| `Petekamutner tax authority guidance` | `petekamutner.am` | `tax_authority` | `20` | `false` | `false` |
| `Datalex court and practice references` | `datalex.am` | `court` | `30` | `false` | `false` |
| `Accountant.am commentary and examples` | `accountant.am` | `commentary` | `40` | `false` | `false` |

## Code Evidence

- Odoo Online provider class: `true`.
- Enterprise provider registered: `true`.
- Proxy tools disabled in code: `true`.
- Proxy source scope restricted: `true`.
- Test asserts tools disabled: `true`.
- Test asserts sources restricted: `true`.

## Safety

- Filesystem-only catalog over seeded XML, provider code, provider tests, and official reference URLs.
- Does not call Odoo AI, Hugging Face inference, local model servers, or external services.
- Does not read or store credentials, activate providers, approve sources, crawl, index, or create snippets.
- Does not create Odoo records, post journals, file submissions, or mutate accounting records.
