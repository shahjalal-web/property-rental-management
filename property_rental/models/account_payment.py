from odoo import fields, models


class AccountPayment(models.Model):
    _inherit = 'account.payment'

    rental_contract_id = fields.Many2one(
        'rental.contract', string='Lease Contract', index='btree_not_null', copy=False,
    )
    rental_property_id = fields.Many2one(
        related='rental_contract_id.property_id', string='Property', store=True,
    )
    rental_received_by_id = fields.Many2one(
        'res.users', string='Received By', copy=False, tracking=True,
        help='Staff member who collected the rent from the tenant.',
    )
