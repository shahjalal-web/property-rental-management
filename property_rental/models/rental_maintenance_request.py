from odoo import api, fields, models


class RentalMaintenanceRequest(models.Model):
    _name = 'rental.maintenance.request'
    _description = 'Maintenance Request'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'priority desc, request_date desc, id desc'

    name = fields.Char(string='Reference', readonly=True, copy=False, default='New')
    title = fields.Char(string='Subject', required=True, tracking=True)
    description = fields.Text()
    property_id = fields.Many2one('rental.property', required=True, tracking=True, index=True)
    contract_id = fields.Many2one(
        'rental.contract', domain="[('property_id', '=', property_id)]",
    )
    tenant_id = fields.Many2one('res.partner', string='Reported By')
    company_id = fields.Many2one(related='property_id.company_id', store=True)
    currency_id = fields.Many2one(related='company_id.currency_id')
    user_id = fields.Many2one(
        'res.users', string='Assigned To', tracking=True,
        default=lambda self: self.env.user,
    )
    priority = fields.Selection(
        [('0', 'Low'), ('1', 'Normal'), ('2', 'High'), ('3', 'Urgent')], default='1',
    )
    state = fields.Selection(
        [
            ('new', 'New'),
            ('in_progress', 'In Progress'),
            ('done', 'Done'),
            ('cancelled', 'Cancelled'),
        ],
        string='Status', default='new', required=True, tracking=True, group_expand=True,
    )
    category = fields.Selection(
        [
            ('plumbing', 'Plumbing'),
            ('electrical', 'Electrical'),
            ('appliance', 'Appliance'),
            ('structural', 'Structural'),
            ('cleaning', 'Cleaning'),
            ('other', 'Other'),
        ],
        default='other',
    )
    request_date = fields.Datetime(default=fields.Datetime.now, readonly=True)
    done_date = fields.Datetime(readonly=True)
    cost = fields.Monetary()
    source = fields.Selection([('backend', 'Staff'), ('portal', 'Tenant Portal')], default='backend', readonly=True)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code('rental.maintenance.request') or 'New'
        return super().create(vals_list)

    @api.onchange('contract_id')
    def _onchange_contract_id(self):
        if self.contract_id:
            self.tenant_id = self.contract_id.tenant_id

    def action_start(self):
        self.state = 'in_progress'

    def action_done(self):
        self.write({'state': 'done', 'done_date': fields.Datetime.now()})

    def action_cancel(self):
        self.state = 'cancelled'
