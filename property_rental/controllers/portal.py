from odoo import http
from odoo.http import request

from odoo.addons.portal.controllers.portal import CustomerPortal


class RentalPortal(CustomerPortal):

    # ---- Helpers -----------------------------------------------------------
    def _rental_tenant_domain(self):
        partner = request.env.user.partner_id
        return [('tenant_id', 'child_of', [partner.commercial_partner_id.id]), ('state', '!=', 'cancelled')]

    def _rental_get_contract(self, contract_id):
        """Return the contract (sudo) only if it belongs to the logged-in tenant."""
        contract = request.env['rental.contract'].sudo().search(
            [('id', '=', contract_id)] + self._rental_tenant_domain(), limit=1,
        )
        return contract

    def _prepare_portal_counter_values(self, counter):
        if counter == 'rental_lease_count':
            return 'rental.contract', self._rental_tenant_domain(), 'sudo'
        return super()._prepare_portal_counter_values(counter)

    # ---- Pages ---------------------------------------------------------------
    @http.route(['/my/leases'], type='http', auth='user', website=True)
    def portal_my_leases(self, **kw):
        contracts = request.env['rental.contract'].sudo().search(self._rental_tenant_domain())
        values = self._prepare_portal_layout_values()
        values.update({'contracts': contracts, 'page_name': 'rental_leases'})
        return request.render('property_rental.portal_my_leases', values)

    @http.route(['/my/leases/<int:contract_id>'], type='http', auth='user', website=True)
    def portal_lease_page(self, contract_id, report_type=None, download=False, submitted=False, **kw):
        contract = self._rental_get_contract(contract_id)
        if not contract:
            return request.redirect('/my/leases')
        if report_type in ('html', 'pdf'):
            return self._show_report(
                model=contract, report_type=report_type,
                report_ref='property_rental.action_report_lease_agreement', download=download,
            )
        values = self._prepare_portal_layout_values()
        values.update({
            'contract': contract,
            'invoices': contract.invoice_ids.filtered(lambda m: m.state == 'posted'),
            'requests': contract.maintenance_request_ids,
            'page_name': 'rental_lease',
            'submitted': submitted,
            'categories': request.env['rental.maintenance.request']._fields['category'].selection,
        })
        return request.render('property_rental.portal_lease_page', values)

    @http.route(['/my/leases/<int:contract_id>/maintenance'], type='http', auth='user',
                website=True, methods=['POST'])
    def portal_lease_maintenance(self, contract_id, title='', description='', category='other', **kw):
        contract = self._rental_get_contract(contract_id)
        if not contract or contract.state != 'running' or not title.strip():
            return request.redirect('/my/leases/%s' % contract_id)
        categories = dict(request.env['rental.maintenance.request']._fields['category'].selection)
        maintenance = request.env['rental.maintenance.request'].sudo().create({
            'title': title.strip()[:200],
            'description': description,
            'category': category if category in categories else 'other',
            'property_id': contract.property_id.id,
            'contract_id': contract.id,
            'tenant_id': request.env.user.partner_id.id,
            'user_id': contract.manager_id.id,
            'source': 'portal',
        })
        maintenance.message_post(
            body=request.env._('Request submitted from the tenant portal.'),
            author_id=request.env.user.partner_id.id,
        )
        return request.redirect('/my/leases/%s?submitted=1' % contract_id)
