# Property Rental Management for Odoo

Manage rental properties end to end inside Odoo: properties, tenants, lease contracts,
automatic monthly rent invoices, late fees, utilities, security deposits, maintenance
requests, a tenant portal and a management dashboard.

**Odoo version:** 20.0 · **License:** LGPL-3 · **Depends on:** `mail`, `account`, `portal`

## Features

| Area | What it does |
|---|---|
| Properties | Photos, amenities, address, specifications, rent, deposit, owner, management fee |
| Leases | Draft → Running → Expired / Cancelled, one running lease per property, renewal wizard |
| Billing | Daily cron creates and posts monthly rent invoices, catches up on missed months |
| Rent increase | Yearly escalation percentage applied on each lease anniversary |
| Utilities | Meter readings (electricity, water, gas) added to the next rent invoice |
| Late fees | Charged after the grace period, once per invoice, with an email reminder |
| Deposit | Deposit invoice, refund with deductions as a credit note |
| Maintenance | Requests with priority, category, assignee and cost; tenants can submit from the portal |
| Portal | `/my/leases`: leases, invoices, agreement PDF, maintenance requests |
| Reports | Lease agreement PDF, owner statement PDF with management fee |
| Payments | Who paid and which staff member received the money, per lease, per tenant and per collector |
| Multi-currency | Leases in any active currency, converted to the company currency in the dashboard and reports |
| Dashboard | OWL client action: occupancy, rent roll, overdue rent, invoiced vs collected, expiring leases |

## Scheduled actions

| Name | Runs | Purpose |
|---|---|---|
| Generate monthly rent invoices | daily | Invoices every running lease whose next invoice date has arrived |
| Expire contracts and renewal reminders | daily | Expires ended leases, schedules a renewal activity 30 days before the end |
| Late fees and overdue reminders | daily | Adds the late fee invoice and emails the tenant |

## Module structure

```
property_rental/
├── controllers/portal.py        tenant portal routes
├── data/                        sequences, amenities, crons, email template, portal card
├── demo/rental_demo.xml         sample owners, tenants, properties, leases, invoices
├── models/                      property, contract, meter reading, maintenance, account.move, res.partner
├── report/rental_reports.xml    lease agreement and owner statement
├── security/                    groups, access rights, multi-company rules
├── static/src/dashboard/        OWL dashboard (JS, XML, SCSS)
├── tests/test_rental.py         automated tests
├── views/                       backend views, portal templates, menus
└── wizard/                      renewal, deposit refund, owner statement
```

## Running the tests

```bash
odoo-bin -c odoo.conf -d <db> --test-tags /property_rental --stop-after-init
```

## Notes

* Rental service products (Monthly Rent, Late Payment Fee, Security Deposit, Utility Charges)
  are created on first use, without taxes. Add taxes if your country requires them.
* Demo images are simple illustrations; replace them with real photos for a public demo.
