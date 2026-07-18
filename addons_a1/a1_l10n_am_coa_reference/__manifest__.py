{
    'name': 'A1 Armenia Official COA Reference',
    'summary': 'Reference Armenian chart of accounts and source-system mappings.',
    'version': '19.0.1.3.0',
    'category': 'A1 Suite',
    'author': 'A1 Suite',
    'website': 'https://example.local/a1-suite',
    'license': 'LGPL-3',
    'depends': ['base', 'mail', 'a1_l10n_am'],
    'data': [
        'security/ir.model.access.csv',
        'data/coa_source.xml',
        'data/a1.coa.account.csv',
        'views/coa_views.xml',
    ],
    'installable': True,
    'application': False,
}
