{
    'name': 'A1 Legacy Bridge Staging',
    'summary': 'Staging tables for MCP imports from legacy ERP/CRM.',
    'version': '19.0.1.1.0',
    'category': 'A1 Suite',
    'author': 'A1 Suite',
    'website': 'https://example.local/a1-suite',
    'license': 'LGPL-3',
    'depends': ['base', 'mail'],
    'data': [
        'security/ir.model.access.csv',
'views/staging_views.xml'
    ],
    'installable': True,
    'application': False,
}
