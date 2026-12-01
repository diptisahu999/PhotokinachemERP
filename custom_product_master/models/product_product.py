# -*- coding: utf-8 -*-
from odoo import models, fields


class ProductProduct(models.Model):
    _inherit = 'product.product'

    brand_name = fields.Char(
        related='product_tmpl_id.brand_name',
        string='Brand / Make',
        store=True,
        readonly=False,
    )
    l10n_in_hsn_description = fields.Char(
        related='product_tmpl_id.l10n_in_hsn_description',
        string='HSN Description',
        store=True,
        readonly=False,
    )
    gst_type_of_supply = fields.Selection(
        related='product_tmpl_id.gst_type_of_supply',
        string='GST Supply Type',
        store=True,
        readonly=False,
    )
    item_group = fields.Char(
        related='product_tmpl_id.item_group',
        string='Primary Group',
        store=True,
        readonly=False,
    )
    item_sub_group = fields.Char(
        related='product_tmpl_id.item_sub_group',
        string='Sub-Group',
        store=True,
        readonly=False,
    )
    item_sub_group2 = fields.Char(
        related='product_tmpl_id.item_sub_group2',
        string='Sub-Group 2',
        store=True,
        readonly=False,
    )
    tally_guid = fields.Char(
        related='product_tmpl_id.tally_guid',
        string='Tally GUID',
        store=True,
        readonly=False,
    )
