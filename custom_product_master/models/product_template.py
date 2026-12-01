# -*- coding: utf-8 -*-
from odoo import models, fields


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    brand_name = fields.Char(
        string='Brand / Make',
        index=True,
        help='Product Brand or Category from Item Master (e.g., PCPL, Sefar, Gopal, ALPPPP, Bulk, etc.)',
    )
    l10n_in_hsn_description = fields.Char(
        string='HSN Description',
        help='HSN / SAC description from Item Master',
    )
    gst_type_of_supply = fields.Selection(
        [
            ('goods', 'Goods'),
            ('services', 'Services'),
            ('capital_goods', 'Capital Goods'),
        ],
        string='GST Supply Type',
        default='goods',
        help='GST classification: Goods, Services, or Capital Goods',
    )
    item_group = fields.Char(
        string='Primary Group',
        index=True,
        help='Master item group from Tally / ERP (e.g., Finished Goods, Raw Material, Packing Material)',
    )
    item_sub_group = fields.Char(
        string='Sub-Group',
        index=True,
        help='Master item sub-group from Tally / ERP',
    )
    item_sub_group2 = fields.Char(
        string='Sub-Group 2',
        index=True,
        help='Master item secondary sub-group from Tally / ERP',
    )
    tally_guid = fields.Char(
        string='Tally GUID',
        copy=False,
        index=True,
        help='Tally Master GUID for reference and cross-system sync',
    )
