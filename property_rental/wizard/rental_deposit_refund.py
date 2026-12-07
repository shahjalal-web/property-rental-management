from odoo import api, fields, models
from odoo.exceptions import UserError


class RentalDepositRefund(models.TransientModel):
    _name = 'rental.deposit.refund'
    _description = 'Refund Security Deposit'

    contract_id = fields.Many2one('rental.contract', required=True, readonly=True)
    currency_id = fields.Many2one(related='contract_id.currency_id')
    deposit_amount = fields.Monetary(related='contract_id.deposit_amount')
    deduction_amount = fields.Monetary(string='Deductions')
    deduction_reason = fields.Text(string='Reason for Deductions')
    refund_amount = fields.Monetary(compute='_compute_refund_amount')

    @api.depends('deposit_amount', 'deduction_amount')
    def _compute_refund_amount(self):
        for wizard in self:
            wizard.refund_amount = wizard.deposit_amount - wizard.deduction_amount

    def action_refund(self):
        self.ensure_one()
        contract = self.contract_id
        if not contract.deposit_invoice_id:
            raise UserError(self.env._('The security deposit has not been invoiced yet.'))
        if contract.deposit_refund_id:
            raise UserError(self.env._('The security deposit has already been refunded.'))
        if self.deduction_amount < 0 or self.deduction_amount > self.deposit_amount:
            raise UserError(self.env._('Deductions must be between zero and the deposit amount.'))
        if self.deduction_amount and not self.deduction_reason:
            raise UserError(self.env._('Please explain the deductions.'))

        name = self.env._('Security deposit refund: %(property)s', property=contract.property_id.display_name)
        if self.deduction_amount:
            name += ' ' + self.env._('(deductions: %(reason)s)', reason=self.deduction_reason)
        lines = [{
            'product_id': contract._get_rental_product('deposit').id,
            'name': name,
            'quantity': 1,
            'price_unit': self.refund_amount,
        }]
        refund = self.env['account.move'].create(
            contract._prepare_invoice_vals('deposit_refund', lines, move_type='out_refund')
        )
        refund.action_post()
        contract.deposit_refund_id = refund
        contract.message_post(body=self.env._(
            'Deposit refunded: %(refund)s, deductions: %(deduction)s',
            refund=self.refund_amount, deduction=self.deduction_amount,
        ))
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'account.move',
            'res_id': refund.id,
            'view_mode': 'form',
        }
