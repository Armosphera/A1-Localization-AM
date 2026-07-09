# MCP Discovery Specification Template — Legacy ERP Connector

> **Status:** Phase 0 deliverable for A1 Suite by Odoo initiative.
> **Date:** 2026-07-09
> **Owner:** Operator (filled on LAN probe) + Mavis (reviews)
> **Purpose:** Capture what we discover about the legacy ERP at `http://172.16.10.111/SPAYKACRM/main.aspx` so we can design the MCP adapter layer. **This document does NOT connect. It is a template the operator fills after a manual probe of the legacy ERP from the LAN.**

---

## 0. Why we need this

The user's A1 Suite brief (chat 2026-07-09) calls for a local MCP server (`a1-legacy-erp-mcp`) that integrates with the existing SPAYKACRM / legacy Armenian accounting system on the LAN. Mavis cannot reach `172.16.10.111` from this sandbox. The MCP must run **inside the LAN** on the operator's machine. Before designing adapters (Priority 1 API / Priority 2 DB / Priority 3 export / Priority 4 form scraping / Priority 5 browser), we need facts about what SPAYKACRM exposes.

**Fill out every numbered field.** If a field cannot be filled (e.g. no API key available), mark "unknown — blocking".

---

## 1. Network & authentication

| # | Question | Answer |
|---|---|---|
| 1.1 | Confirm the URL is reachable from the operator's machine (yes / no) | |
| 1.2 | Confirm response time on `GET /SPAYKACRM/main.aspx` (e.g. 850ms) | |
| 1.3 | Does the site require a login before showing any useful screen? | |
| 1.4 | Login form fields: username, password, captcha, OTP, certificate? | |
| 1.5 | Login URL: is it the same as `main.aspx` (POST), or a separate `/login.aspx`? | |
| 1.6 | After successful login: redirect to where? | |
| 1.7 | Session: cookie-based (ASP.NET_SessionId?) or token in header? | |
| 1.8 | Session lifetime (minutes / hours / days)? | |
| 1.9 | Idle timeout: does it kick you out after N minutes? | |
| 1.10 | Multi-factor: any 2FA prompt? SMS? hardware token? | |
| 1.11 | IP allowlist on the legacy ERP: does it restrict which IPs can connect? | |
| 1.12 | TLS / certificate: self-signed / valid / expired? | |

## 2. UI inspection (browser-based)

| # | Question | Answer |
|---|---|---|
| 2.1 | Visible menu items on the left / top after login (list them) | |
| 2.2 | Top-level modules: Partners / Products / Sales / Purchase / Stock / Invoices / Reports / Settings / Admin? | |
| 2.3 | Default landing screen after login: dashboard / list / form? | |
| 2.4 | Language of UI: Armenian / Russian / English / mixed? | |
| 2.5 | Date format used: DD.MM.YYYY / MM/DD/YYYY / YYYY-MM-DD? | |
| 2.6 | Number format: 1,234.56 / 1 234,56 / 1.234,56? | |
| 2.7 | Are there breadcrumbs on screens? Are URL params used for navigation? | |
| 2.8 | Is there an export button on any list screen? What formats? | |
| 2.9 | Is there a search/filter form? What fields? | |
| 2.10 | Can you right-click and "View Source" on every screen? Are there `__VIEWSTATE` / `__EVENTVALIDATION` hidden fields? | |
| 2.11 | ASP.NET WebForms version: do `ViewState` payloads look small (<5KB) or huge (>50KB)? | |
| 2.12 | Does the browser DevTools Network tab show any AJAX calls? What URLs? | |

## 3. Export capabilities (highest priority — usually viable)

| # | Question | Answer |
|---|---|---|
| 3.1 | List screens: is there an "Export to Excel" / "Export to CSV" / "Export to XML" button? | |
| 3.2 | If yes, what formats and what columns are exported? | |
| 3.3 | Is the export an HTTP download, an email, or does it open in a new tab? | |
| 3.4 | Can you export filtered subsets (by date range, partner, product)? | |
| 3.5 | What date periods can you export: open / current month / current year / custom range? | |
| 3.6 | Are closed periods (locked months) still exportable? | |
| 3.7 | Approximate maximum rows exportable without timeout: 100 / 1000 / 10000 / 100000? | |
| 3.8 | Does the export include line-level detail or summary only? | |
| 3.9 | Is there a "Journal entries" / "Account ledger" export specifically? | |
| 3.10 | Are there export schemas / column dictionaries documented anywhere? | |

## 4. API surface

| # | Question | Answer |
|---|---|---|
| 4.1 | Is there a REST or SOAP endpoint exposed anywhere (e.g. `/api/`, `/service.asmx`)? | |
| 4.2 | Swagger / OpenAPI / WSDL discovered anywhere? URL? | |
| 4.3 | Does any screen have AJAX calls that look API-shaped (JSON request/response)? | |
| 4.4 | Is there a documented integration guide / partner API docs? | |
| 4.5 | Are there any webhooks / callbacks? | |

## 5. Database access (lowest priority — needs vendor blessing)

