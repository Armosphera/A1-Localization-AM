{
    "name": "Armenia - Accounting and Tax AI",
    "version": "0.9.0",
    "category": "Accounting/Localizations",
    "summary": "Armenian accounting and tax copilot facade with multi-provider RAG.",
    "depends": [
        "l10n_am",
        "mail",
    ],
    "data": [
        "security/ir.model.access.csv",
        "data/ai_sources.xml",
        "data/ai_source_approval_packets.xml",
        "data/ai_source_recommended_approval_refresh.xml",
        "data/ai_backends.xml",
        "data/ai_provider_policies.xml",
        "views/ai_source_views.xml",
    ],
    "author": "Samvel Stepanyan / Armosphera",
    "license": "LGPL-3",
    "installable": True,
    "application": False,
}
