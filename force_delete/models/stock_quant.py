# -*- coding: utf-8 -*-
import logging
from odoo import models, api, _
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


class StockQuant(models.Model):
    _inherit = 'stock.quant'

    def _unlink_except_wrong_permission(self):
        if self.env.context.get('force_delete'):
            return
        return super()._unlink_except_wrong_permission()

    def action_force_delete(self):
        """Open Force Delete confirmation wizard for selected stock quant rows."""
        if not self:
            raise UserError(_("Please select at least one Stock / Location row to delete."))
        if not self.env.user.has_group('force_delete.group_force_delete'):
            raise UserError(_("You do not have permission to force delete records."))

        names = []
        for q in self:
            lot_part = f" [Lot: {q.lot_id.name}]" if q.lot_id else ""
            names.append(f"• {q.location_id.display_name} | {q.product_id.display_name}{lot_part} | Qty: {q.quantity:g}")

        wizard_view = self.env.ref('force_delete.view_force_delete_wizard_form', raise_if_not_found=False)
        return {
            'name': _('Force Delete Stock / Location Rows'),
            'type': 'ir.actions.act_window',
            'res_model': 'force.delete.wizard',
            'view_mode': 'form',
            'view_id': wizard_view.id if wizard_view else False,
            'views': [(wizard_view.id if wizard_view else False, 'form')],
            'target': 'new',
            'context': {
                'default_model_name': self._name,
                'default_record_ids': ','.join(str(i) for i in self.ids),
                'default_record_names': '\n'.join(names),
            },
        }

    def perform_force_delete(self, revert_stock=True, delete_chatter=True):
        """Permanently delete selected stock.quant rows without creating counterpart moves."""
        if not self.env.user.has_group('force_delete.group_force_delete'):
            raise UserError(_("You do not have permission to force delete records."))

        _logger.info("Force deleting %d stock.quant record(s): %s", len(self), self.ids)
        self.sudo().with_context(force_delete=True).unlink()
        return True
