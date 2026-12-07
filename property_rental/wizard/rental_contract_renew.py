from dateutil.relativedelta import relativedelta

from odoo import api, fields, models
from odoo.exceptions import UserError


class RentalContractRenew(models.TransientModel):
    _name = 'rental.contract.renew'
    _description = 'Renew Lease Contract'

    contract_id = fields.Many2one('rental.contract', required=True, readonly=True)
    currency_id = fields.Many2one(related='contract_id.currency_id')
    current_rent = fields.Monetary(related='contract_id.rent_amount', string='Current Rent')
    start_date = fields.Date(compute='_compute_defaults', store=True, readonly=False)
    end_date = fields.Date(compute='_compute_defaults', store=True, readonly=False)
    increase_percent = fields.Float(
        string='Rent Increase (%)', compute='_compute_defaults', store=True, readonly=False,
    )
    new_rent = fields.Monetary(compute='_compute_new_rent', store=True, readonly=False)

    @api.depends('contract_id')
    def _compute_defaults(self):
        for wizard in self:
            contract = wizard.contract_id
            wizard.start_date = contract.end_date + relativedelta(days=1)
            wizard.end_date = contract.end_date + relativedelta(years=1)
            wizard.increase_percent = contract.escalation_percent

    @api.depends('contract_id', 'increase_percent')
    def _compute_new_rent(self):
        for wizard in self:
            rent = wizard.contract_id.rent_amount
            wizard.new_rent = wizard.currency_id.round(rent * (1 + wizard.increase_percent / 100))

    def action_renew(self):
        self.ensure_one()
        contract = self.contract_id
        if contract.state not in ('running', 'expired'):
            raise UserError(self.env._('Only running or expired contracts can be renewed.'))
        if not (self.start_date and self.end_date and self.end_date > self.start_date):
            raise UserError(self.env._('Please set a valid period for the renewal.'))
        new_contract = contract.copy({
            'start_date': self.start_date,
            'end_date': self.end_date,
            'rent_amount': self.new_rent,
            'previous_contract_id': contract.id,
        })
        contract.message_post(body=self.env._('Renewed by %(contract)s.', contract=new_contract._get_html_link()))
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'rental.contract',
            'res_id': new_contract.id,
            'view_mode': 'form',
        }
