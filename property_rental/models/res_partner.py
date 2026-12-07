from odoo import api, fields, models


class ResPartner(models.Model):
    _inherit = 'res.partner'

    rental_contract_ids = fields.One2many('rental.contract', 'tenant_id', string='Lease Contracts')
    rental_contract_count = fields.Integer(compute='_compute_rental_contract_count')
    rental_amount_received = fields.Monetary(
        string='Rent Paid', compute='_compute_rental_amounts', currency_field='currency_id',
    )
    rental_amount_due = fields.Monetary(
        string='Rent Due', compute='_compute_rental_amounts', currency_field='currency_id',
    )

    def _compute_rental_contract_count(self):
        for partner in self:
            partner.rental_contract_count = len(partner.rental_contract_ids)

    @api.depends('rental_contract_ids.amount_received', 'rental_contract_ids.amount_due')
    def _compute_rental_amounts(self):
        # Leases may use different currencies: total them in the company currency.
        for partner in self:
            invoices = partner.rental_contract_ids.invoice_ids.filtered(
                lambda m: m.state == 'posted' and m.move_type == 'out_invoice'
                and m.rental_invoice_type in ('rent', 'late_fee')
            )
            due = sum(invoices.mapped('amount_residual_signed'))
            partner.rental_amount_received = sum(invoices.mapped('amount_total_signed')) - due
            partner.rental_amount_due = due

    def action_view_rental_contracts(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('property_rental.rental_contract_action')
        action['domain'] = [('tenant_id', '=', self.id)]
        action['context'] = {'default_tenant_id': self.id}
        return action
