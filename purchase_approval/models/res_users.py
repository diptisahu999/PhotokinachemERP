# -*- coding: utf-8 -*-
import logging
from odoo import models, fields, api

_logger = logging.getLogger(__name__)


class ResUsers(models.Model):
    _inherit = 'res.users'

    purchase_approval = fields.Boolean(
        string='Purchase Approval',
        default=False,
        tracking=True,
        help='If enabled, this user is allowed to approve or reject purchase requests and confirm them into Purchase Orders.'
    )

    @classmethod
    def _ensure_user_approval_column_exists(cls, env):
        try:
            env.cr.execute("""
                ALTER TABLE res_users ADD COLUMN IF NOT EXISTS purchase_approval boolean DEFAULT false;
            """)
        except Exception:
            pass

    def _sync_purchase_approval_group(self):
        """Keep purchase_approval.group_purchase_approver strictly synced with res.users.purchase_approval."""
        approver_group = self.env.ref('purchase_approval.group_purchase_approver', raise_if_not_found=False)
        if not approver_group:
            return
        for user in self.sudo():
            if user.share:
                continue
            if user.purchase_approval:
                if approver_group not in user.group_ids:
                    user.with_context(skip_purchase_approval_sync=True).write({
                        'group_ids': [(4, approver_group.id)],
                    })
            else:
                if approver_group in user.group_ids:
                    user.with_context(skip_purchase_approval_sync=True).write({
                        'group_ids': [(3, approver_group.id)],
                    })

    @api.model_create_multi
    def create(self, vals_list):
        users = super().create(vals_list)
        if not self.env.context.get('skip_purchase_approval_sync'):
            users._sync_purchase_approval_group()
        return users

    def write(self, vals):
        res = super().write(vals)
        if 'purchase_approval' in vals and not self.env.context.get('skip_purchase_approval_sync'):
            self._sync_purchase_approval_group()
        return res

    def init(self):
        super().init()
        self._ensure_user_approval_column_exists(self.env)

    def _register_hook(self):
        super()._register_hook()
        self._ensure_user_approval_column_exists(self.env)
        try:
            internal_users = self.sudo().search([('share', '=', False), ('active', '=', True)])
            if internal_users:
                internal_users._sync_purchase_approval_group()
        except Exception as e:
            _logger.warning("Purchase Approval group sync skipped: %s", e)
