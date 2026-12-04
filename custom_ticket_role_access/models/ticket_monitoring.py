# -*- coding: utf-8 -*-
import logging
from odoo import models, fields, api

_logger = logging.getLogger(__name__)


class TicketMonitoring(models.Model):
    _inherit = 'ticket.monitoring'

    @api.model
    def _default_origin_department_id(self):
        dept_ids = self.env.user._get_ticket_department_ids()
        return dept_ids[0] if dept_ids else False

    origin_department_id = fields.Many2one(
        default=lambda self: self._default_origin_department_id(),
    )

    def _get_department_owner_ids(self, dept):
        """Return active internal user IDs belonging to the given ticket.department."""
        if not dept:
            return []
        dept = dept.sudo()
        Users = self.env['res.users'].sudo()
        users = (dept.member_ids | dept.hod_id).filtered(lambda u: u.active and not u.share)
        if dept.sub_department_ids:
            users |= Users.search([
                ('sub_department_id', 'in', dept.sub_department_ids.ids),
                ('share', '=', False),
                ('active', '=', True),
            ])
        if (dept.code or '').strip().upper() == 'MIS':
            users |= Users.search([
                ('designation_id.code', '=', 'MIS'),
                ('share', '=', False),
                ('active', '=', True),
            ])
        return users.ids

    @api.onchange('category_id')
    def _onchange_category_id(self):
        if self.category_id:
            if self.category_id.default_priority:
                self.priority = self.category_id.default_priority
            if self.category_id.default_owner_id:
                if not self.assigned_department_id or self.category_id.default_owner_id.id in self._get_department_owner_ids(self.assigned_department_id):
                    self.owner_id = self.category_id.default_owner_id

    @api.onchange('assigned_department_id')
    def _onchange_assigned_department_id(self):
        if self.assigned_department_id:
            allowed_ids = self._get_department_owner_ids(self.assigned_department_id)
            if self.owner_id and self.owner_id.id not in allowed_ids:
                self.owner_id = False
            if not self.owner_id and self.assigned_department_id.hod_id:
                self.owner_id = self.assigned_department_id.hod_id
            if self.category_id and self.category_id.department_id != self.assigned_department_id:
                self.category_id = False
        else:
            self.category_id = False

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get('origin_department_id'):
                default_dept = self._default_origin_department_id()
                if default_dept:
                    vals['origin_department_id'] = default_dept
        return super().create(vals_list)

    @api.model
    def _ensure_role_based_record_rules(self):
        group_system = self.env.ref('base.group_system', raise_if_not_found=False)
        group_gm = self.env.ref('custom_ticket_monitoring.group_ticket_gm', raise_if_not_found=False)
        group_director = self.env.ref('custom_ticket_monitoring.group_ticket_director', raise_if_not_found=False)
        group_manager = self.env.ref('custom_ticket_monitoring.group_ticket_manager', raise_if_not_found=False)
        all_group_ids = [g.id for g in (group_gm, group_director, group_manager, group_system) if g]
        rule_updates = {
            'rule_ticket_monitoring_user': {
                'name': 'Tickets: Own or Assigned Tickets',
                'domain_force': "['|', '|', '|', ('user_id', '=', user.id), ('owner_id', '=', user.id), ('data_owner_id', '=', user.id), ('validation_owner_id', '=', user.id)]",
            },
            'rule_ticket_monitoring_technician': {
                'name': 'Tickets: Own + Unassigned Department Tasks',
                'domain_force': "['|', '|', '|', '|', ('user_id', '=', user.id), ('owner_id', '=', user.id), ('data_owner_id', '=', user.id), ('validation_owner_id', '=', user.id), '&', ('owner_id', '=', False), '|', '|', ('assigned_department_id.member_ids', 'in', [user.id]), ('assigned_department_id.hod_id', '=', user.id), ('assigned_department_id.sub_department_ids', 'in', user.sub_department_id.ids)]",
            },
            'rule_ticket_monitoring_hod': {
                'name': 'Tickets: HOD Department Visibility',
                'domain_force': "['|', '|', '|', '|', '|', '|', '|', '|', '|', ('user_id', '=', user.id), ('owner_id', '=', user.id), ('data_owner_id', '=', user.id), ('validation_owner_id', '=', user.id), ('assigned_department_id.hod_id', '=', user.id), ('origin_department_id.hod_id', '=', user.id), ('assigned_department_id.member_ids', 'in', [user.id]), ('origin_department_id.member_ids', 'in', [user.id]), ('assigned_department_id.sub_department_ids', 'in', user.sub_department_id.ids), ('origin_department_id.sub_department_ids', 'in', user.sub_department_id.ids)]",
            },
            'rule_ticket_monitoring_all': {
                'name': 'Tickets: Global Cross-Department Visibility',
                'domain_force': "[(1, '=', 1)]",
                'groups': [(6, 0, all_group_ids)],
            },
        }
        IrModelData = self.env['ir.model.data'].sudo()
        for xml_name, vals in rule_updates.items():
            imd = IrModelData.search([
                ('module', '=', 'custom_ticket_monitoring'),
                ('name', '=', xml_name),
                ('model', '=', 'ir.rule'),
            ], limit=1)
            if imd:
                if imd.noupdate:
                    imd.write({'noupdate': False})
                rule = self.env['ir.rule'].sudo().browse(imd.res_id)
                if rule.exists():
                    needs_update = (rule.domain_force != vals['domain_force']) or (
                        'groups' in vals and set(rule.groups.ids) != set(all_group_ids)
                    )
                    if needs_update:
                        rule.write(vals)

    def _register_hook(self):
        super()._register_hook()
        try:
            self._ensure_role_based_record_rules()
        except Exception as e:
            _logger.warning("Failed to update Ticket Monitoring record rules: %s", e)
