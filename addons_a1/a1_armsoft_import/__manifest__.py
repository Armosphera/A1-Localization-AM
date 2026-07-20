{
    'name': 'A1 Armsoft Import-Only Finance',
    'summary': 'Daily journal import pipeline from Armenian accounting systems.',
    'version': '19.0.1.3.0',
    'category': 'A1 Suite',
    'author': 'A1 Suite',
    'website': 'https://example.local/a1-suite',
    'license': 'LGPL-3',
    'depends': ['base', 'mail', 'a1_l10n_am_coa_reference'],
    'data': [
        'security/ir.model.access.csv',
        'wizards/import_wizard_views.xml',
        'views/import_views.xml'
    ],
    'installable': True,
    'application': False,
}
