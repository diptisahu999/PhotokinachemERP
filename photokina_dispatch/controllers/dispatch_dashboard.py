# -*- coding: utf-8 -*-
from datetime import timedelta
from odoo import fields, http
from odoo.http import request


class DispatchDashboard(http.Controller):

    # ------------------------------------------------------------------ #
    #  Helpers
    # ------------------------------------------------------------------ #

    def _period_domain(self, period):
        """Return extra domain filters based on selected period."""
        today = fields.Date.context_today(request.env.user)
        if period == 'today':
            start = today.strftime('%Y-%m-%d 00:00:00')
            return ['|', ('date_done', '>=', start), '&', ('date_done', '=', False), ('scheduled_date', '>=', start)]
        elif period == 'week':
            start = (today - timedelta(days=today.weekday())).strftime('%Y-%m-%d 00:00:00')
            return ['|', ('date_done', '>=', start), '&', ('date_done', '=', False), ('scheduled_date', '>=', start)]
        elif period == 'month':
            start = today.replace(day=1).strftime('%Y-%m-%d 00:00:00')
            return ['|', ('date_done', '>=', start), '&', ('date_done', '=', False), ('scheduled_date', '>=', start)]
        elif period == 'year':
            start = today.replace(month=1, day=1).strftime('%Y-%m-%d 00:00:00')
            return ['|', ('date_done', '>=', start), '&', ('date_done', '=', False), ('scheduled_date', '>=', start)]
        return []  # 'all'

    def _base_domain(self):
        """Include outgoing deliveries linked to active sales orders in selected companies."""
        return [
            ('picking_type_code', '=', 'outgoing'),
            ('state', 'not in', ('draft', 'cancel')),
            ('sale_id', '!=', False),
            ('sale_id.state', '!=', 'cancel'),
            ('company_id', 'in', request.env.companies.ids),
        ]

    def _compute_delay_info(self, picking, now_local):
        """Return (days_delay, is_late, scheduled_local, done_local) in user's timezone."""
        user = request.env.user
        scheduled_local = (
            fields.Datetime.context_timestamp(user, picking.scheduled_date)
            if picking.scheduled_date
            else None
        )
        done_local = (
            fields.Datetime.context_timestamp(user, picking.date_done)
            if picking.date_done
            else None
        )
        reference_local = done_local if picking.state == 'done' else now_local
        days_delay = 0
        if scheduled_local and reference_local:
            days_delay = max(0, (reference_local.date() - scheduled_local.date()).days)
        return days_delay, days_delay > 0, scheduled_local, done_local

    # ------------------------------------------------------------------ #
    #  KPI endpoint
    # ------------------------------------------------------------------ #

    @http.route('/photokina_dispatch/kpi_data', type='json', auth='user', methods=['POST'])
    def kpi_data(self, period='all', **kwargs):
        domain = self._base_domain() + self._period_domain(period)
        pickings = request.env['stock.picking'].sudo().search(domain)
        total = len(pickings)
        now_local = fields.Datetime.context_timestamp(request.env.user, fields.Datetime.now())
        late = sum(1 for p in pickings if self._compute_delay_info(p, now_local)[1])

        on_time = total - late
        on_time_pct = round(on_time / total * 100, 1) if total else 0.0
        late_pct = round(late / total * 100, 1) if total else 0.0

        return {
            'total': total,
            'on_time': on_time,
            'late': late,
            'on_time_pct': on_time_pct,
            'late_pct': late_pct,
        }

    # ------------------------------------------------------------------ #
    #  Delay-bucket chart endpoint
    # ------------------------------------------------------------------ #

    @http.route('/photokina_dispatch/delay_buckets', type='json', auth='user', methods=['POST'])
    def delay_buckets(self, period='all', **kwargs):
        domain = self._base_domain() + self._period_domain(period)
        pickings = request.env['stock.picking'].sudo().search(domain)
        buckets = {
            '0 Days': 0,
            '1-3 Days': 0,
            '4-7 Days': 0,
            '8-14 Days': 0,
            '15+ Days': 0,
        }
        now_local = fields.Datetime.context_timestamp(request.env.user, fields.Datetime.now())

        for p in pickings:
            delay, _is_late, _scheduled_local, _done_local = self._compute_delay_info(p, now_local)

            if delay == 0:
                buckets['0 Days'] += 1
            elif delay <= 3:
                buckets['1-3 Days'] += 1
            elif delay <= 7:
                buckets['4-7 Days'] += 1
            elif delay <= 14:
                buckets['8-14 Days'] += 1
            else:
                buckets['15+ Days'] += 1

        return [{'label': k, 'count': v} for k, v in buckets.items()]

    # ------------------------------------------------------------------ #
    #  Delivery-table endpoint
    # ------------------------------------------------------------------ #

    @http.route('/photokina_dispatch/delivery_table', type='json', auth='user', methods=['POST'])
    def delivery_table(self, period='all', search='', **kwargs):
        domain = self._base_domain() + self._period_domain(period)
        if search:
            domain += [
                '|', '|', '|',
                ('name', 'ilike', search),
                ('partner_id.name', 'ilike', search),
                ('origin', 'ilike', search),
                ('sale_id.name', 'ilike', search),
            ]
        pickings = request.env['stock.picking'].sudo().search(
            domain, order='date_done desc, scheduled_date desc', limit=1000
        )
        rows = []
        now_local = fields.Datetime.context_timestamp(request.env.user, fields.Datetime.now())
        state_selection = dict(request.env['stock.picking']._fields['state'].selection)

        for p in pickings:
            days_delay, is_late, scheduled_local, done_local = self._compute_delay_info(p, now_local)

            if p.state == 'done':
                actual_date_str = done_local.strftime('%d/%m/%Y') if done_local else '-'
            else:
                status_label = state_selection.get(p.state, p.state.title())
                actual_date_str = f"Pending ({status_label})"

            order_no = p.sale_id.name if p.sale_id else (p.origin or p.name)

            rows.append({
                'order_no': order_no,
                'picking_name': p.name,
                'company': p.partner_id.name or '-',
                'proposed_date': scheduled_local.strftime('%d/%m/%Y') if scheduled_local else '-',
                'actual_date': actual_date_str,
                'days_delay': days_delay,
                'is_late': is_late,
                'state': p.state,
            })

        return rows
