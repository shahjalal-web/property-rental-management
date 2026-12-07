from odoo import api, fields, models


class AccountPaymentRegister(models.TransientModel):
    _inherit = 'account.payment.register'

    rental_contract_id = fields.Many2one('rental.contract', compute='_compute_rental_contract_id')
    rental_received_by_id = fields.Many2one(
        'res.users', string='Received By', default=lambda self: self.env.user,
        help='Staff member who collected the rent from the tenant.',
    )

    @api.depends('line_ids')
    def _compute_rental_contract_id(self):
        for wizard in self:
            contracts = wizard.line_ids.move_id.rental_contract_id
            wizard.rental_contract_id = contracts if len(contracts) == 1 else False

    def _get_rental_payment_vals(self, lines):
        """Link the payment to the lease when every paid invoice belongs to one contract."""
        contracts = lines.move_id.rental_contract_id
        # Only money received from the tenant; deposit refunds paid out are not rent payments.
        if self.payment_type != 'inbound' or len(contracts) != 1:
            return {}
        return {
            'rental_contract_id': contracts.id,
            'rental_received_by_id': self.rental_received_by_id.id,
        }

    def _create_payment_vals_from_wizard(self, batch_result):
        vals = super()._create_payment_vals_from_wizard(batch_result)
        vals.update(self._get_rental_payment_vals(batch_result['lines']))
        return vals

    def _create_payment_vals_from_batch(self, batch_result):
        vals = super()._create_payment_vals_from_batch(batch_result)
        vals.update(self._get_rental_payment_vals(batch_result['lines']))
        return vals
