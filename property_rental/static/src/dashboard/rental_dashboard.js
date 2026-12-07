import { Component, onWillStart, proxy, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { standardActionServiceProps } from "@web/webclient/actions/action_plugin";

export class RentalDashboard extends Component {
    static template = "property_rental.RentalDashboard";

    props = useProps(standardActionServiceProps);

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.state = proxy({ data: null, loading: true });
        onWillStart(() => this.load());
    }

    async load() {
        this.state.loading = true;
        this.state.data = await this.orm.call("rental.property", "get_rental_dashboard_data", []);
        this.state.loading = false;
    }

    openList(resModel, name, domain, views = [[false, "list"], [false, "form"]]) {
        this.action.doAction({
            type: "ir.actions.act_window",
            name,
            res_model: resModel,
            views,
            domain,
        });
    }

    openProperties(state) {
        const domain = state ? [["state", "=", state]] : [];
        this.openList("rental.property", _t("Properties"), domain, [
            [false, "kanban"],
            [false, "list"],
            [false, "form"],
        ]);
    }

    openRunningContracts() {
        this.openList("rental.contract", _t("Running Contracts"), [["state", "=", "running"]]);
    }

    openOverdue() {
        const today = luxon.DateTime.now().toISODate();
        this.openList("account.move", _t("Overdue Rent"), [
            ["rental_invoice_type", "in", ["rent", "late_fee"]],
            ["state", "=", "posted"],
            ["payment_state", "in", ["not_paid", "partial"]],
            ["invoice_date_due", "<", today],
        ]);
    }

    openPayments() {
        this.action.doAction("property_rental.rental_payment_action");
    }

    openDue() {
        this.openList("account.move", _t("Unpaid Rent"), [
            ["rental_invoice_type", "in", ["rent", "late_fee"]],
            ["state", "=", "posted"],
            ["payment_state", "in", ["not_paid", "partial"]],
        ]);
    }

    openTenant(partnerId) {
        this.openList("rental.contract", _t("Lease Contracts"), [["tenant_id", "=", partnerId]]);
    }

    openMaintenance() {
        this.openList("rental.maintenance.request", _t("Open Maintenance Requests"),
            [["state", "in", ["new", "in_progress"]]],
            [[false, "kanban"], [false, "list"], [false, "form"]]);
    }

    openContract(id) {
        this.action.doAction({
            type: "ir.actions.act_window",
            res_model: "rental.contract",
            res_id: id,
            views: [[false, "form"]],
        });
    }
}

registry.category("actions").add("property_rental.dashboard", RentalDashboard);
