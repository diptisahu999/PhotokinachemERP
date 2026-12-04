# -*- coding: utf-8 -*-
from odoo import models, fields, api


class TicketDepartment(models.Model):
    _inherit = 'ticket.department'

    sub_department_ids = fields.Many2many(
        'user.sub_department',
        'ticket_dept_sub_dept_rel',
        'ticket_dept_id',
        'sub_dept_id',
        string='Linked Login Sub-Departments',
        help="Users whose login Sub-Department matches any of these automatically belong to this department for Task Delegation visibility and routing.",
    )

    def write(self, vals):
        res = super().write(vals)
        if 'sub_department_ids' in vals and not self.env.context.get('skip_ticket_dept_sync'):
            sub_dept_ids = self.mapped('sub_department_ids').ids
            if sub_dept_ids:
                users = self.env['res.users'].sudo().search([
                    ('sub_department_id', 'in', sub_dept_ids),
                    ('share', '=', False),
                ])
                if users:
                    users._sync_ticket_department_membership()
        return res

    @api.model
    def _seed_default_sub_department_mappings(self):
        icp = self.env['ir.config_parameter'].sudo()
        if icp.get_param('custom_ticket_monitoring.dept_subdept_seeded_v1') == '1':
            return
        code_map = {
            'SALE': ['SALE', 'SALE-C', 'SALE-N', 'SALE-W'],
            'PROD': ['PROD', 'PACK'],
            'QC': ['LAB'],
            'PURCH': ['PURCH'],
            'INV': ['INV'],
            'LOG': ['DISP'],
            'FIN': ['ACC'],
            'HR': ['HR'],
            'MAINT': ['MAINT'],
            'IT': ['IT'],
            'RND': ['RND'],
            'MGMT': ['MGMT', 'BMP'],
            'MIS': ['MIS'],
        }
        SubDept = self.env['user.sub_department'].sudo()
        for dept in self.sudo().search([]):
            if dept.sub_department_ids:
                continue
            dept_code = (dept.code or '').strip().upper()
            target_codes = code_map.get(dept_code, [dept_code] if dept_code else [])
            if target_codes:
                sub_depts = SubDept.search([('code', 'in', target_codes)])
                if sub_depts:
                    dept.with_context(skip_ticket_dept_sync=True).write({
                        'sub_department_ids': [(6, 0, sub_depts.ids)],
                    })
        icp.set_param('custom_ticket_monitoring.dept_subdept_seeded_v1', '1')
