from odoo import fields, models


class AccountMove(models.Model):
    _inherit = 'account.move'

    rental_contract_id = fields.Many2one(
        'rental.contract', string='Lease Contract', index='btree_not_null', copy=False, readonly=True,
    )
    rental_invoice_type = fields.Selection(
        [
            ('rent', 'Monthly Rent'),
            ('deposit', 'Security Deposit'),
            ('deposit_refund', 'Deposit Refund'),
            ('late_fee', 'Late Fee'),
        ],
        copy=False, readonly=True,
    )
    rental_late_fee_applied = fields.Boolean(copy=False, readonly=True)
