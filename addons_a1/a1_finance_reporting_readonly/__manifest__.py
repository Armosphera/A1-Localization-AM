{
    'name': 'A1 Read-Only Finance Reporting',
    'summary': 'Read-only reporting ledger and finance analysis views.',
    'version': '19.0.1.1.1',
    'category': 'A1 Suite',
    'author': 'A1 Suite',
    'website': 'https://example.local/a1-suite',
    'license': 'LGPL-3',
    'depends': ['base', 'mail', 'a1_armsoft_import', 'a1_l10n_am_coa_reference'],
    'data': [
        'security/ir.model.access.csv',
'views/reporting_views.xml'
    ],
    'installable': True,
    'application': False,
}
