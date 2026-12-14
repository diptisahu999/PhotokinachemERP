# -*- coding: utf-8 -*-
import re
from odoo import models, fields, api, _


class MrpBom(models.Model):
    _inherit = 'mrp.bom'

    currency_id = fields.Many2one(
        'res.currency',
        string='Currency',
        compute='_compute_currency_id',
        store=True,
        help='Company currency for cost display.',
    )

    total_bom_cost = fields.Float(
        string='Total BoM Cost',
        digits='Product Price',
        compute='_compute_bom_cost_summary',
        store=True,
        help='Total cost of all components in this BoM batch.',
    )

    unit_cost = fields.Float(
        string='Cost per Unit',
        digits='Product Price',
        compute='_compute_bom_cost_summary',
        store=True,
        help='Manufacturing cost per finished unit (Total BoM Cost / BoM Quantity).',
    )

    total_operation_duration = fields.Float(
        string='Total Process Duration (min)',
        compute='_compute_total_operation_duration',
        store=True,
        help='Sum of manual durations (in minutes) across all process operations in this BoM.',
    )

    photo_before = fields.Image(
        string='Before Photo',
        max_width=1920,
        max_height=1920,
        help='Reference photograph before manufacturing/mixing.',
    )

    photo_after = fields.Image(
        string='After Photo',
        max_width=1920,
        max_height=1920,
        help='Reference photograph after manufacturing/mixing.',
    )

    @api.depends('operation_ids.time_cycle_manual', 'operation_ids.time_cycle')
    def _compute_total_operation_duration(self):
        for bom in self:
            bom.total_operation_duration = sum(
                op.time_cycle_manual if op.time_mode == 'manual' else op.time_cycle
                for op in bom.operation_ids
            )

    def action_sync_operation_rm_and_sequence(self):
        """Number operation sequences 1, 2, 3... and auto-link matching RM components to operations."""
        for bom in self:
            ops = bom.operation_ids.sorted(key=lambda o: (o.sequence, o.id))
            for idx, op in enumerate(ops, start=1):
                if op.sequence != idx:
                    op.sequence = idx
            unlinked_lines = bom.bom_line_ids.filtered(lambda l: not l.operation_id and l.product_id)
            for line in unlinked_lines:
                code = (line.product_id.default_code or '').strip()
                name = (line.product_id.name or '').strip()
                matched_op = False
                if code:
                    code_re = re.compile(r'(?<![A-Za-z0-9])' + re.escape(code) + r'(?![A-Za-z0-9])', re.IGNORECASE)
                    matched_op = ops.filtered(lambda o: code_re.search(o.name or ''))[:1]
                if not matched_op and name:
                    matched_op = ops.filtered(lambda o: name.lower() in (o.name or '').lower())[:1]
                if matched_op:
                    line.operation_id = matched_op.id
        return True

    @api.depends('company_id')
    def _compute_currency_id(self):
        for bom in self:
            bom.currency_id = bom.company_id.currency_id or self.env.company.currency_id

    @api.depends('bom_line_ids.total_cost', 'product_qty')
    def _compute_bom_cost_summary(self):
        for bom in self:
            total = sum(bom.bom_line_ids.mapped('total_cost'))
            bom.total_bom_cost = total
            qty = bom.product_qty or 1.0
            bom.unit_cost = (total / qty) if qty > 0 else total

    def action_recompute_bom_costs(self):
        """Force recomputation of component unit costs from latest product standard price/vendor prices."""
        for bom in self:
            bom.bom_line_ids._compute_cost()
            bom.bom_line_ids._compute_total_cost()
            bom._compute_bom_cost_summary()

    def web_read(self, specification):
        """Ensure BoM component product_id displays only its Internal Reference code."""
        bom_lines_spec = specification.get('bom_line_ids')
        if isinstance(bom_lines_spec, dict):
            line_fields = bom_lines_spec.get('fields')
            if isinstance(line_fields, dict) and isinstance(line_fields.get('product_id'), dict):
                specification = dict(specification)
                bom_lines_spec = dict(bom_lines_spec)
                line_fields = dict(line_fields)
                prod_spec = dict(line_fields['product_id'])
                raw_ctx = prod_spec.get('context')
                if raw_ctx is None or isinstance(raw_ctx, dict):
                    ctx = dict(raw_ctx or {})
                    ctx['bom_code_only'] = True
                    prod_spec['context'] = ctx
                line_fields['product_id'] = prod_spec
                bom_lines_spec['fields'] = line_fields
                specification['bom_line_ids'] = bom_lines_spec
        return super().web_read(specification)


