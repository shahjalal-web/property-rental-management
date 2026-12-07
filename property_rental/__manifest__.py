{
    'name': 'Property Rental Management',
    'version': '20.0.1.0.0',
    'category': 'Services/Property Rental',
    'summary': 'Properties, tenants, leases, automatic rent invoices, late fees, maintenance and tenant portal',
    'description': """
Property Rental Management
==========================
* Properties with photos, amenities, address, rent and deposit
* Lease contracts: draft, running, expired, renewal wizard
* Automatic monthly rent invoices, yearly rent increase and utility meter billing
* Late fees and overdue reminders by email
* Security deposit invoicing and refund with deductions
* Maintenance requests from staff or from the tenant portal
* Tenant portal: leases, invoices, agreement PDF, maintenance requests
* PDF lease agreement and owner statement with management fee
* Dashboard with occupancy, rent roll, overdue rent and expiring leases
""",
    'author': 'Shah Jalal',
    'website': 'https://github.com/shahjalal-web/property-rental-management',
    'license': 'LGPL-3',
    'depends': ['mail', 'account', 'portal'],
    'data': [
        'security/security.xml',
        'security/ir.access.csv',
        'data/ir_sequence_data.xml',
        'data/rental_property_tag_data.xml',
        'data/ir_cron_data.xml',
        'data/mail_template_data.xml',
        'data/portal_entry_data.xml',
        'report/rental_reports.xml',
        'wizard/wizard_views.xml',
        'views/rental_property_views.xml',
        'views/rental_property_tag_views.xml',
        'views/rental_contract_views.xml',
        'views/rental_maintenance_views.xml',
        'views/res_partner_views.xml',
        'views/account_move_views.xml',
        'views/account_payment_views.xml',
        'views/portal_templates.xml',
        'views/menus.xml',
    ],
    'demo': [
        'demo/rental_demo.xml',
        'demo/rental_demo_scenarios.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'property_rental/static/src/dashboard/**/*',
        ],
    },
    'images': ['static/description/banner.png'],
    'application': True,
    'installable': True,
}
