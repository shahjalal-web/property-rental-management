from dateutil.relativedelta import relativedelta

from odoo import fields
from odoo.exceptions import UserError, ValidationError
from odoo.tests import tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon


@tagged('post_install', '-at_install')
class TestPropertyRental(AccountTestInvoicingCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # The accounting test user must also be a property rental manager.
        cls.env.user.group_ids |= cls.env.ref('property_rental.group_rental_manager')
        cls.today = fields.Date.today()
        cls.property = cls.env['rental.property'].create({
            'name': 'Test Flat',
            'rent_amount': 1000,
            'deposit_amount': 2000,
            'management_fee_percent': 10,
            'owner_id': cls.partner_b.id,
        })
        cls.tenant = cls.partner_a

    def _contract(self, start=None, months=12, **vals):
        start = start or self.today.replace(day=1)
        return self.env['rental.contract'].create({
            'property_id': self.property.id,
            'tenant_id': self.tenant.id,
            'start_date': start,
            'end_date': start + relativedelta(months=months, days=-1),
            **vals,
        })

    # ---- Contract workflow ------------------------------------------------
    def test_start_marks_property_rented(self):
        contract = self._contract()
        self.assertEqual(contract.rent_amount, 1000, 'Rent comes from the property')
        self.assertEqual(contract.duration_months, 12)
        contract.action_start()
        self.assertEqual(self.property.state, 'rented')
        self.assertEqual(self.property.current_tenant_id, self.tenant)
        contract.action_expire()
        self.assertEqual(self.property.state, 'available')
        self.assertFalse(self.property.current_tenant_id)

    def test_no_double_rent(self):
        self._contract().action_start()
        with self.assertRaises(UserError):
            self._contract().action_start()

    def test_end_before_start_rejected(self):
        with self.assertRaises(ValidationError):
            self._contract(months=0)

    def test_running_contract_cannot_be_deleted(self):
        contract = self._contract()
        contract.action_start()
        with self.assertRaises(UserError):
            contract.unlink()

    # ---- Invoicing -----------------------------------------------------------
    def test_cron_catches_up_monthly_invoices(self):
        contract = self._contract(start=self.today.replace(day=1) - relativedelta(months=2))
        contract.action_start()
        self.env['rental.contract']._cron_generate_invoices()
        rent_invoices = contract.invoice_ids.filtered(lambda m: m.rental_invoice_type == 'rent')
        self.assertEqual(len(rent_invoices), 3, 'Two past months and the current month')
        self.assertTrue(all(m.state == 'posted' for m in rent_invoices))
        self.assertEqual(sum(rent_invoices.mapped('amount_untaxed')), 3000)
        self.assertEqual(contract.next_invoice_date, self.today.replace(day=1) + relativedelta(months=1))
        # Running the cron again the same day creates nothing new.
        self.env['rental.contract']._cron_generate_invoices()
        self.assertEqual(len(contract.invoice_ids), 3)

    def test_meter_readings_added_to_invoice(self):
        contract = self._contract()
        contract.action_start()
        self.env['rental.meter.reading'].create({
            'contract_id': contract.id, 'meter_type': 'electricity',
            'previous_reading': 100, 'current_reading': 100, 'unit_price': 10,
        })
        second = self.env['rental.meter.reading'].create({
            'contract_id': contract.id, 'meter_type': 'electricity', 'current_reading': 150,
        })
        self.assertEqual(second.previous_reading, 100, 'Previous reading is taken from the last one')
        self.assertEqual(second.amount, 500)
        invoice = contract._create_rent_invoice()
        self.assertEqual(invoice.amount_untaxed, 1500)
        self.assertEqual(second.invoice_id, invoice)

    def test_yearly_escalation(self):
        contract = self._contract(start=self.today.replace(day=1) - relativedelta(years=1), months=24,
                                  escalation_percent=10)
        contract.action_start()
        contract.next_invoice_date = contract.start_date + relativedelta(years=1)
        contract._create_rent_invoice()
        self.assertEqual(contract.rent_amount, 1100)

    def test_late_fee_on_overdue_invoice(self):
        contract = self._contract(start=self.today.replace(day=1) - relativedelta(months=1),
                                  late_fee_percent=5, grace_days=0)
        contract.action_start()
        # The first period started last month, so its invoice is already past due.
        invoice = contract._create_rent_invoice()
        self.assertLess(invoice.invoice_date_due, self.today)
        self.env['rental.contract']._cron_apply_late_fees()
        fee = contract.invoice_ids.filtered(lambda m: m.rental_invoice_type == 'late_fee')
        self.assertEqual(len(fee), 1)
        self.assertEqual(fee.amount_untaxed, 50)
        self.assertTrue(invoice.rental_late_fee_applied)
        self.env['rental.contract']._cron_apply_late_fees()
        self.assertEqual(len(contract.invoice_ids.filtered(lambda m: m.rental_invoice_type == 'late_fee')), 1,
                         'The late fee is charged only once')

    # ---- Deposit, renewal, expiry ----------------------------------------------
    def test_deposit_refund_with_deduction(self):
        contract = self._contract()
        contract.action_start()
        contract.action_invoice_deposit()
        self.assertEqual(contract.deposit_state, 'invoiced')
        wizard = self.env['rental.deposit.refund'].create({
            'contract_id': contract.id, 'deduction_amount': 300, 'deduction_reason': 'Broken window',
        })
        wizard.action_refund()
        self.assertEqual(contract.deposit_refund_id.move_type, 'out_refund')
        self.assertEqual(contract.deposit_refund_id.amount_untaxed, 1700)
        self.assertEqual(contract.deposit_state, 'refunded')

    def test_renewal_takes_over(self):
        contract = self._contract(escalation_percent=5)
        contract.action_start()
        wizard = self.env['rental.contract.renew'].create({'contract_id': contract.id})
        self.assertEqual(wizard.new_rent, 1050)
        action = wizard.action_renew()
        renewal = self.env['rental.contract'].browse(action['res_id'])
        self.assertEqual(renewal.state, 'draft')
        self.assertEqual(renewal.start_date, contract.end_date + relativedelta(days=1))
        renewal.action_start()
        self.assertEqual(contract.state, 'expired')
        self.assertEqual(self.property.current_contract_id, renewal)

    def test_cron_expires_ended_contracts(self):
        contract = self._contract(start=self.today - relativedelta(months=13))
        contract.action_start()
        self.env['rental.contract']._cron_expire_and_remind()
        self.assertEqual(contract.state, 'expired')
        self.assertEqual(self.property.state, 'available')

    def test_owner_statement_and_dashboard(self):
        contract = self._contract()
        contract.action_start()
        contract._create_rent_invoice()
        statement = self.env['rental.owner.statement'].create({
            'owner_id': self.partner_b.id,
            'date_from': self.today.replace(day=1),
            'date_to': self.today.replace(day=1) + relativedelta(months=1, days=-1),
        })
        lines = statement._get_statement_lines()
        self.assertEqual(len(lines), 1)
        self.assertEqual(lines[0]['invoiced'], 1000)
        data = self.env['rental.property'].get_rental_dashboard_data()
        self.assertEqual(data['rented'], 1)
        self.assertEqual(len(data['months']), 6)

    # ---- Payments ---------------------------------------------------------
    def test_payment_linked_to_contract_with_collector(self):
        contract = self._contract()
        contract.action_start()
        first = contract._create_rent_invoice()
        contract._create_rent_invoice()
        self.assertEqual(contract.amount_invoiced, 2000)
        self.assertEqual(contract.amount_due, 2000)

        collector = self.env['res.users'].create({'name': 'Rent Collector', 'login': 'collector'})
        self.env['account.payment.register'].with_context(
            active_model='account.move', active_ids=first.ids,
        ).create({'rental_received_by_id': collector.id}).action_create_payments()

        payment = contract.payment_ids
        self.assertEqual(len(payment), 1)
        self.assertEqual(payment.rental_received_by_id, collector)
        self.assertEqual(payment.partner_id, self.tenant, 'Paid by the tenant')
        self.assertEqual(contract.amount_received, 1000)
        self.assertEqual(contract.amount_due, 1000)
        self.assertEqual(contract.payment_count, 1)
        self.assertEqual(self.tenant.rental_amount_received, 1000)
        self.assertEqual(self.tenant.rental_amount_due, 1000)

        data = self.env['rental.property'].get_rental_dashboard_data()
        self.assertEqual(data['payments_count'], 1)
        self.assertEqual(data['collection_rate'], 50)
        self.assertEqual([t['id'] for t in data['tenants']], [self.tenant.id])
        self.assertTrue(data['tenants'][0]['has_due'])

    # ---- Multi-currency ---------------------------------------------------
    def test_lease_in_foreign_currency(self):
        company_currency = self.env.company.currency_id
        self.assertEqual(self.property.currency_id, company_currency, 'Defaults to the company currency')

        # Default test rates: 1 company unit = 2 foreign units
        foreign = self.setup_other_currency('EUR' if company_currency.name != 'EUR' else 'GBP')
        prop = self.env['rental.property'].create({
            'name': 'Embassy House',
            'currency_id': foreign.id,
            'rent_amount': 1000,
            'owner_id': self.partner_b.id,
        })
        contract = self._contract(property_id=prop.id)
        self.assertEqual(contract.currency_id, foreign, 'The lease follows the property currency')
        contract.action_start()
        invoice = contract._create_rent_invoice()
        self.assertEqual(invoice.currency_id, foreign)
        self.assertEqual(invoice.amount_total, 1000)
        self.assertEqual(invoice.amount_total_signed, 500, 'Converted to the company currency')

        self.env['account.payment.register'].with_context(
            active_model='account.move', active_ids=invoice.ids,
        ).create({}).action_create_payments()
        self.assertEqual(contract.amount_received, 1000, 'Lease totals stay in the lease currency')
        self.assertEqual(self.tenant.rental_amount_received, 500, 'Tenant totals are in the company currency')

        data = self.env['rental.property'].get_rental_dashboard_data()
        self.assertEqual(data['foreign_count'], 1)
        statement = self.env['rental.owner.statement'].create({
            'owner_id': self.partner_b.id,
            'date_from': invoice.invoice_date,
            'date_to': invoice.invoice_date,
        })
        line = statement._get_statement_lines()[0]
        self.assertEqual(line['invoiced'], 500)
        self.assertEqual(line['original_amount'], 1000)