| # | Question | Answer |
|---|---|---|
| 5.1 | Do you know which database engine SPAYKACRM uses (MS SQL / PostgreSQL / MySQL / proprietary)? | |
| 5.2 | Is there a read-only database user available for integration purposes? | |
| 5.3 | Connection string / host / port / database name (without credentials)? | |
| 5.4 | Are there any views or stored procedures already designed for external read? | |
| 5.5 | Does the vendor explicitly allow direct DB access in their license terms? | |

## 6. Financial data shape

| # | Question | Answer |
|---|---|---|
| 6.1 | Is there a "Chart of Accounts" screen? What does the code structure look like (e.g. 1-digit class / 2-digit group / 3-digit account)? | |
| 6.2 | Is there a "Partners" / "Counterparties" screen? What fields are visible? | |
| 6.3 | Is there a "Products / Items / Inventory" screen? What fields? | |
| 6.4 | Is there a "Sales Orders / Invoices / Shipments" area? Multiple separate screens or one? | |
| 6.5 | Is there a "Stock balance" report? At what granularity (warehouse / lot / serial)? | |
| 6.6 | Are journal entries visible in the UI? With line-level detail? | |
| 6.7 | Is there a "Trial Balance" / "General Ledger" report built in? | |
| 6.8 | Currency handling: single AMD / multi-currency / by journal? | |
| 6.9 | Is there a "Tax" module with VAT rates configured? What are the visible rates? | |
| 6.10 | Is there a "Cost center" / "Department" / "Project" / "Business unit" dimension? | |

## 7. Operational constraints

| # | Question | Answer |
|---|---|---|
| 7.1 | Are there business hours where the ERP should not be queried? | |
| 7.2 | Is there a maintenance window (e.g. nightly backups 02:00–04:00)? | |
| 7.3 | How many concurrent users does the ERP support? | |
| 7.4 | Does the operator have admin rights, or only power-user / read-only? | |
| 7.5 | Who is the vendor contact for integration questions (Armenian Software / Armsoft / other)? | |
| 7.6 | What does the vendor say about third-party integrations? Any existing partner list? | |
| 7.7 | Is there a change-log screen (e.g. "Last modified records") that helps with delta sync? | |
| 7.8 | Is there a backup file we could analyze (e.g. nightly `.bak` / `.dump`) without touching the live ERP? | |

## 8. Security posture

| # | Question | Answer |
|---|---|---|
| 8.1 | Does the ERP allow password rotation via UI or only admin can reset? | |
| 8.2 | Is there audit logging of user actions? Who can see the log? | |
| 8.3 | Is there a "service account" / technical user concept, or only human users? | |
| 8.4 | Are failed-login attempts rate-limited / locked-out? | |
| 8.5 | Is there a session IP binding (logout if IP changes)? | |

## 9. Decision inputs for MCP design

After filling §1–§8, score these and use the highest-feasible path:

| Priority | Path | Feasibility (1-5) | Evidence |
|---|---|---|---|
| **P1 — official API** | REST/SOAP/Webhooks | ? | Based on §4 |
| **P2 — direct DB read** | Read-only DB user | ? | Based on §5 |
| **P3 — file export** | Scheduled Excel/XML/CSV export from ERP + file watcher on MCP side | ? | Based on §3 |
| **P4 — HTTP form scraping** | Authenticated session, GET/POST form pages, parse HTML | ? | Based on §1, §2 |
| **P5 — browser automation** | Headless Chromium via Playwright | ? | Last resort, based on §1, §2 |

**Design rule:** Pick the lowest-numbered priority that scores ≥3. Document the evidence in the row.

## 10. Recommended next deliverables (after probe)

Once §1–§8 are filled:
1. **MCP design doc**: which adapters to implement first, transport choice (stdio vs HTTP), auth flow
2. **Mock legacy ERP server**: Python or Node mock implementing the chosen adapter contract for tests
3. **Security model**: where the credential lives, audit log shape, rate limit policy, IP allowlist
4. **Pilot integration plan**: which 1–2 entities (partners? invoices?) do we extract first as proof

---

## 11. Operator attestation

```
I, __________________________, on date ____________,
probed the legacy ERP at http://172.16.10.111/SPAYKACRM/main.aspx
from IP _______________ using browser _______________
and have filled the fields above accurately.
No production data was exported; no destructive actions were taken.
No credentials were committed to git.

Signature: ____________________
```

---

## 12. What NOT to do during the probe

- **Do not** automate the probe. The first probe is **manual**, eyeball-only, with no scripts.
- **Do not** export production data and email it. All exports stay on the operator's machine.
- **Do not** install browser extensions on the operator's primary browser. Use a dedicated incognito session or a separate browser profile.
- **Do not** paste passwords, cookies, or session tokens into this document. Reference them by environment variable name only.
- **Do not** run the probe on production financial records without Samvel's explicit go-ahead.
- **Do not** try to write to the ERP. Read-only inspection only.

---

## 13. After probe completion

Save the filled document to `docs/mcp-discovery-legacy-erp-filled.md` and notify Mavis. The filled document becomes the input for MCP adapter design (separate workstream, not in v0.x).