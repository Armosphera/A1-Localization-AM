/** @odoo-module **/

import { Component, onWillStart, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";
import { standardActionServiceProps } from "@web/webclient/actions/action_service";

export class A1ArmsoftTraceWorkspace extends Component {
    static template = "a1_suite_armsoft_trace.Workspace";
    static props = { ...standardActionServiceProps };

    setup() {
        this.notification = useService("notification");
        this.orm = useService("orm");
        this.state = useState({
            activeView: "suppliers",
            balances: [],
            busy: false,
            documentNumber: "",
            reconcile: null,
            selectedBalanceKey: null,
            selectedPartnerKey: null,
            status: null,
            trace: null,
            unmapped: null,
        });
        onWillStart(() => this.refresh());
    }

    get available() {
        return Boolean(this.state.status && this.state.status.available !== false);
    }

    get payableBalances() {
        return this.state.balances
            .filter((record) => Number(record.payload?.amount_owed || 0) > 0)
            .sort((left, right) => Number(right.payload.amount_owed) - Number(left.payload.amount_owed));
    }

    get latestPublication() {
        return this.state.status?.latest_publication || null;
    }

    records(entityType) {
        return (this.state.trace?.records || []).filter((record) => record.entity_type === entityType);
    }

    partnerName(balance) {
        return balance.partner_display_label || balance.partner?.full_name || balance.partner?.name || balance.payload?.partner_key || _t("Unknown supplier");
    }

    formatMoney(value, currency = "AMD") {
        const amount = Number(value || 0);
        if (!Number.isFinite(amount)) {
            return "";
        }
        try {
            return new Intl.NumberFormat("hy-AM", {
                style: "currency",
                currency: currency || "AMD",
                maximumFractionDigits: 2,
            }).format(amount);
        } catch {
            return `${amount.toLocaleString("hy-AM")} ${currency || "AMD"}`;
        }
    }

    async refresh() {
        if (this.state.busy) {
            return;
        }
        this.state.busy = true;
        try {
            const status = await this.orm.call("res.users", "a1_armsoft_sync_status", []);
            this.state.status = status;
            if (status.available === false) {
                this.state.balances = [];
                this.state.reconcile = null;
                this.state.unmapped = null;
                return;
            }
            const reconcileRequest = status.latest_publication
                ? this.orm.call("res.users", "a1_armsoft_reconcile", [status.latest_publication.run_id])
                : Promise.resolve(null);
            const [balances, reconcile, unmapped] = await Promise.all([
                this.orm.call("res.users", "a1_armsoft_supplier_balances", [300]),
                reconcileRequest,
                this.orm.call("res.users", "a1_armsoft_unmapped_records", [200]),
            ]);
            this.state.balances = balances.records || [];
            this.state.reconcile = reconcile;
            this.state.unmapped = unmapped;
        } catch (error) {
            this.notification.add(error.data?.message || _t("Armsoft source trace is unavailable."), {
                type: "danger",
            });
        } finally {
            this.state.busy = false;
        }
    }

    async requestSync() {
        if (this.state.busy || !window.confirm(_t("Queue a read-only Armsoft synchronization now?"))) {
            return;
        }
        this.state.busy = true;
        try {
            const result = await this.orm.call("res.users", "a1_armsoft_sync_now", [
                true,
                `manual-${Date.now()}`,
            ]);
            this.notification.add(
                result.created ? _t("Synchronization queued") : _t("Synchronization is already queued"),
                { type: "success" }
            );
            await this.refreshAfterBusy();
        } catch (error) {
            this.notification.add(error.data?.message || _t("Synchronization could not be queued."), {
                type: "danger",
            });
        } finally {
            this.state.busy = false;
        }
    }

    async refreshAfterBusy() {
        this.state.busy = false;
        await this.refresh();
        this.state.busy = true;
    }

    async selectSupplier(balance) {
        const partnerKey = balance.payload?.partner_key;
        if (!partnerKey || this.state.busy) {
            return;
        }
        this.state.busy = true;
        try {
            this.state.trace = await this.orm.call("res.users", "a1_armsoft_trace_supplier", [
                partnerKey,
                500,
                balance.entity_key,
            ]);
            this.state.selectedBalanceKey = balance.entity_key;
            this.state.selectedPartnerKey = partnerKey;
            this.state.documentNumber = "";
        } catch (error) {
            this.notification.add(error.data?.message || _t("Supplier trace could not be loaded."), {
                type: "danger",
            });
        } finally {
            this.state.busy = false;
        }
    }

    async traceDocument() {
        const number = this.state.documentNumber.trim();
        if (!number || this.state.busy) {
            return;
        }
        this.state.busy = true;
        try {
            this.state.trace = await this.orm.call("res.users", "a1_armsoft_trace_document", [
                number,
                500,
            ]);
            this.state.selectedBalanceKey = null;
            this.state.selectedPartnerKey = null;
        } catch (error) {
            this.notification.add(error.data?.message || _t("Document trace could not be loaded."), {
                type: "danger",
            });
        } finally {
            this.state.busy = false;
        }
    }

    async openDocument(record) {
        const reference = record.payload?.source_isn || record.payload?.document_number;
        if (!reference) {
            return;
        }
        this.state.documentNumber = reference;
        await this.traceDocument();
    }

    warehouseName(key) {
        const warehouse = this.records("warehouse").find((record) => record.entity_key === key);
        return warehouse?.payload?.name || key || "";
    }

    setView(view) {
        this.state.activeView = view;
    }
}

registry.category("actions").add("a1_suite_armsoft_trace.Workspace", A1ArmsoftTraceWorkspace);
