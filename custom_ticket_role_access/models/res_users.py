# -*- coding: utf-8 -*-
import logging
from odoo import models, fields, api

_logger = logging.getLogger(__name__)

TICKET_ROLE_XMLIDS = {
    'user': 'custom_ticket_monitoring.group_ticket_user',
    'technician': 'custom_ticket_monitoring.group_ticket_technician',
    'hod': 'custom_ticket_monitoring.group_ticket_hod',
    'gm': 'custom_ticket_monitoring.group_ticket_gm',
    'director': 'custom_ticket_monitoring.group_ticket_director',
    'manager': 'custom_ticket_monitoring.group_ticket_manager',
}


class ResUsers(models.Model):
    _inherit = 'res.users'

    ticket_department_ids = fields.Many2many(
        'ticket.department',
        'ticket_dept_users_rel',
        'user_id',
        'dept_id',
        string='Task Delegation Departments',
    )
    hod_department_ids = fields.One2many(
        'ticket.department',
        'hod_id',
        string='HOD Departments',
    )

    @api.model
    def _get_ticket_role_group_map(self):
        role_map = {}
        all_groups = self.env['res.groups'].sudo().browse()
        for role_key, xmlid in TICKET_ROLE_XMLIDS.items():
            grp = self.env.ref(xmlid, raise_if_not_found=False)
            if grp:
                role_map[role_key] = grp
                all_groups |= grp
        return role_map, all_groups

    def _sync_ticket_role_from_designation(self):
        """Sync Task Delegation security group from the user's login designation."""
        role_map, all_role_groups = self._get_ticket_role_group_map()
        default_user_group = role_map.get('user')
        if not all_role_groups:
            return

        for user in self.sudo():
            if user.share:
                continue
            if user.has_group('base.group_system'):
                manager_group = role_map.get('manager')
                if manager_group and manager_group not in user.group_ids:
                    user.with_context(skip_ticket_user_sync=True).write({
                        'group_ids': [(4, manager_group.id)],
                    })
                continue
            target_role = user.designation_id.ticket_role if user.designation_id else False
            target_group = role_map.get(target_role) if target_role else False

            if target_group:
                commands = [(3, grp.id) for grp in all_role_groups if grp != target_group and grp in user.group_ids]
                if target_group not in user.group_ids:
                    commands.append((4, target_group.id))
                if commands:
                    user.with_context(skip_ticket_user_sync=True).write({'group_ids': commands})
            elif default_user_group and not (user.group_ids & all_role_groups):
                user.with_context(skip_ticket_user_sync=True).write({
                    'group_ids': [(4, default_user_group.id)],
                })

    def _sync_ticket_department_membership(self, old_sub_dept_map=None):
        """Sync ticket.department member_ids from the user's login sub-department / MIS designation."""
        Dept = self.env['ticket.department'].sudo()
        all_depts = Dept.search([])
        if not all_depts:
            return

        for user in self.sudo():
            if user.share:
                continue
            target_depts = Dept.browse()
            if user.sub_department_id:
                target_depts |= all_depts.filtered(lambda d: user.sub_department_id in d.sub_department_ids)
            if user.designation_id and (user.designation_id.code or '').strip().upper() == 'MIS':
                target_depts |= all_depts.filtered(lambda d: (d.code or '').strip().upper() == 'MIS')

            if old_sub_dept_map and user.id in old_sub_dept_map:
                old_sub_id = old_sub_dept_map.get(user.id)
                if old_sub_id and old_sub_id != user.sub_department_id.id:
                    old_depts = all_depts.filtered(lambda d: old_sub_id in d.sub_department_ids.ids)
                    for dept in (old_depts - target_depts):
                        if user in dept.member_ids and dept.hod_id != user:
                            dept.with_context(skip_ticket_dept_sync=True).write({
                                'member_ids': [(3, user.id)],
                            })

            for dept in target_depts:
                if user not in dept.member_ids:
                    dept.with_context(skip_ticket_dept_sync=True).write({
                        'member_ids': [(4, user.id)],
                    })

    def _get_ticket_department_ids(self):
        """Return ticket.department IDs linked to this user's login profile."""
        self.ensure_one()
        Dept = self.env['ticket.department'].sudo()
        domain = ['|', ('hod_id', '=', self.id), ('member_ids', 'in', [self.id])]
        if self.sub_department_id:
            domain = ['|'] + domain + [('sub_department_ids', 'in', [self.sub_department_id.id])]
        depts = Dept.search(domain)
        if not depts and self.designation_id and (self.designation_id.code or '').strip().upper() == 'MIS':
            depts = Dept.search([('code', '=', 'MIS')], limit=1)
        return depts.ids

    @api.model_create_multi
    def create(self, vals_list):
        users = super().create(vals_list)
        if not self.env.context.get('skip_ticket_user_sync'):
            users._sync_ticket_role_from_designation()
            users._sync_ticket_department_membership()
        return users

    def write(self, vals):
        if self.env.context.get('skip_ticket_user_sync'):
            return super().write(vals)

        old_sub_dept_map = None
        if 'sub_department_id' in vals:
            old_sub_dept_map = {u.id: u.sub_department_id.id for u in self}

        res = super().write(vals)

        if 'designation_id' in vals:
            self._sync_ticket_role_from_designation()
            if 'sub_department_id' not in vals:
                self._sync_ticket_department_membership()
        if 'sub_department_id' in vals:
            self._sync_ticket_department_membership(old_sub_dept_map=old_sub_dept_map)
        return res

    def _register_hook(self):
        super()._register_hook()
        try:
            self.env['user.designation']._seed_default_ticket_roles()
            self.env['ticket.department']._seed_default_sub_department_mappings()
            icp = self.env['ir.config_parameter'].sudo()
            if icp.get_param('custom_ticket_monitoring.users_role_dept_synced_v1') != '1':
                internal_users = self.sudo().search([('share', '=', False), ('active', '=', True)])
                if internal_users:
                    internal_users._sync_ticket_role_from_designation()
                    internal_users._sync_ticket_department_membership()
                icp.set_param('custom_ticket_monitoring.users_role_dept_synced_v1', '1')
        except Exception as e:
            _logger.warning("Task Delegation role/department initial sync skipped: %s", e)
