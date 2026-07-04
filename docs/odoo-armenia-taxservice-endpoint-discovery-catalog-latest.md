# Odoo Armenia Tax Service Endpoint Discovery Catalog

Generated: `2026-07-04T11:44:26.076495+00:00`
Schema: `odoo_armenia_taxservice_endpoint_discovery_catalog.v1`
Catalog status: `pass`
Integration status: `metadata_ready_live_taxservice_calls_blocked`

## Summary

- Required endpoints reachable: `3` / `3`
- All endpoints reachable: `3` / `6`
- DNS errors: `2`
- HTTP errors: `1`
- Portal root reachable: `true`
- User guide PDF reachable: `true`
- invoiceService WSDL reachable/parsed: `true` / `true`
- WSDL operations: `40`
- Response bodies stored: `0`
- SOAP requests sent: `0`

## Endpoint Matrix

| Endpoint | Kind | Required | Method | Status | Error | Metadata |
| --- | --- | --- | --- | ---: | --- | --- |
| `e_invoice_portal_root` | `portal` | `true` | `GET` | `200` | `` | Հարկային հաշիվների էլեկտրոնային եղանակով դուրս գրման համակարգ: Ծրագրի բեռնում |
| `e_invoice_legacy_invoice_homepage` | `portal_alias` | `false` | `GET` | `404` | `http_error` | Apache Tomcat/8.0.15 - Error report |
| `e_invoice_user_guide_pdf` | `user_guide_pdf` | `true` | `HEAD` | `200` | `` | application/pdf |
| `ews_invoice_service_wsdl` | `soap_wsdl` | `true` | `GET` | `200` | `` | services=11, operations=40, hosts=ews.taxservice.am |
| `taxservice_root_domain` | `root_domain_probe` | `false` | `HEAD` | `0` | `url_error` | `n/a` |
| `taxservice_www_root_domain` | `root_domain_probe` | `false` | `HEAD` | `0` | `url_error` | `n/a` |

## WSDL Metadata

- Parse OK: `true`
- Target namespace: `http://www.taxservice.am/tp3/invoice/definitions`
- Services: `AccDocSubmissionService, AccountingDocumentService, BatchService, BookDeclService, BookDeclSubmissionService, EBookService, EBookUtilsService, InvoiceService, InvoiceSubmissionService, LoginService, SignService`
- SOAP hosts: `ews.taxservice.am`
- Operation count: `40`

## Gates

| Gate | Status |
| --- | --- |
| `all_endpoint_metadata_attempted` | `pass` |
| `required_review_endpoints_reachable` | `pass` |
| `portal_root_reachable` | `pass` |
| `user_guide_pdf_reachable` | `pass` |
| `invoice_wsdl_reachable` | `pass` |
| `invoice_wsdl_metadata_parsed` | `pass` |
| `bare_taxservice_domain_recorded_as_review_item` | `pass` |
| `no_taxservice_auth_or_submission` | `pass` |
| `no_response_bodies_stored` | `pass` |
| `no_odoo_or_accounting_mutation` | `pass` |

## Safety

- Fetches public endpoint metadata only using HEAD or bounded GET.
- Parses WSDL metadata but does not store the WSDL body or invoke SOAP operations.
- Does not log in, read/store credentials, sign/submit/poll/cancel e-invoices, mutate Odoo/accounting records, post journals, or file returns.
