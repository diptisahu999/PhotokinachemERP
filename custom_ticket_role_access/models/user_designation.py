# -*- coding: utf-8 -*-
from odoo import models, fields, api


DEFAULT_DESIGNATION_ROLE_MAP = {
    'DIR': 'director',
    'MGR': 'hod',
    'SUP': 'technician',
    'COORD': 'technician',
    'MIS': 'technician',
    'EXEC': 'user',
    'AST': 'user',
    'CO': 'user',
}

DEFAULT_DESIGNATION_NAME_MAP = {
    'director': 'director',
    'manager': 'hod',
    'hod': 'hod',
    'supervisor': 'technician',
    'co-ordinator': 'technician',
    'coordinator': 'technician',
    'mis': 'technician',
    'executive': 'user',
    'assistant': 'user',
    'computer operator': 'user',
}


class UserDesignation(models.Model):
    _inherit = 'user.designation'

    ticket_role = fields.Selection([
        ('user', 'Employee / Requester (Own Tasks Only)'),
        ('technician', 'Dept Member / Supervisor (Own + Unassigned Dept Tasks)'),
        ('hod', 'Department Head / HOD (All Dept Tasks)'),
        ('gm', 'General Manager (All Departments)'),
        ('director', 'Director / CEO (All Departments)'),
        ('manager', 'Task Delegation Administrator (Full Access)'),
    ], string='Task Delegation Role', default='user', required=True,
       help="Task Delegation security role automatically assigned to users with this login designation.")

    def _infer_default_ticket_role(self):
        self.ensure_one()
        code = (self.code or '').strip().upper()
        if code in DEFAULT_DESIGNATION_ROLE_MAP:
            return DEFAULT_DESIGNATION_ROLE_MAP[code]
        name = (self.name or '').strip().lower()
        return DEFAULT_DESIGNATION_NAME_MAP.get(name, 'user')

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        for rec, vals in zip(records, vals_list):
            if 'ticket_role' not in vals:
                inferred = rec._infer_default_ticket_role()
                if inferred != rec.ticket_role:
                    rec.ticket_role = inferred
        return records

    def write(self, vals):
        res = super().write(vals)
        if 'ticket_role' in vals and not self.env.context.get('skip_ticket_role_sync'):
            users = self.env['res.users'].sudo().search([
                ('designation_id', 'in', self.ids),
                ('share', '=', False),
            ])
            if users:
                users._sync_ticket_role_from_designation()
        return res

    @api.model
    def _seed_default_ticket_roles(self):
        icp = self.env['ir.config_parameter'].sudo()
        if icp.get_param('custom_ticket_monitoring.designation_roles_seeded_v1') == '1':
            return
        for desig in self.sudo().search([]):
            inferred = desig._infer_default_ticket_role()
            if inferred and desig.ticket_role != inferred:
                desig.with_context(skip_ticket_role_sync=True).write({'ticket_role': inferred})
        icp.set_param('custom_ticket_monitoring.designation_roles_seeded_v1', '1')


class UserSubDepartment(models.Model):
    _inherit = 'user.sub_department'

    ticket_department_ids = fields.Many2many(
        'ticket.department',
        'ticket_dept_sub_dept_rel',
        'sub_dept_id',
        'ticket_dept_id',
        string='Linked Task Departments',
    )
