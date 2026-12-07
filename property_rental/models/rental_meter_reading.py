from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError


class RentalMeterReading(models.Model):
    _name = 'rental.meter.reading'
    _description = 'Utility Meter Reading'
    _order = 'date desc, id desc'

    contract_id = fields.Many2one('rental.contract', required=True, ondelete='cascade', index=True)
    property_id = fields.Many2one(related='contract_id.property_id', store=True)
    company_id = fields.Many2one(related='contract_id.company_id', store=True)
    currency_id = fields.Many2one(related='contract_id.currency_id')
    date = fields.Date(required=True, default=fields.Date.context_today)
    meter_type = fields.Selection(
        [('electricity', 'Electricity'), ('water', 'Water'), ('gas', 'Gas')],
        required=True, default='electricity',
    )
    previous_reading = fields.Float(compute='_compute_previous', store=True, readonly=False)
    current_reading = fields.Float(required=True)
    units = fields.Float(compute='_compute_amount', store=True)
    unit_price = fields.Monetary(compute='_compute_previous', store=True, readonly=False)
    amount = fields.Monetary(compute='_compute_amount', store=True)
    invoice_id = fields.Many2one('account.move', readonly=True, copy=False)

    @api.depends('contract_id', 'meter_type')
    def _compute_previous(self):
        """Start from the last reading of the same meter, so the user only types the new value."""
        for reading in self:
            last = self.search([
                ('contract_id', '=', reading.contract_id.id),
                ('meter_type', '=', reading.meter_type),
                ('id', '!=', reading._origin.id),
            ], limit=1, order='date desc, id desc') if reading.contract_id else self.browse()
            reading.previous_reading = last.current_reading
            reading.unit_price = last.unit_price

    @api.depends('previous_reading', 'current_reading', 'unit_price')
    def _compute_amount(self):
        for reading in self:
            reading.units = reading.current_reading - reading.previous_reading
            reading.amount = reading.units * reading.unit_price

    @api.constrains('previous_reading', 'current_reading')
    def _check_readings(self):
        for reading in self:
            if reading.current_reading < reading.previous_reading:
                raise ValidationError(self.env._('The new meter reading cannot be lower than the previous one.'))

    @api.ondelete(at_uninstall=False)
    def _unlink_except_invoiced(self):
        if self.filtered('invoice_id'):
            raise UserError(self.env._('Invoiced meter readings cannot be deleted.'))

    def _get_invoice_line_name(self):
        self.ensure_one()
        label = dict(self._fields['meter_type'].selection)[self.meter_type]
        return self.env._(
            '%(type)s: %(prev)s → %(curr)s (%(date)s)',
            type=label, prev=self.previous_reading, curr=self.current_reading, date=self.date,
        )
