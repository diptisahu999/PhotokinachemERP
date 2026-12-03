# -*- coding: utf-8 -*-
from odoo import models, fields, api


class TicketCategory(models.Model):
    _name = 'ticket.category'
    _description = 'Ticket Issue Category'
    _order = 'department_id, sequence, name'

    name = fields.Char(string='Category / Issue Type', required=True, translate=True)
    department_id = fields.Many2one('ticket.department', string='Department', required=False, ondelete='cascade')
    sequence = fields.Integer(string='Sequence', default=10)
    default_priority = fields.Selection([
        ('0', '0 stars — None'),
        ('1', '1 star — Low'),
        ('2', '2 stars — Normal'),
        ('3', '3 stars — High'),
    ], string='Default Priority', default='1')
    default_owner_id = fields.Many2one('res.users', string='Default Owner / SPOC')
    description = fields.Text(string='Description / Guidance')
    active = fields.Boolean(string='Active', default=True)

    @api.model
    def name_create(self, name):
        """Allow inline quick-create by text while avoiding duplicate categories in the same department."""
        clean_name = (name or '').strip()
        dept_id = self.env.context.get('default_department_id') or False
        domain = [('name', '=ilike', clean_name)]
        if dept_id:
            domain.append(('department_id', '=', dept_id))
        else:
            domain.append(('department_id', '=', False))
        existing = self.search(domain, limit=1)
        if existing:
            return existing.id, existing.display_name
        vals = {
            'name': clean_name,
            'department_id': dept_id,
            'default_priority': False,
        }
        record = self.create(vals)
        return record.id, record.display_name
