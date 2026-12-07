"""Demo data only: plays out a realistic history so every screen has something to show.

Called once from demo/rental_demo_scenarios.xml. Not used by the module itself.
"""
from dateutil.relativedelta import relativedelta

from odoo import api, fields, models


class RentalDemo(models.AbstractModel):
    _name = 'rental.demo'
    _description = 'Property Rental Demo Data'

    def _ref(self, xmlid):
        return self.env.ref(f'property_rental.{xmlid}')

    @api.model
    def _invoice_until_today(self, contract):
        today = fields.Date.context_today(self)
        moves = self.env['account.move']
        while contract.next_invoice_date <= min(today, contract.end_date):
            moves |= contract._create_rent_invoice()
        return moves

    @api.model
    def _pay(self, invoices, collector, journal, amount=None, days_late=3):
        today = fields.Date.context_today(self)
        for index, invoice in enumerate(invoices):
            vals = {
                'payment_date': min(invoice.invoice_date + relativedelta(days=days_late + index % 4), today),
                'journal_id': journal.id,
                'rental_received_by_id': collector.id,
            }
            if amount is not None:
                vals['amount'] = amount
            self.env['account.payment.register'].with_context(
                active_model='account.move', active_ids=invoice.ids,
            ).create(vals).action_create_payments()

    @api.model
    def _load_scenarios(self):
        company = self.env.company
        Journal = self.env['account.journal']
        cash = Journal.search([('type', '=', 'cash'), ('company_id', '=', company.id)], limit=1)
        if not cash:
            cash = Journal.create({'name': 'Cash', 'type': 'cash', 'code': 'CSH', 'company_id': company.id})
        bank = Journal.search(
            [('type', '=', 'bank'), ('company_id', '=', company.id)], limit=1) or cash
        admin = self.env.ref('base.user_admin')
        collector = self._ref('demo_user_collector')
        manager = self._ref('demo_user_manager')

        # Payments of the first demo file: spread them between the staff members.
        staff = [collector, admin, manager]
        old_payments = self.env['account.payment'].search(
            [('rental_contract_id', '!=', False)], order='date, id')
        for index, payment in enumerate(old_payments):
            payment.rental_received_by_id = staff[index % 3]

        # 1. Expired lease, deposit refunded with a deduction.
        imran = self._ref('demo_contract_mirpur_expired')
        imran.action_start()
        self._pay(self._invoice_until_today(imran), collector, cash)
        imran.action_invoice_deposit()
        self._pay(imran.deposit_invoice_id, manager, bank, days_late=0)
        imran.action_expire()
        self.env['rental.deposit.refund'].create({
            'contract_id': imran.id,
            'deduction_amount': 3500,
            'deduction_reason': 'Broken window glass and repainting of the bedroom',
        }).action_refund()
        self.env['account.payment.register'].with_context(
            active_model='account.move', active_ids=imran.deposit_refund_id.ids,
        ).create({'journal_id': bank.id}).action_create_payments()

        # 2. Lease cancelled before it started; the flat is now under maintenance.
        self._ref('demo_contract_bashundhara_cancelled').action_cancel()
        self._ref('demo_property_bashundhara').action_set_maintenance()

        # 3. Renewal: the first year is fully paid, the renewal started last month.
        school_old = self._ref('demo_contract_agrabad_old')
        school_old.action_start()
        self._pay(self._invoice_until_today(school_old), admin, bank)
        school_old.action_invoice_deposit()
        self._pay(school_old.deposit_invoice_id, admin, bank, days_late=1)
        renewal = self.env['rental.contract.renew'].create({'contract_id': school_old.id})
        renewal.increase_percent = 8  # like a user changing it in the wizard
        new_contract = self.env['rental.contract'].browse(renewal.action_renew()['res_id'])
        new_contract.action_start()  # also expires the old contract
        invoices = self._invoice_until_today(new_contract).sorted('invoice_date')
        self._pay(invoices[:-1], manager, bank)

        # 4. Bad payer: yearly increase applied, a partial payment, overdue months, late fees.
        tanvir = self._ref('demo_contract_gulshan_overdue')
        tanvir.action_start()
        invoices = self._invoice_until_today(tanvir).sorted('invoice_date')
        self._pay(invoices[:-3], collector, cash, days_late=6)
        self._pay(invoices[-3], collector, cash, amount=invoices[-3].amount_total / 2, days_late=10)
        tanvir.action_invoice_deposit()  # invoiced, never paid
        self.env['rental.meter.reading'].create([
            {'contract_id': tanvir.id, 'meter_type': 'electricity', 'current_reading': 8920,
             'date': fields.Date.context_today(self)},
            {'contract_id': tanvir.id, 'meter_type': 'water', 'current_reading': 1395,
             'date': fields.Date.context_today(self)},
        ])

        # 5. Good payer whose lease ends in about 45 days.
        sadia = self._ref('demo_contract_sylhet_ending')
        sadia.action_start()
        self._pay(self._invoice_until_today(sadia), collector, bank, days_late=0)
        sadia.action_invoice_deposit()
        self._pay(sadia.deposit_invoice_id, collector, bank, days_late=0)

        # Run the daily jobs once: late fees, overdue emails, renewal reminders.
        self.env['rental.contract']._cron_apply_late_fees()
        self.env['rental.contract']._cron_expire_and_remind()

    @api.model
    def _load_currency_scenario(self):
        """A lease in a foreign currency (USD, or EUR when the company already uses USD)."""
        company = self.env.company
        today = fields.Date.context_today(self)
        code = 'EUR' if company.currency_id.name == 'USD' else 'USD'
        foreign = self.env['res.currency'].with_context(active_test=False).search([('name', '=', code)], limit=1)
        foreign.active = True
        # Rates are "foreign units per 1 company unit". For BDT: 1 USD = 120 BDT three months ago, 122 since last week.
        per_company_unit = {'BDT': (1 / 120, 1 / 122)}.get(company.currency_id.name, (0.92, 0.90))
        Rate = self.env['res.currency.rate']
        for date, rate in (
            (today.replace(day=1) - relativedelta(months=3), per_company_unit[0]),
            # A rate applies from the day after its date, so date the latest one a week ago.
            (today - relativedelta(days=7), per_company_unit[1]),
        ):
            if not Rate.search_count([('currency_id', '=', foreign.id), ('name', '=', date), ('company_id', '=', company.id)]):
                Rate.create({'currency_id': foreign.id, 'name': date, 'rate': rate, 'company_id': company.id})

        tenant = self.env['res.partner'].create({
            'name': 'Nordic Green Energy AB',
            'is_company': True,
            'email': 'bd-office@nordicgreen.example.com',
            'country_id': self.env.ref('base.se').id,
        })
        prop = self.env['rental.property'].create({
            'name': 'Baridhara Diplomatic Residence',
            'property_type': 'house',
            'owner_id': self.env.ref('property_rental.demo_owner_karim').id,
            'manager_id': self.env.ref('property_rental.demo_user_manager').id,
            'currency_id': foreign.id,
            'rent_amount': 2500,
            'deposit_amount': 5000,
            'street': 'Road 8, Baridhara Diplomatic Zone',
            'city': 'Dhaka',
            'country_id': self.env.ref('base.bd').id,
            'area': 4200,
            'bedrooms': 5,
            'bathrooms': 5,
            'furnishing': 'full',
            'tag_ids': [fields.Command.set([
                self.env.ref(f'property_rental.{tag}').id
                for tag in ('tag_security', 'tag_generator', 'tag_parking', 'tag_pool', 'tag_gym')
            ])],
            'image_1920': self.env.ref('property_rental.demo_property_family_house').image_1920,
        })
        contract = self.env['rental.contract'].create({
            'property_id': prop.id,
            'tenant_id': tenant.id,
            'start_date': today.replace(day=1) - relativedelta(months=3),
            'end_date': today.replace(day=1) + relativedelta(months=21, days=-1),
            'notes': '<p>Rent is paid in US dollars by bank transfer from the head office.</p>',
        })
        contract.action_start()
        invoices = self._invoice_until_today(contract).sorted('invoice_date')
        bank = self.env['account.journal'].search(
            [('type', '=', 'bank'), ('company_id', '=', company.id)], limit=1)
        self._pay(invoices[:-1], self.env.ref('base.user_admin'), bank, days_late=2)
        contract.action_invoice_deposit()
        self._pay(contract.deposit_invoice_id, self.env.ref('base.user_admin'), bank, days_late=0)

    @api.model
    def _finalize(self):
        """Demo records are created by OdooBot: hand them over to the administrator."""
        root, admin = self.env.ref('base.user_root'), self.env.ref('base.user_admin')
        self = self.with_context(tracking_disable=True)
        self.env['rental.property'].with_context(active_test=False).search(
            [('manager_id', 'in', (root.id, False))]).manager_id = admin
        self.env['rental.maintenance.request'].search([('user_id', 'in', (root.id, False))]).user_id = admin
