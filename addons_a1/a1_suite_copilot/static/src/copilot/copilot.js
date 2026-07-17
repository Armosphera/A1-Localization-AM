/** @odoo-module **/

import { Component, onWillStart, useRef, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";
import { standardActionServiceProps } from "@web/webclient/actions/action_service";

export class A1CopilotWorkspace extends Component {
    static template = "a1_suite_copilot.Workspace";
    static props = { ...standardActionServiceProps };

    setup() {
        this.notification = useService("notification");
        this.orm = useService("orm");
        this.messageEnd = useRef("messageEnd");
        this.state = useState({
            busy: false,
            capability: "legal.answer",
            conversation: null,
            input: "",
            isOwner: false,
            lastDataText: "",
            messages: [],
            status: null,
        });
        onWillStart(() => this.bootstrap());
    }

    get available() {
        return Boolean(this.state.status?.available);
    }

    get placeholder() {
        if (this.state.capability === "legal.answer") {
            return _t("Ask an Armenian legal or tax question");
        }
        if (this.state.capability === "armsoft.trace_document") {
            return _t("Enter an Armsoft document number or source identity");
        }
        if (this.state.capability === "armsoft.reconcile") {
            return _t("Optional run identity");
        }
        return _t("No input is required for this request");
    }

    get inputRequired() {
        return ["legal.answer", "armsoft.trace_document"].includes(this.state.capability);
    }

    async bootstrap() {
        this.state.busy = true;
        try {
            const data = await this.orm.call("a1.copilot.conversation", "a1_copilot_bootstrap", []);
            this.state.conversation = data.conversation;
            this.state.messages = data.messages || [];
            this.state.isOwner = Boolean(data.is_owner);
            this.state.status = data.status;
            if (!this.state.isOwner && this.state.capability !== "legal.answer") {
                this.state.capability = "legal.answer";
            }
        } catch (error) {
            this.notification.add(error.data?.message || _t("A1 Copilot could not be opened."), {
                type: "danger",
            });
        } finally {
            this.state.busy = false;
        }
    }

    async newConversation() {
        if (this.state.busy) {
            return;
        }
        this.state.busy = true;
        try {
            this.state.conversation = await this.orm.call(
                "a1.copilot.conversation",
                "a1_copilot_new_conversation",
                []
            );
            this.state.messages = [];
            this.state.lastDataText = "";
            this.state.input = "";
        } catch (error) {
            this.notification.add(error.data?.message || _t("A new conversation could not be created."), {
                type: "danger",
            });
        } finally {
            this.state.busy = false;
        }
    }

    async send() {
        const input = this.state.input.trim();
        if (this.state.busy || !this.state.conversation || (this.inputRequired && !input)) {
            return;
        }
        this.state.busy = true;
        try {
            const response = await this.orm.call("a1.copilot.conversation", "a1_copilot_ask", [
                this.state.conversation.id,
                this.state.capability,
                input,
            ]);
            this.state.conversation = response.conversation;
            this.state.messages.push(...response.messages);
            this.state.lastDataText = JSON.stringify(response.result.data, null, 2);
            this.state.input = "";
            requestAnimationFrame(() => this.messageEnd.el?.scrollIntoView({ behavior: "smooth" }));
        } catch (error) {
            this.notification.add(error.data?.message || _t("The copilot request failed."), {
                type: "danger",
            });
        } finally {
            this.state.busy = false;
        }
    }

    async requestSync() {
        if (
            this.state.busy ||
            !this.state.isOwner ||
            !window.confirm(_t("Queue a read-only Armsoft synchronization now?"))
        ) {
            return;
        }
        this.state.busy = true;
        try {
            const result = await this.orm.call(
                "a1.copilot.conversation",
                "a1_copilot_request_sync",
                [true, `copilot-${Date.now()}`]
            );
            this.notification.add(
                result.created ? _t("Synchronization queued") : _t("Synchronization is already queued"),
                { type: "success" }
            );
        } catch (error) {
            this.notification.add(error.data?.message || _t("Synchronization could not be queued."), {
                type: "danger",
            });
        } finally {
            this.state.busy = false;
        }
    }

    onKeydown(event) {
        if ((event.ctrlKey || event.metaKey) && event.key === "Enter") {
            event.preventDefault();
            this.send();
        }
    }
}

registry.category("actions").add("a1_suite_copilot.Workspace", A1CopilotWorkspace);
