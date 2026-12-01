# -*- coding: utf-8 -*-
{
    'name': 'Photokina - Product Master Import & Management',
    'version': '19.0.1.0.0',
    'category': 'Inventory/Products',
    'summary': 'Import and manage 1,685+ items from Item Master Excel with full category hierarchy, UoM, HSN, and GST taxes',
    'description': """
Photokina Product Master Import & Management
============================================

This module implements full product master import and management from Excel (Item master.xlsx):

- Automatically imports and updates 1,685+ items with name, code, category hierarchy, UoM, HSN, and GST taxes.
- Provides an interactive UI Wizard in Inventory > Products > Import Product Master.
- Automatically enables Lot/Batch tracking for all physical chemicals and raw materials.
    """,
    'author': 'Photokina Chemicals Pvt. Ltd.',
    'website': 'https://photokinachem.com',
    'depends': [
        'base',
        'product',
        'stock',
        'account',
        'l10n_in',
        'purchase',
    ],
    'data': [
        'security/ir.model.access.csv',
        'views/product_template_views.xml',
        'views/product_import_wizard_views.xml',
    ],
    'post_init_hook': 'post_init_hook',
    'installable': True,
    'application': False,
    'auto_install': False,
    'license': 'LGPL-3',
}