class MrpBomLine(models.Model):
    _inherit = 'mrp.bom.line'

    product_code = fields.Char(
        string='Internal Reference',
        related='product_id.default_code',
        store=True,
        readonly=True,
        help='Internal Reference code of the component (e.g., RM0905).',
    )

    product_name = fields.Char(
        string='Name',
        compute='_compute_product_name',
        store=True,
        help='Product name for packing/other components; hidden for raw materials.',
    )

    @api.depends('product_id', 'product_id.name', 'product_id.default_code', 'product_id.categ_id')
    def _compute_product_name(self):
        for line in self:
            if not line.product_id or line.product_id._is_bom_hidden_name_product():
                line.product_name = False
            else:
                line.product_name = line.product_id.name

    currency_id = fields.Many2one(
        'res.currency',
        string='Currency',
        related='bom_id.currency_id',
        store=True,
        readonly=True,
    )

    cost = fields.Float(
        string='Cost',
        digits='Product Price',
        compute='_compute_cost',
        store=True,
        readonly=False,
        help='Unit cost of the component in company currency. Defaults to standard price/cost or vendor price.',
    )

    total_cost = fields.Float(
        string='Total Cost',
        digits='Product Price',
        compute='_compute_total_cost',
        store=True,
        help='Total line cost = Quantity * Unit Cost.',
    )

    @api.depends('product_id', 'product_uom_id', 'bom_id.company_id')
    def _compute_cost(self):
        stock_move_obj = self.env['stock.move']
        for line in self:
            if line.product_id:
                company = line.bom_id.company_id or self.env.company
                line.cost = stock_move_obj._get_move_component_price(
                    line.product_id,
                    product_uom=line.product_uom_id,
                    company=company,
                    date=fields.Date.today()
                )
            else:
                line.cost = 0.0

    @api.depends('product_qty', 'cost')
    def _compute_total_cost(self):
        for line in self:
            line.total_cost = (line.product_qty or 0.0) * (line.cost or 0.0)


class MrpRoutingWorkcenter(models.Model):
    _inherit = 'mrp.routing.workcenter'

    step_number = fields.Integer(
        string='Step #',
        compute='_compute_step_number',
        help='1-based sequential order of this step in the Bill of Materials.',
    )
    rpm = fields.Integer(
        string='RPM',
        default=0,
        tracking=True,
        help='Target agitator / mixer RPM for this step.',
    )
    temperature = fields.Float(
        string='Temp (°C)',
        default=0.0,
        tracking=True,
        help='Target process temperature (°C) for this step.',
    )
    bom_line_ids = fields.One2many(
        'mrp.bom.line',
        'operation_id',
        string='Linked RM Components',
        help='Raw material components added or consumed during this step.',
    )
    rm_component_summary = fields.Char(
        string='RM Code / Desired Qty',
        compute='_compute_rm_component_summary',
        help='Summary of linked Raw Materials and their desired batch quantities.',
    )
    step_instruction = fields.Text(
        string='Step Instructions',
        tracking=True,
        help='Step-level mixing / processing instructions linked to this operation and RM.',
    )

    @api.depends('sequence', 'bom_id.operation_ids', 'bom_id.operation_ids.sequence')
    def _compute_step_number(self):
        for op in self:
            if not op.bom_id:
                op.step_number = 1
                continue
            ordered = op.bom_id.operation_ids.sorted(
                key=lambda o: (o.sequence, o.id if isinstance(o.id, int) else 999999999)
            )
            step_map = {o.id: idx for idx, o in enumerate(ordered, start=1)}
            op.step_number = step_map.get(op.id, len(ordered))

    @api.depends('bom_line_ids', 'bom_line_ids.product_id', 'bom_line_ids.product_qty', 'bom_line_ids.product_uom_id')
    def _compute_rm_component_summary(self):
        for op in self:
            parts = []
            for line in op.bom_line_ids:
                if not line.product_id:
                    continue
                code = line.product_id.default_code or line.product_id.name
                uom_name = line.product_uom_id.name if line.product_uom_id else ''
                parts.append(f"{code} ({line.product_qty:g} {uom_name})".strip())
            op.rm_component_summary = ', '.join(parts) if parts else ''

    @api.onchange('time_cycle_manual')
    def _onchange_time_cycle_manual(self):
        for op in self:
            if op.time_mode != 'manual':
                op.time_mode = 'manual'

    def action_open_operation_record(self):
        """Open this operation step in a modal form to edit linked RM components and instructions."""
        self.ensure_one()
        return {
            'name': _('Process Step Details'),
            'type': 'ir.actions.act_window',
            'res_model': 'mrp.routing.workcenter',
            'view_mode': 'form',
            'res_id': self.id,
            'target': 'new',
            'context': {'bom_id_invisible': True, 'default_bom_id': self.bom_id.id},
        }
