from dateutil.relativedelta import relativedelta

from odoo import api, fields, models
from odoo.tools import format_amount


class RentalProperty(models.Model):
    _name = 'rental.property'
    _description = 'Rental Property'
    _inherit = ['mail.thread', 'mail.activity.mixin', 'image.mixin']
    _order = 'code desc'

    # ---- Identity -------------------------------------------------------
    name = fields.Char(required=True, tracking=True)
    code = fields.Char(string='Reference', readonly=True, copy=False, default='New')
    active = fields.Boolean(default=True)
    color = fields.Integer()
    property_type = fields.Selection(
        [
            ('apartment', 'Apartment'),
            ('house', 'House'),
            ('office', 'Office'),
            ('shop', 'Shop'),
            ('warehouse', 'Warehouse'),
        ],
        required=True, default='apartment', tracking=True,
    )
    state = fields.Selection(
        [
            ('available', 'Available'),
            ('rented', 'Rented'),
            ('maintenance', 'Under Maintenance'),
        ],
        string='Status', required=True, default='available',
        tracking=True, group_expand=True,
    )

    # ---- People & company --------------------------------------------------
    owner_id = fields.Many2one('res.partner', string='Owner / Landlord', tracking=True)
    manager_id = fields.Many2one(
        'res.users', string='Property Manager',
        default=lambda self: self.env.user, tracking=True,
    )
    company_id = fields.Many2one(
        'res.company', required=True, default=lambda self: self.env.company,
    )
    currency_id = fields.Many2one(
        'res.currency', string='Currency', required=True,
        compute='_compute_currency_id', store=True, readonly=False, precompute=True,
        help='Currency of the rent and deposit. Defaults to the company currency; '
             'activate other currencies in Accounting to rent in a foreign currency.',
    )

    # ---- Money ---------------------------------------------------------------
    rent_amount = fields.Monetary(string='Monthly Rent', tracking=True)
    deposit_amount = fields.Monetary(string='Security Deposit')

    # ---- Address -------------------------------------------------------------
    street = fields.Char()
    street2 = fields.Char()
    city = fields.Char()
    zip = fields.Char()
    country_id = fields.Many2one('res.country')
    state_id = fields.Many2one(
        'res.country.state', string='State',
        domain="[('country_id', '=?', country_id)]",
    )

    # ---- Details -------------------------------------------------------------
    area = fields.Float(string='Area (sq ft)')
    bedrooms = fields.Integer()
    bathrooms = fields.Integer()
    floor = fields.Integer()
    furnishing = fields.Selection(
        [
            ('unfurnished', 'Unfurnished'),
            ('semi', 'Semi-furnished'),
            ('full', 'Fully furnished'),
        ],
        default='unfurnished',
    )
    tag_ids = fields.Many2many('rental.property.tag', string='Amenities')
    description = fields.Html()

    # ---- Contracts -----------------------------------------------------------
    contract_ids = fields.One2many('rental.contract', 'property_id', string='Contracts')
    contract_count = fields.Integer(compute='_compute_contract_count')
    current_contract_id = fields.Many2one(
        'rental.contract', compute='_compute_current_contract', store=True,
    )
    current_tenant_id = fields.Many2one(
        'res.partner', string='Current Tenant', compute='_compute_current_contract', store=True,
    )
    management_fee_percent = fields.Float(
        string='Management Fee (%)', default=10.0,
        help='Commission kept by the agency on collected rent, shown on the owner statement.',
    )
    maintenance_request_ids = fields.One2many('rental.maintenance.request', 'property_id')
    maintenance_count = fields.Integer(compute='_compute_maintenance_count')

    # ---- Database constraints -----------------------------------------------
    _code_unique = models.Constraint(
        'UNIQUE(code, company_id)',
        'The property reference must be unique per company.',
    )
    _rent_positive = models.Constraint(
        'CHECK(rent_amount >= 0)',
        'Monthly rent cannot be negative.',
    )
    _area_positive = models.Constraint(
        'CHECK(area >= 0)',
        'Area cannot be negative.',
    )

    def _compute_contract_count(self):
        for prop in self:
            prop.contract_count = len(prop.contract_ids)

    @api.depends('contract_ids.state', 'contract_ids.tenant_id')
    def _compute_current_contract(self):
        for prop in self:
            running = prop.contract_ids.filtered(lambda c: c.state == 'running')[:1]
            prop.current_contract_id = running
            prop.current_tenant_id = running.tenant_id

    def _compute_maintenance_count(self):
        for prop in self:
            prop.maintenance_count = len(prop.maintenance_request_ids.filtered(
                lambda r: r.state in ('new', 'in_progress')
            ))

    def action_view_maintenance(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('property_rental.rental_maintenance_action')
        action['domain'] = [('property_id', '=', self.id)]
        action['context'] = {
            'default_property_id': self.id,
            'default_contract_id': self.current_contract_id.id,
            'default_tenant_id': self.current_tenant_id.id,
        }
        return action

    @api.depends('company_id')
    def _compute_currency_id(self):
        for prop in self:
            prop.currency_id = prop.company_id.currency_id or self.env.company.currency_id

    @api.model
    def get_rental_dashboard_data(self):
        """Figures for the OWL dashboard, already formatted for display."""
        today = fields.Date.context_today(self)
        company = self.env.company
        currency = company.currency_id
        Contract = self.env['rental.contract']
        Move = self.env['account.move']

        def money(amount):
            return format_amount(self.env, amount, currency)

        properties = self.search([('company_id', '=', company.id)])
        by_state = {state: 0 for state in ('available', 'rented', 'maintenance')}
        for prop in properties:
            by_state[prop.state] += 1
        total = len(properties)
        running = Contract.search([('state', '=', 'running'), ('company_id', '=', company.id)])

        rent_moves = Move.search([
            ('rental_contract_id', '!=', False),
            ('rental_invoice_type', 'in', ('rent', 'late_fee')),
            ('state', '=', 'posted'),
            ('company_id', '=', company.id),
        ])
        overdue = rent_moves.filtered(
            lambda m: m.payment_state in ('not_paid', 'partial') and m.invoice_date_due < today
        )

        # Leases can be in foreign currencies: every figure below is in the company currency,
        # using the *_signed amounts of the invoices (converted at the invoice rate).
        def to_company(amount, from_currency):
            return from_currency._convert(amount, currency, company, today)

        # All-time totals, and the same figures per tenant
        total_invoiced = sum(rent_moves.mapped('amount_total_signed'))
        total_due = sum(rent_moves.mapped('amount_residual_signed'))
        tenant_totals = {}
        for move in rent_moves:
            tenant = move.rental_contract_id.tenant_id
            row = tenant_totals.setdefault(tenant, {'received': 0.0, 'due': 0.0})
            row['received'] += move.amount_total_signed - move.amount_residual_signed
            row['due'] += move.amount_residual_signed
        tenants = sorted(tenant_totals.items(), key=lambda item: (-item[1]['due'], -item[1]['received']))
        payments_count = self.env['account.payment'].search_count([
            ('rental_contract_id', '!=', False),
            ('state', 'in', ('paid', 'reconciled')),
            ('company_id', '=', company.id),
        ])

        # Rent invoiced vs. collected for the last 6 months
        month_start = today.replace(day=1)
        months = []
        for i in range(5, -1, -1):
            start = month_start - relativedelta(months=i)
            end = start + relativedelta(months=1)
            moves = rent_moves.filtered(lambda m: start <= m.invoice_date < end)
            invoiced = sum(moves.mapped('amount_total_signed'))
            collected = invoiced - sum(moves.mapped('amount_residual_signed'))
            months.append({
                'label': start.strftime('%b %Y'),
                'invoiced': invoiced,
                'collected': collected,
                'invoiced_display': money(invoiced),
                'collected_display': money(collected),
            })
        peak = max([m['invoiced'] for m in months] + [1])
        for m in months:
            m['invoiced_pct'] = round(m['invoiced'] * 100 / peak)
            m['collected_pct'] = round(m['collected'] * 100 / peak)

        expiring = Contract.search([
            ('state', '=', 'running'),
            ('company_id', '=', company.id),
            ('end_date', '<=', today + relativedelta(days=60)),
        ], order='end_date')

        return {
            'total': total,
            'available': by_state['available'],
            'rented': by_state['rented'],
            'maintenance': by_state['maintenance'],
            'occupancy': round(by_state['rented'] * 100 / total) if total else 0,
            'rent_roll': money(sum(to_company(c.rent_amount, c.currency_id) for c in running)),
            'foreign_count': len(running.filtered(lambda c: c.currency_id != currency)),
            'running_count': len(running),
            'overdue_amount': money(sum(overdue.mapped('amount_residual_signed'))),
            'overdue_count': len(overdue),
            'total_received': money(total_invoiced - total_due),
            'total_due': money(total_due),
            'due_count': len(rent_moves.filtered(lambda m: m.payment_state in ('not_paid', 'partial'))),
            'payments_count': payments_count,
            'collection_rate': round((total_invoiced - total_due) * 100 / total_invoiced) if total_invoiced else 0,
            'tenants': [{
                'id': tenant.id,
                'name': tenant.display_name,
                'received': money(row['received']),
                'due': money(row['due']),
                'has_due': not currency.is_zero(row['due']),
            } for tenant, row in tenants],
            'open_requests': self.env['rental.maintenance.request'].search_count([
                ('state', 'in', ('new', 'in_progress')), ('company_id', '=', company.id),
            ]),
            'months': months,
            'expiring': [{
                'id': c.id,
                'name': c.name,
                'property': c.property_id.display_name,
                'tenant': c.tenant_id.display_name,
                'end_date': c.end_date.strftime('%d %b %Y'),
                'days': (c.end_date - today).days,
            } for c in expiring],
        }

    def action_view_contracts(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('property_rental.rental_contract_action')
        action['domain'] = [('property_id', '=', self.id)]
        action['context'] = {'default_property_id': self.id}
        return action

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('code', 'New') == 'New':
                vals['code'] = self.env['ir.sequence'].next_by_code('rental.property') or 'New'
        return super().create(vals_list)

    # ---- Status buttons ------------------------------------------------------
    def action_set_available(self):
        self.state = 'available'

    def action_set_maintenance(self):
        self.state = 'maintenance'
