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
- Access groups, multi-company rules, demo data and automated tests

See [property_rental/README.md](property_rental/README.md) for the full feature list and module structure.

## Installation

1. Copy the `property_rental` folder into a directory listed in your `addons_path`.
2. Restart Odoo.
3. Go to **Apps → Update Apps List**, search for *Property Rental Management* and click **Activate**.
4. Give users the *Property Rental / User* or *Administrator* access right.

On Odoo.sh, add this repository as a submodule or copy the module into your project repository.

## Running the tests

```bash
odoo-bin -c odoo.conf -d <database> -i property_rental --test-tags /property_rental --stop-after-init
```

## Author

**Shah Jalal**: Odoo developer. Available for custom Odoo modules, reports and integrations.
