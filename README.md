# Property Rental Management for Odoo 20

A complete property rental solution for Odoo: properties, tenants, lease contracts,
automatic monthly rent invoices, late fees, utility billing, security deposits,
maintenance requests, a tenant portal and a management dashboard.

| | |
|---|---|
| **Odoo version** | 20.0 (this branch) |
| **Edition** | Community and Enterprise |
| **License** | LGPL-3 |
| **Depends on** | `mail`, `account`, `portal` |

## Highlights

- **Dashboard**: occupancy, monthly rent roll, rent received vs. due, overdue rent, rent by tenant, leases ending soon
- **Lease contracts**: draft → running → expired / cancelled, renewal wizard with rent increase, calendar view
- **Automatic billing**: a daily job posts monthly rent invoices, catches up on missed months and applies yearly increases
- **Utilities**: electricity, water and gas meter readings billed on the next rent invoice
- **Late fees**: charged after a grace period, with an overdue reminder email
- **Payments**: who paid and which staff member received the money, per lease and per tenant
- **Security deposit**: invoice, hold, refund with deductions as a credit note
- **Maintenance**: kanban board with priority, cost and assignee; tenants can report problems from the portal
- **Tenant portal**: leases, invoices, agreement PDF download, maintenance requests
- **PDF reports**: lease agreement and owner statement with management fee
- **Multi-currency**: rent a property in USD, EUR or any active currency; reports and the dashboard convert to the company currency
- Access groups, multi-company rules, demo data and automated tests

## Screenshots

### Dashboard
Occupancy, rent roll, rent received vs. due, overdue rent, leases ending soon and rent by tenant.

![Dashboard](screenshots/dashboard.png)

### Properties
![Properties](screenshots/properties_kanban.png)

### Lease contracts
![Lease contracts](screenshots/contracts_list.png)

A lease with overdue rent: yearly increase, late fees and every payment with who paid and who received it.

![Lease payments](screenshots/contract_payments.png)

Utility meter readings billed on the next rent invoice.

![Utilities](screenshots/contract_utilities.png)

A lease in US dollars inside a company that works in Bangladeshi taka.

![Foreign currency lease](screenshots/contract_foreign_currency.png)

Renewal wizard with a suggested rent increase.

![Renewal](screenshots/renew_wizard.png)

### Tenants
![Tenants](screenshots/tenants.png)

### Rent payments by staff member
![Rent payments](screenshots/rent_payments_by_collector.png)

### Maintenance requests
![Maintenance](screenshots/maintenance_kanban.png)

### Tenant portal
![My leases](screenshots/portal_my_leases.png)

![Lease page](screenshots/portal_lease.png)

### PDF reports
| Lease agreement | Owner statement |
|---|---|
| ![Lease agreement](screenshots/lease_agreement.png) | ![Owner statement](screenshots/owner_statement.png) |

See [property_rental/README.md](property_rental/README.md) for the full feature list and module structure.

## Installation

1. Copy the `property_rental` folder into a directory listed in your `addons_path`.
2. Restart Odoo.
3. Go to **Apps → Update Apps List**, search for *Property Rental Management* and click **Activate**.
4. Give users the *Property Rental / User* or *Administrator* access right.

On Odoo.sh, add this repository as a submodule or copy the module into your project repository.

## Multi-currency

Each property has a currency, the company currency by default. Leases and their invoices use the
property currency, and Odoo converts them to the company currency with the exchange rate of the
invoice date.

1. **Accounting / Invoicing → Configuration → Currencies**: activate the currency (e.g. USD) and enter its rates.
2. Open a property and choose its **Currency**. The field is shown once more than one currency is active.
3. New leases of that property are in that currency: rent invoices, late fees, deposit and refunds.

The dashboard, tenant totals and owner statements are always in the company currency. Lease totals
stay in the lease currency.

## Running the tests

```bash
odoo-bin -c odoo.conf -d <database> -i property_rental --test-tags /property_rental --stop-after-init
```

## Author

**Shah Jalal**: Odoo developer. Available for custom Odoo modules, reports and integrations.
