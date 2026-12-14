# -*- coding: utf-8 -*-
from odoo import models, fields, api


class MrpProduction(models.Model):
    _inherit = 'mrp.production'

    currency_id = fields.Many2one(
        'res.currency',
        string='Currency',
        compute='_compute_currency_id',
        help='Company currency for manufacturing order costs.',
    )

    total_component_cost = fields.Monetary(
        string='Total Overall Price',
        compute='_compute_total_component_cost',
        currency_field='currency_id',
        store=True,
        help='Total overall price / cost of components in this manufacturing order.',
    )

    photo_before = fields.Image(
        string='Before Photo',
        max_width=1920,
        max_height=1920,
        help='Photograph captured before batch production.',
    )

    photo_after = fields.Image(
        string='After Photo',
        max_width=1920,
        max_height=1920,
        help='Photograph captured after batch production.',
    )

    bom_photo_before = fields.Image(
        string='BoM Reference (Before)',
        related='bom_id.photo_before',
        readonly=True,
    )

    bom_photo_after = fields.Image(
        string='BoM Reference (After)',
        related='bom_id.photo_after',
        readonly=True,
    )

    @api.depends('company_id')
    def _compute_currency_id(self):
        for order in self:
            order.currency_id = order.company_id.currency_id or self.env.company.currency_id

    @api.depends('move_raw_ids.total_price', 'move_raw_ids.state')
    def _compute_total_component_cost(self):
        for order in self:
            order.total_component_cost = sum(
                m.total_price for m in order.move_raw_ids if m.state != 'cancel'
            )

    def _get_move_raw_values(self, product, product_uom_qty, product_uom, operation_id=False, bom_line=False):
        vals = super()._get_move_raw_values(
            product, product_uom_qty, product_uom, operation_id, bom_line
        )
        company = self.company_id or self.env.company
        date = self.date_start or fields.Date.today()
        price = self.env['stock.move']._get_move_component_price(product, product_uom, company, date=date)
        vals['unit_price'] = price
        return vals

    def action_recompute_component_prices(self):
        """Recompute unit prices and total costs of components based on vendor price, currency conversion, and latest rates."""
        for order in self:
            company = order.company_id or self.env.company
            date = order.date_start or fields.Date.today()
            for move in order.move_raw_ids:
                if move.product_id:
                    move.unit_price = self.env['stock.move']._get_move_component_price(
                        move.product_id, move.product_uom, company, date=date
                    )
                    qty = move.quantity if (order.state == 'done' and move.quantity) else move.product_uom_qty
                    move.total_price = (move.unit_price or 0.0) * (qty or 0.0)
            order._compute_total_component_cost()


class MrpWorkorder(models.Model):
    _inherit = 'mrp.workorder'

    step_number = fields.Integer(
        string='Step #',
        compute='_compute_step_number',
        help='1-based sequential order of this step in the Manufacturing Order.',
    )
    rpm = fields.Integer(
        string='Target RPM',
        compute='_compute_process_params',
        store=True,
        readonly=False,
        help='Target RPM copied from the BoM operation step.',
    )
    actual_rpm = fields.Integer(
        string='Actual RPM',
        default=0,
        help='Actual RPM observed/recorded during batch execution.',
    )
    temperature = fields.Float(
        string='Target Temp (°C)',
        compute='_compute_process_params',
        store=True,
        readonly=False,
        help='Target temperature (°C) copied from the BoM operation step.',
    )
    actual_temperature = fields.Float(
        string='Actual Temp (°C)',
        default=0.0,
        help='Actual temperature (°C) observed/recorded during batch execution.',
    )
    step_instruction = fields.Text(
        string='Instructions',
        compute='_compute_process_params',
        store=True,
        readonly=False,
        help='Step-level mixing / process instructions copied from the BoM operation.',
    )
    rm_component_summary = fields.Char(
        string='RM Code / Qty',
        compute='_compute_rm_component_summary',
        help='Raw materials and quantities to consume at this step.',
    )

    @api.depends('sequence', 'production_id.workorder_ids', 'production_id.workorder_ids.sequence')
    def _compute_step_number(self):
        for wo in self:
            if not wo.production_id:
                wo.step_number = 1
                continue
            ordered = wo.production_id.workorder_ids.sorted(
                key=lambda w: (w.sequence, w.id if isinstance(w.id, int) else 999999999)
            )
            step_map = {w.id: idx for idx, w in enumerate(ordered, start=1)}
            wo.step_number = step_map.get(wo.id, len(ordered))

    @api.depends('operation_id', 'operation_id.rpm', 'operation_id.temperature', 'operation_id.step_instruction')
    def _compute_process_params(self):
        for wo in self:
            if wo.operation_id:
                if not wo.rpm:
                    wo.rpm = wo.operation_id.rpm
                if not wo.temperature:
                    wo.temperature = wo.operation_id.temperature
                if not wo.step_instruction:
                    wo.step_instruction = wo.operation_id.step_instruction

    @api.depends('move_raw_ids', 'move_raw_ids.product_id', 'move_raw_ids.product_uom_qty', 'move_raw_ids.product_uom', 'operation_id.rm_component_summary')
    def _compute_rm_component_summary(self):
        for wo in self:
            parts = []
            for move in wo.move_raw_ids.filtered(lambda m: m.state != 'cancel' and m.product_id):
                code = move.product_id.default_code or move.product_id.name
                uom_name = move.product_uom.name if move.product_uom else ''
                parts.append(f"{code} ({move.product_uom_qty:g} {uom_name})".strip())
            wo.rm_component_summary = ', '.join(parts) if parts else (wo.operation_id.rm_component_summary or '')
