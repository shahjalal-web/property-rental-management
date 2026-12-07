import logging

from dateutil.relativedelta import relativedelta

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.fields import Command

_logger = logging.getLogger(__name__)


class RentalContract(models.Model):
    _name = 'rental.contract'
    _description = 'Lease Contract'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'start_date desc, id desc'

    name = fields.Char(string='Reference', readonly=True, copy=False, default='New')
    state = fields.Selection(
        [
            ('draft', 'Draft'),
            ('running', 'Running'),
            ('expired', 'Expired'),
            ('cancelled', 'Cancelled'),
        ],
        string='Status', required=True, default='draft', copy=False,
        tracking=True, group_expand=True,
    )

    property_id = fields.Many2one(
        'rental.property', required=True, tracking=True, ondelete='restrict', index=True,
        domain="[('company_id', '=', company_id)]",
    )
    tenant_id = fields.Many2one('res.partner', string='Tenant', required=True, tracking=True, index=True)
    owner_id = fields.Many2one(related='property_id.owner_id', store=True)
    manager_id = fields.Many2one(related='property_id.manager_id', store=True)
    company_id = fields.Many2one(
        'res.company', required=True, default=lambda self: self.env.company,
    )
    currency_id = fields.Many2one(
        'res.currency', string='Currency', required=True,
        compute='_compute_currency_id', store=True, readonly=False, precompute=True,
        help='Currency of the rent, the deposit and every invoice of this lease.',
    )
    company_currency_id = fields.Many2one(related='company_id.currency_id', string='Company Currency')

    # ---- Period ------------------------------------------------------------
    start_date = fields.Date(required=True, default=fields.Date.context_today, tracking=True)
    end_date = fields.Date(
        required=True, tracking=True,
        default=lambda self: fields.Date.context_today(self) + relativedelta(years=1, days=-1),
    )
    duration_months = fields.Integer(string='Duration (months)', compute='_compute_duration', store=True)
    days_remaining = fields.Integer(compute='_compute_days_remaining')

    # ---- Money -------------------------------------------------------------
    # Filled from the property, but the user may still change it on the contract.
    rent_amount = fields.Monetary(
        string='Monthly Rent', compute='_compute_amounts', store=True, readonly=False,
        tracking=True,
    )
    deposit_amount = fields.Monetary(
        string='Security Deposit', compute='_compute_amounts', store=True, readonly=False,
    )
    total_value = fields.Monetary(
        string='Contract Value', compute='_compute_total_value', store=True,
    )
    late_fee_percent = fields.Float(
        string='Late Fee (%)', default=5.0,
        help='Charged on the unpaid amount of a rent invoice once the grace period is over.',
    )
    grace_days = fields.Integer(string='Grace Period (days)', default=5)
    escalation_percent = fields.Float(
        string='Yearly Rent Increase (%)', default=0.0, tracking=True,
        help='Rent is increased by this percentage every 12 months.',
    )
    next_escalation_date = fields.Date(copy=False, readonly=True)

    # ---- Billing -----------------------------------------------------------
    next_invoice_date = fields.Date(copy=False, tracking=True)
    invoice_ids = fields.One2many('account.move', 'rental_contract_id', string='Invoices')
    invoice_count = fields.Integer(compute='_compute_invoice_stats')
    overdue_amount = fields.Monetary(compute='_compute_invoice_stats')
    meter_reading_ids = fields.One2many('rental.meter.reading', 'contract_id', string='Meter Readings')

    # ---- Payments received ---------------------------------------------------
    payment_ids = fields.One2many('account.payment', 'rental_contract_id', string='Payments')
    payment_count = fields.Integer(compute='_compute_payment_stats')
    last_payment_date = fields.Date(compute='_compute_payment_stats')
    amount_invoiced = fields.Monetary(string='Rent Invoiced', compute='_compute_rent_totals')
    amount_received = fields.Monetary(string='Rent Received', compute='_compute_rent_totals')
    amount_due = fields.Monetary(string='Rent Due', compute='_compute_rent_totals')

    # ---- Security deposit ----------------------------------------------------
    deposit_invoice_id = fields.Many2one('account.move', copy=False, readonly=True)
    deposit_refund_id = fields.Many2one('account.move', copy=False, readonly=True)
    deposit_state = fields.Selection(
        [
            ('pending', 'Not Invoiced'),
            ('invoiced', 'Invoiced'),
            ('held', 'Received'),
            ('refunded', 'Refunded'),
        ],
        compute='_compute_deposit_state',
    )

    # ---- Renewal -----------------------------------------------------------
    previous_contract_id = fields.Many2one('rental.contract', copy=False, readonly=True)
    renewal_reminder_done = fields.Boolean(copy=False)

    maintenance_request_ids = fields.One2many('rental.maintenance.request', 'contract_id')
    notes = fields.Html(string='Terms & Notes')

    # ------------------------------------------------------------------------
    # Computes & constraints
    # ------------------------------------------------------------------------
    @api.depends('property_id', 'company_id')
    def _compute_currency_id(self):
        for contract in self:
            contract.currency_id = (
                contract.property_id.currency_id or contract.company_id.currency_id or self.env.company.currency_id
            )

    @api.depends('property_id')
    def _compute_amounts(self):
        for contract in self:
            contract.rent_amount = contract.property_id.rent_amount
            contract.deposit_amount = contract.property_id.deposit_amount

    @api.depends('start_date', 'end_date')
    def _compute_duration(self):
        for contract in self:
            if contract.start_date and contract.end_date and contract.end_date > contract.start_date:
                delta = relativedelta(contract.end_date + relativedelta(days=1), contract.start_date)
                contract.duration_months = delta.years * 12 + delta.months + (1 if delta.days else 0)
            else:
                contract.duration_months = 0

    @api.depends('rent_amount', 'duration_months')
    def _compute_total_value(self):
        for contract in self:
            contract.total_value = contract.rent_amount * contract.duration_months

    @api.depends('end_date', 'state')
    def _compute_days_remaining(self):
        today = fields.Date.context_today(self)
        for contract in self:
            if contract.state == 'running' and contract.end_date:
                contract.days_remaining = (contract.end_date - today).days
            else:
                contract.days_remaining = 0

    @api.depends('invoice_ids.payment_state', 'invoice_ids.amount_residual', 'invoice_ids.state')
    def _compute_invoice_stats(self):
        today = fields.Date.context_today(self)
        for contract in self:
            invoices = contract.invoice_ids.filtered(lambda m: m.state == 'posted')
            contract.invoice_count = len(contract.invoice_ids)
            contract.overdue_amount = sum(
                invoices.filtered(
                    lambda m: m.move_type == 'out_invoice'
                    and m.payment_state in ('not_paid', 'partial')
                    and m.invoice_date_due and m.invoice_date_due < today
                ).mapped('amount_residual')
            )

    @api.depends('invoice_ids.state', 'invoice_ids.amount_total', 'invoice_ids.amount_residual')
    def _compute_rent_totals(self):
        """Rent and late fee invoices only: the deposit is tracked separately."""
        for contract in self:
            invoices = contract.invoice_ids.filtered(
                lambda m: m.state == 'posted' and m.move_type == 'out_invoice'
                and m.rental_invoice_type in ('rent', 'late_fee')
            )
            contract.amount_invoiced = sum(invoices.mapped('amount_total'))
            contract.amount_due = sum(invoices.mapped('amount_residual'))
            contract.amount_received = contract.amount_invoiced - contract.amount_due

    @api.depends('payment_ids.state', 'payment_ids.date')
    def _compute_payment_stats(self):
        for contract in self:
            payments = contract.payment_ids.filtered(lambda p: p.state in ('paid', 'reconciled'))
            contract.payment_count = len(payments)
            contract.last_payment_date = max(payments.mapped('date'), default=False)

    def action_view_payments(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('property_rental.rental_payment_action')
        action['domain'] = [('rental_contract_id', '=', self.id)]
        action['context'] = {'create': False}
        return action

    @api.depends('deposit_invoice_id.payment_state', 'deposit_refund_id')
    def _compute_deposit_state(self):
        for contract in self:
            if contract.deposit_refund_id:
                contract.deposit_state = 'refunded'
            elif contract.deposit_invoice_id.payment_state in ('paid', 'in_payment'):
                contract.deposit_state = 'held'
            elif contract.deposit_invoice_id:
                contract.deposit_state = 'invoiced'
            else:
                contract.deposit_state = 'pending'

    @api.constrains('start_date', 'end_date')
    def _check_dates(self):
        for contract in self:
            if contract.end_date <= contract.start_date:
                raise ValidationError(self.env._('The end date must be after the start date.'))

    @api.constrains('state', 'property_id')
    def _check_single_running_contract(self):
        for contract in self.filtered(lambda c: c.state == 'running'):
            others = self.search_count([
                ('id', '!=', contract.id),
                ('property_id', '=', contract.property_id.id),
                ('state', '=', 'running'),
            ])
            if others:
                raise ValidationError(self.env._(
                    '%(property)s already has a running contract.',
                    property=contract.property_id.display_name,
                ))

    @api.constrains('late_fee_percent', 'escalation_percent', 'grace_days')
    def _check_percentages(self):
        for contract in self:
            if contract.late_fee_percent < 0 or contract.escalation_percent < 0 or contract.grace_days < 0:
                raise ValidationError(self.env._('Late fee, rent increase and grace period cannot be negative.'))

    # ------------------------------------------------------------------------
    # CRUD
    # ------------------------------------------------------------------------
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code('rental.contract') or 'New'
        return super().create(vals_list)

    @api.ondelete(at_uninstall=False)
    def _unlink_only_draft_or_cancelled(self):
        if any(contract.state not in ('draft', 'cancelled') for contract in self):
            raise UserError(self.env._('Only draft or cancelled contracts can be deleted.'))

    # ------------------------------------------------------------------------
    # Workflow
    # ------------------------------------------------------------------------
    def action_start(self):
        for contract in self:
            if contract.state != 'draft':
                raise UserError(self.env._('Only draft contracts can be started.'))
            # A renewal takes over from the contract it renews.
            if contract.previous_contract_id.state == 'running':
                contract.previous_contract_id.action_expire()
            other = contract.property_id.current_contract_id
            if other and other != contract:
                raise UserError(self.env._(
                    '%(property)s is already rented to %(tenant)s (%(contract)s).',
                    property=contract.property_id.display_name,
                    tenant=other.tenant_id.display_name,
                    contract=other.name,
                ))
            if contract.property_id.state == 'maintenance':
                raise UserError(self.env._(
                    '%(property)s is under maintenance.',
                    property=contract.property_id.display_name,
                ))
            contract.write({
                'state': 'running',
                'next_invoice_date': contract.next_invoice_date or contract.start_date,
                'next_escalation_date': (
                    contract.start_date + relativedelta(years=1) if contract.escalation_percent else False
                ),
            })
            contract.property_id.state = 'rented'

    def action_expire(self):
        self._close('expired')

    def action_cancel(self):
        self._close('cancelled')

    def action_reset_to_draft(self):
        self.filtered(lambda c: c.state == 'cancelled').state = 'draft'

    def _close(self, new_state):
        for contract in self:
            was_running = contract.state == 'running'
            contract.state = new_state
            if was_running and contract.property_id.state == 'rented':
                contract.property_id.state = 'available'

    def action_renew(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Renew Contract'),
            'res_model': 'rental.contract.renew',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_contract_id': self.id},
        }

    def action_refund_deposit(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Refund Security Deposit'),
            'res_model': 'rental.deposit.refund',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_contract_id': self.id},
        }

    def _get_report_base_filename(self):
        """File name used when the tenant downloads the agreement from the portal."""
        self.ensure_one()
        return self.env._('Lease Agreement - %s', self.name)

    def action_print_agreement(self):
        return self.env.ref('property_rental.action_report_lease_agreement').report_action(self)

    def action_view_invoices(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('account.action_move_out_invoice_type')
        action['domain'] = [('rental_contract_id', '=', self.id)]
        action['context'] = {'default_move_type': 'out_invoice', 'create': False}
        return action

    def action_view_maintenance(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('property_rental.rental_maintenance_action')
        action['domain'] = [('contract_id', '=', self.id)]
        action['context'] = {
            'default_contract_id': self.id,
            'default_property_id': self.property_id.id,
            'default_tenant_id': self.tenant_id.id,
        }
        return action

    # ------------------------------------------------------------------------
    # Invoicing
    # ------------------------------------------------------------------------
    _RENTAL_PRODUCTS = {
        'rent': 'Monthly Rent',
        'late_fee': 'Late Payment Fee',
        'deposit': 'Security Deposit',
        'utility': 'Utility Charges',
    }

    @api.model
    def _get_rental_product(self, code):
        """Return the service product used on rental invoices, creating it on first use.

        Products are created at runtime instead of from XML data: other installed
        modules (e.g. sale) add required columns to products that are only filled
        once the whole registry is loaded.
        """
        xmlid = f'property_rental.product_{code}'
        product = self.env.ref(xmlid, raise_if_not_found=False)
        if product:
            return product
        product = self.env['product.product'].sudo().create({
            'name': self._RENTAL_PRODUCTS[code],
            'type': 'service',
            'list_price': 0,
            'purchase_ok': False,
            'taxes_id': [Command.clear()],  # set taxes yourself according to local rules
        })
        self.env['ir.model.data'].sudo().create({
            'module': 'property_rental',
            'name': f'product_{code}',
            'model': 'product.product',
            'res_id': product.id,
            'noupdate': True,
        })
        return product

    def _prepare_invoice_vals(self, invoice_type, lines, invoice_date=None, move_type='out_invoice'):
        self.ensure_one()
        return {
            'move_type': move_type,
            'partner_id': self.tenant_id.id,
            'company_id': self.company_id.id,
            'invoice_date': invoice_date or fields.Date.context_today(self),
            'invoice_origin': self.name,
            'currency_id': self.currency_id.id,
            'rental_contract_id': self.id,
            'rental_invoice_type': invoice_type,
            'invoice_line_ids': [Command.create(line) for line in lines],
        }

    def _apply_escalation(self, up_to_date):
        """Raise the rent once for every yearly anniversary reached by ``up_to_date``."""
        for contract in self.filtered(lambda c: c.escalation_percent and c.next_escalation_date):
            while contract.next_escalation_date <= up_to_date:
                old_rent = contract.rent_amount
                new_rent = contract.currency_id.round(old_rent * (1 + contract.escalation_percent / 100))
                contract.write({
                    'rent_amount': new_rent,
                    'next_escalation_date': contract.next_escalation_date + relativedelta(years=1),
                })
                contract.message_post(body=self.env._(
                    'Yearly rent increase of %(percent)s%% applied: %(old)s → %(new)s',
                    percent=contract.escalation_percent, old=old_rent, new=new_rent,
                ))

    def _create_rent_invoice(self):
        """Create and post the rent invoice for the period starting on next_invoice_date."""
        self.ensure_one()
        if self.state != 'running' or not self.next_invoice_date:
            raise UserError(self.env._('Only running contracts can be invoiced.'))
        if self.next_invoice_date > self.end_date:
            raise UserError(self.env._('The whole contract period has already been invoiced.'))

        period_start = self.next_invoice_date
        period_end = min(period_start + relativedelta(months=1, days=-1), self.end_date)
        self._apply_escalation(period_start)

        rent_product = self._get_rental_product('rent')
        lines = [{
            'product_id': rent_product.id,
            'name': self.env._(
                'Rent: %(property)s (%(start)s to %(end)s)',
                property=self.property_id.display_name, start=period_start, end=period_end,
            ),
            'quantity': 1,
            'price_unit': self.rent_amount,
        }]
        readings = self.meter_reading_ids.filtered(lambda r: not r.invoice_id and r.date <= period_end)
        utility_product = self._get_rental_product('utility')
        for reading in readings.filtered(lambda r: r.units > 0):
            lines.append({
                'product_id': utility_product.id,
                'name': reading._get_invoice_line_name(),
                'quantity': reading.units,
                'price_unit': reading.unit_price,
            })

        move = self.env['account.move'].create(self._prepare_invoice_vals('rent', lines, period_start))
        move.action_post()
        readings.invoice_id = move
        self.next_invoice_date = period_end + relativedelta(days=1)
        return move

    def action_create_invoice(self):
        moves = self.env['account.move']
        for contract in self:
            moves |= contract._create_rent_invoice()
        if len(moves) == 1:
            return {
                'type': 'ir.actions.act_window',
                'res_model': 'account.move',
                'res_id': moves.id,
                'view_mode': 'form',
            }
        return True

    def action_invoice_deposit(self):
        for contract in self:
            if contract.deposit_invoice_id:
                raise UserError(self.env._('The deposit has already been invoiced.'))
            if not contract.deposit_amount:
                raise UserError(self.env._('This contract has no security deposit.'))
            lines = [{
                'product_id': self._get_rental_product('deposit').id,
                'name': self.env._('Security deposit: %(property)s', property=contract.property_id.display_name),
                'quantity': 1,
                'price_unit': contract.deposit_amount,
            }]
            move = self.env['account.move'].create(contract._prepare_invoice_vals('deposit', lines))
            move.action_post()
            contract.deposit_invoice_id = move
        return True

    # ------------------------------------------------------------------------
    # Scheduled actions
    # ------------------------------------------------------------------------
    @api.model
    def _cron_generate_invoices(self, max_periods=12):
        today = fields.Date.context_today(self)
        contracts = self.search([
            ('state', '=', 'running'),
            ('next_invoice_date', '<=', today),
        ])
        for contract in contracts:
            # Catch up on missed months, but never loop forever.
            for _i in range(max_periods):
                if contract.next_invoice_date > today or contract.next_invoice_date > contract.end_date:
                    break
                try:
                    with self.env.cr.savepoint():
                        contract._create_rent_invoice()
                except Exception:
                    _logger.exception('Could not create the rent invoice of %s', contract.name)
                    break

    @api.model
    def _cron_expire_and_remind(self, reminder_days=30):
        today = fields.Date.context_today(self)
        self.search([('state', '=', 'running'), ('end_date', '<', today)]).action_expire()

        expiring = self.search([
            ('state', '=', 'running'),
            ('end_date', '<=', today + relativedelta(days=reminder_days)),
            ('renewal_reminder_done', '=', False),
        ])
        for contract in expiring:
            contract.activity_schedule(
                'mail.mail_activity_data_todo',
                date_deadline=contract.end_date - relativedelta(days=7),
                summary=self.env._('Lease ends on %(date)s: renew or close', date=contract.end_date),
                user_id=contract.manager_id.id or self.env.user.id,
            )
        expiring.renewal_reminder_done = True

    @api.model
    def _demo_pay_old_invoices(self):
        """Demo data only: pay every rent invoice except the latest one of each contract,
        so the dashboard shows both collected and overdue rent."""
        to_pay = self.env['account.move']
        for contract in self.search([('state', '=', 'running')]):
            invoices = contract.invoice_ids.filtered(
                lambda m: m.rental_invoice_type == 'rent' and m.state == 'posted'
            ).sorted('invoice_date')
            to_pay |= invoices[:-1]
        if to_pay:
            self.env['account.payment.register'].with_context(
                active_model='account.move', active_ids=to_pay.ids,
            ).create({
                'group_payment': False,
                'rental_received_by_id': self.env.ref('base.user_admin').id,
            }).action_create_payments()

    @api.model
    def _cron_apply_late_fees(self):
        today = fields.Date.context_today(self)
        overdue = self.env['account.move'].search([
            ('rental_invoice_type', '=', 'rent'),
            ('state', '=', 'posted'),
            ('payment_state', 'in', ('not_paid', 'partial')),
            ('invoice_date_due', '<', today),
            ('rental_late_fee_applied', '=', False),
        ])
        template = self.env.ref('property_rental.mail_template_rent_overdue', raise_if_not_found=False)
        for move in overdue:
            contract = move.rental_contract_id
            if move.invoice_date_due + relativedelta(days=contract.grace_days) >= today:
                continue
            fee = contract.currency_id.round(move.amount_residual * contract.late_fee_percent / 100)
            if fee > 0:
                lines = [{
                    'product_id': self._get_rental_product('late_fee').id,
                    'name': self.env._('Late fee (%(percent)s%%) on %(invoice)s',
                                       percent=contract.late_fee_percent, invoice=move.name),
                    'quantity': 1,
                    'price_unit': fee,
                }]
                fee_move = self.env['account.move'].create(contract._prepare_invoice_vals('late_fee', lines))
                fee_move.action_post()
            move.rental_late_fee_applied = True
            if template:
                template.send_mail(move.id)
            contract.message_post(body=self.env._(
                'Rent invoice %(invoice)s is overdue. A reminder was sent to the tenant.', invoice=move.name,
            ))
