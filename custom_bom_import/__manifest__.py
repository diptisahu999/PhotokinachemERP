# -*- coding: utf-8 -*-
{
    'name': 'Photokina - BOM Import & Recipe Management',
    'version': '19.0.1.0.0',
    'category': 'Manufacturing/Manufacturing',
    'summary': 'Import and manage 209+ Bills of Materials (BoMs) from BOM Report Excel with bulk and packaging recipes',
    'description': """
Photokina BOM Import & Recipe Management
========================================

This module provides automated and on-demand import of Bills of Materials (BoMs) from Excel (BOM REPORT251126.xlsx):

- Automatically maps and builds recipes for both Bulk Chemical items (e.g. 2,000 kg batches) and Packaged Finished Goods (e.g. 98 Nos, 50 Nos, 25 Nos).
- Automatically parses quantities, UoMs (kg, Units, L, m, m², Set), and resolves product references.
- Provides an interactive UI Wizard in Manufacturing > Products > Import BOM Master to re-import or update recipes at any time.
    """,
    'author': 'Photokina Chemicals Pvt. Ltd.',
    'website': 'https://photokinachem.com',
    'depends': [
        'base',
        'product',
        'stock',
        'mrp',
        'custom_product_master',
    ],
    'data': [
        'security/ir.model.access.csv',
        'views/bom_import_wizard_views.xml',
    ],
    'post_init_hook': 'post_init_hook',
    'installable': True,
    'application': False,
    'auto_install': False,
    'license': 'LGPL-3',
}
