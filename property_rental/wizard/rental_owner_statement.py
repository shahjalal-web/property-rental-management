from dateutil.relativedelta import relativedelta

from odoo import fields, models
from odoo.exceptions import UserError


class RentalOwnerStatement(models.TransientModel):
    _name = 'rental.owner.statement'
    _description = 'Owner Statement'

    owner_id = fields.Many2one('res.partner', string='Owner', required=True)
    date_from = fields.Date(
        required=True,
        default=lambda self: fields.Date.context_today(self).replace(day=1) - relativedelta(months=1),
    )
    date_to = fields.Date(
        required=True,
        default=lambda self: fields.Date.context_today(self).replace(day=1) - relativedelta(days=1),
    )
    company_id = fields.Many2one('res.company', default=lambda self: self.env.company)
    currency_id = fields.Many2one(related='company_id.currency_id')

    def _get_statement_lines(self):
        """One line per rent invoice of the owner's properties in the period."""
        self.ensure_one()
        moves = self.env['account.move'].search([
            ('rental_contract_id.owner_id', '=', self.owner_id.id),
            ('rental_invoice_type', 'in', ('rent', 'late_fee')),
            ('state', '=', 'posted'),
            ('invoice_date', '>=', self.date_from),
            ('invoice_date', '<=', self.date_to),
            ('company_id', '=', self.company_id.id),
        ], order='invoice_date, name')
        lines = []
        for move in moves:
            prop = move.rental_contract_id.property_id
            # Company currency, so that leases in foreign currencies add up correctly.
            invoiced = move.amount_total_signed
            collected = invoiced - move.amount_residual_signed
            fee = self.currency_id.round(collected * prop.management_fee_percent / 100)
            lines.append({
                'date': move.invoice_date,
                'invoice': move.name,
                'property': prop.display_name,
                'tenant': move.partner_id.display_name,
                'invoiced': invoiced,
                'original_amount': move.amount_total if move.currency_id != self.currency_id else False,
                'original_currency': move.currency_id,
                'collected': collected,
                'fee_percent': prop.management_fee_percent,
                'fee': fee,
                'net': collected - fee,
            })
        return lines

    def _get_totals(self, lines):
        return {key: sum(line[key] for line in lines) for key in ('invoiced', 'collected', 'fee', 'net')}

    def action_print(self):
        self.ensure_one()
        if self.date_to < self.date_from:
            raise UserError(self.env._('The end date must be after the start date.'))
        return self.env.ref('property_rental.action_report_owner_statement').report_action(self)
