"""Hybrid A1 Agent harness: natural-language planning plus typed tool execution."""

from __future__ import annotations

import re
from typing import Any, Protocol

from .contracts import AgentContext, AgentResponse
from .gateway_client import GatewayDenied, GatewayProtocolError, GatewayUnavailable
from .planner import AgentPlan, detect_locale, plan_message

IDEMPOTENCY_KEY = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:@/-]{1,127}\Z")
OWNER_CAPABILITIES = frozenset(
    {
        "armsoft.sync_status",
        "armsoft.supplier_balances",
        "armsoft.trace_document",
        "armsoft.reconcile",
        "armsoft.unmapped_records",
        "task.armsoft_sync",
    }
)


class Gateway(Protocol):
    def call(
        self,
        capability: str,
        payload: dict[str, Any],
        *,
        company_id: int,
        actor_id: int,
        role: str,
        channel: str,
    ) -> tuple[str, dict[str, Any]]: ...


def _localized(locale: str, english: str, armenian: str, russian: str, arabic: str) -> str:
    if locale == "hy_AM":
        return armenian
    if locale == "ru_RU":
        return russian
    if locale == "ar":
        return arabic
    return english


def _result_summary(plan: AgentPlan, result: dict[str, Any]) -> str:
    capability = plan.capability
    if capability == "legal.answer":
        return result["display_text"]
    data = result["data"]
    if capability == "copilot.status":
        ready = data.get("ready") is True
        return _localized(
            plan.locale,
            "A1 Copilot is ready." if ready else "A1 Copilot is only partially available.",
            "A1 Copilot-ը պատրաստ է։" if ready else "A1 Copilot-ը հասանելի է միայն մասամբ։",
            "A1 Copilot готов." if ready else "A1 Copilot доступен лишь частично.",
            "A1 Copilot جاهز." if ready else "A1 Copilot متاح جزئياً فقط.",
        )
    if capability == "armsoft.sync_status":
        available = isinstance(data.get("latest_publication"), dict)
        return _localized(
            plan.locale,
            "The latest reconciled Armsoft publication is available." if available else "No reconciled Armsoft publication is available.",
            "Armsoft-ի վերջին հաշտեցված հրապարակումը հասանելի է։" if available else "Armsoft-ի հաշտեցված հրապարակում դեռ չկա։",
            "Последняя сверенная публикация Armsoft доступна." if available else "Сверенная публикация Armsoft отсутствует.",
            "أحدث إصدار مطابق من Armsoft متاح." if available else "لا يوجد إصدار مطابق من Armsoft.",
        )
    if capability == "armsoft.supplier_balances":
        records = data.get("records")
        count = len(records) if isinstance(records, list) else 0
        return _localized(
            plan.locale,
            f"Loaded {count} supplier payable balance record(s).",
            f"Բեռնվել է մատակարարներին վճարման ենթակա գումարների {count} գրառում։",
            f"Загружено записей задолженности поставщикам: {count}.",
            f"تم تحميل {count} سجل من مستحقات الموردين.",
        )
    if capability == "armsoft.trace_document":
        records = data.get("records")
        count = len(records) if isinstance(records, list) else 0
        return _localized(
            plan.locale,
            f"Loaded {count} exact Armsoft source record(s).",
            f"Բեռնվել է Armsoft-ի աղբյուրի {count} ճշգրիտ գրառում։",
            f"Загружено точных исходных записей Armsoft: {count}.",
            f"تم تحميل {count} سجل مصدر دقيق من Armsoft.",
        )
    if capability == "armsoft.reconcile":
        passed = data.get("passed") is True
        return _localized(
            plan.locale,
            "All Armsoft reconciliation gates passed." if passed else "Armsoft reconciliation has blocking differences.",
            "Armsoft-ի հաշտեցման բոլոր դարպասներն անցել են։" if passed else "Armsoft-ի հաշտեցման ընթացքում կան արգելափակող տարբերություններ։",
            "Все проверки сверки Armsoft пройдены." if passed else "В сверке Armsoft есть блокирующие расхождения.",
            "نجحت جميع بوابات مطابقة Armsoft." if passed else "توجد فروق مانعة في مطابقة Armsoft.",
        )
    if capability == "armsoft.unmapped_records":
        issues = data.get("issues")
        count = len(issues) if isinstance(issues, list) else 0
        return _localized(
            plan.locale,
            f"Loaded {count} unmapped or quarantined record(s).",
            f"Բեռնվել է {count} չկապակցված կամ կարանտինացված գրառում։",
            f"Загружено несопоставленных или карантинных записей: {count}.",
            f"تم تحميل {count} سجل غير مربوط أو معزول.",
        )
    if capability == "task.armsoft_sync":
        queued = data.get("queued") is True
        return _localized(
            plan.locale,
            "The read-only Armsoft synchronization was queued." if queued else "The Armsoft synchronization request was not queued.",
            "Armsoft-ի միայն կարդալու համաժամեցումը հերթագրվել է։" if queued else "Armsoft-ի համաժամեցման հարցումը չի հերթագրվել։",
            "Синхронизация Armsoft в режиме только чтения поставлена в очередь." if queued else "Запрос синхронизации Armsoft не поставлен в очередь.",
            "تمت جدولة مزامنة Armsoft للقراءة فقط." if queued else "لم تتم جدولة طلب مزامنة Armsoft.",
        )
    return plan.summary


def _error(
    plan: AgentPlan,
    *,
    code: str,
    summary: str,
    root_cause_hint: str,
    safe_retry: str,
    stop_condition: str,
) -> AgentResponse:
    return AgentResponse(
        status="error",
        summary=summary,
        next_actions=(safe_retry,),
        plan=plan.public(),
        error={
            "code": code,
            "root_cause_hint": root_cause_hint,
            "safe_retry": safe_retry,
            "stop_condition": stop_condition,
        },
    )


class A1Agent:
    def __init__(self, gateway: Gateway) -> None:
        self.gateway = gateway

    @staticmethod
    def _artifacts(request_id: str, citations: list[dict[str, Any]]) -> tuple[str, ...]:
        artifacts = [f"request_id:{request_id}"]
        for citation in citations:
            source_url = citation.get("source_url")
            if isinstance(source_url, str) and source_url:
                artifacts.append(source_url)
        return tuple(artifacts)

    def _execute(self, plan: AgentPlan, context: AgentContext) -> AgentResponse:
        capability = plan.capability
        if capability is None:
            raise ValueError("A1 Agent executable plan has no capability")
        if capability in OWNER_CAPABILITIES and context.role != "owner":
            return _error(
                plan,
                code="OwnerAccessRequired",
                summary=_localized(
                    plan.locale,
                    "This governed Armsoft capability requires an A1 Copilot Owner.",
                    "Armsoft-ի այս վերահսկվող հնարավորությունը պահանջում է A1 Copilot-ի սեփականատիրոջ դեր։",
                    "Для этой контролируемой функции Armsoft требуется роль владельца A1 Copilot.",
                    "تتطلب وظيفة Armsoft الخاضعة للرقابة هذه دور مالك A1 Copilot.",
                ),
                root_cause_hint="The trusted channel context identifies the current actor as a viewer.",
                safe_retry=_localized(
                    plan.locale,
                    "Ask an authorized A1 Copilot Owner to perform this read-only inspection.",
                    "Խնդրեք A1 Copilot-ի լիազորված սեփականատիրոջը կատարել այս միայն կարդալու ստուգումը։",
                    "Попросите уполномоченного владельца A1 Copilot выполнить эту проверку только для чтения.",
                    "اطلب من مالك A1 Copilot مفوض إجراء هذا الفحص للقراءة فقط.",
                ),
                stop_condition="Do not retry with a self-declared role; identity must come from Odoo or the approved bridge.",
            )
        try:
            request_id, result = self.gateway.call(
                capability,
                plan.payload,
                actor_id=context.actor_id,
                company_id=context.company_id,
                role=context.role,
                channel=context.channel,
            )
        except GatewayUnavailable:
            return _error(
                plan,
                code="GatewayUnavailable",
                summary=_localized(
                    plan.locale,
                    "The local A1 Copilot gateway is unavailable.",
                    "Տեղային A1 Copilot դարպասն անհասանելի է։",
                    "Локальный шлюз A1 Copilot недоступен.",
                    "بوابة A1 Copilot المحلية غير متاحة.",
                ),
                root_cause_hint="The approved Unix socket is missing, unsafe, or not reachable by this local identity.",
                safe_retry=_localized(
                    plan.locale,
                    "Verify the local Copilot service and Unix-socket permissions, then retry once.",
                    "Ստուգեք տեղային Copilot ծառայությունն ու Unix սոկետի թույլտվությունները, ապա կրկնեք մեկ անգամ։",
                    "Проверьте локальную службу Copilot и права Unix-сокета, затем повторите один раз.",
                    "تحقق من خدمة Copilot المحلية وأذونات مقبس Unix، ثم أعد المحاولة مرة واحدة.",
                ),
                stop_condition="Stop if the socket would require public networking or broader filesystem permissions.",
            )
        except GatewayDenied:
            return _error(
                plan,
                code="GatewayDenied",
                summary=_localized(
                    plan.locale,
                    "The A1 Copilot gateway denied the request.",
                    "A1 Copilot դարպասը մերժել է հարցումը։",
                    "Шлюз A1 Copilot отклонил запрос.",
                    "رفضت بوابة A1 Copilot الطلب.",
                ),
                root_cause_hint="A company, user, role, channel, provider, or payload gate did not pass.",
                safe_retry=_localized(
                    plan.locale,
                    "Review the local gateway policy and use an approved identity, channel, and bounded request.",
                    "Ստուգեք տեղային դարպասի քաղաքականությունը և օգտագործեք հաստատված ինքնություն, ալիք ու սահմանափակ հարցում։",
                    "Проверьте политику локального шлюза и используйте разрешённые идентификатор, канал и ограниченный запрос.",
                    "راجع سياسة البوابة المحلية واستخدم هوية وقناة وطلباً محدوداً معتمداً.",
                ),
                stop_condition="Do not bypass an authorization, citation, provider, or customer-activation gate.",
            )
        except GatewayProtocolError:
            return _error(
                plan,
                code="GatewayProtocolError",
                summary=_localized(
                    plan.locale,
                    "The A1 Copilot response failed its pinned local protocol contract.",
                    "A1 Copilot-ի պատասխանը չի անցել ամրագրված տեղային արձանագրության ստուգումը։",
                    "Ответ A1 Copilot не прошёл проверку закреплённого локального протокола.",
                    "فشلت استجابة A1 Copilot في عقد البروتوكول المحلي المثبت.",
                ),
                root_cause_hint="The agent and gateway versions may be incompatible or the response was malformed.",
                safe_retry=_localized(
                    plan.locale,
                    "Run the agent and Copilot contract tests, then retry only with compatible local versions.",
                    "Գործարկեք գործակալի և Copilot-ի պայմանագրային թեստերը, ապա կրկնեք միայն համատեղելի տեղային տարբերակներով։",
                    "Запустите контрактные тесты агента и Copilot, затем повторите только с совместимыми локальными версиями.",
                    "شغّل اختبارات عقد الوكيل وCopilot، ثم أعد المحاولة بإصدارات محلية متوافقة فقط.",
                ),
                stop_condition="Stop if response identity, framing, or schema validation still fails.",
            )

        citations = tuple(result["citations"])
        return AgentResponse(
            status="success",
            summary=_result_summary(plan, result),
            next_actions=(
                _localized(
                    plan.locale,
                    "Review the returned evidence and citations before making a business decision.",
                    "Նախքան գործարար որոշում կայացնելը ստուգեք վերադարձված ապացույցներն ու հղումները։",
                    "Перед деловым решением проверьте полученные доказательства и ссылки на источники.",
                    "راجع الأدلة والمراجع المعادة قبل اتخاذ قرار تجاري.",
                ),
            ),
            artifacts=self._artifacts(request_id, result["citations"]),
            plan=plan.public(),
            display_text=result["display_text"],
            citations=citations,
            data=result["data"],
            model_used=result["model_used"],
        )

    def handle(self, message: str, *, context: AgentContext, locale: str | None = None) -> AgentResponse:
        try:
            plan = plan_message(message, locale=locale)
        except ValueError as exc:
            try:
                invalid_locale = detect_locale(message if isinstance(message, str) else "", locale)
            except ValueError:
                invalid_locale = "en_US"
            invalid = AgentPlan(
                state="needs_input",
                intent="invalid",
                locale=invalid_locale,
                summary="The A1 Agent request is invalid.",
            )
            return _error(
                invalid,
                code="InvalidRequest",
                summary=_localized(
                    invalid.locale,
                    "The A1 Agent request is empty, too long, or invalid.",
                    "A1 Agent-ի հարցումը դատարկ է, չափազանց երկար կամ անվավեր։",
                    "Запрос A1 Agent пуст, слишком длинен или недействителен.",
                    "طلب A1 Agent فارغ أو طويل جداً أو غير صالح.",
                ),
                root_cause_hint=str(exc),
                safe_retry=_localized(
                    invalid.locale,
                    "Send one plain-text request of at most 4,000 characters.",
                    "Ուղարկեք առավելագույնը 4,000 նիշից բաղկացած մեկ պարզ տեքստային հարցում։",
                    "Отправьте один текстовый запрос длиной не более 4 000 символов.",
                    "أرسل طلباً نصياً واحداً لا يتجاوز 4000 حرف.",
                ),
                stop_condition="Stop if the input contains binary or untrusted control data.",
            )
        if plan.intent == "help":
            return AgentResponse(
                status="success",
                summary=plan.summary,
                next_actions=plan.next_actions,
                plan=plan.public(),
                data={
                    "read_capabilities": [
                        "copilot.status",
                        "legal.answer",
                        "armsoft.sync_status",
                        "armsoft.supplier_balances",
                        "armsoft.trace_document",
                        "armsoft.reconcile",
                        "armsoft.unmapped_records",
                    ],
                    "write_capabilities": [],
                    "confirmation_capabilities": ["task.armsoft_sync"],
                },
            )
        if plan.state in {"needs_input", "requires_confirmation"}:
            return AgentResponse(
                status="warning",
                summary=plan.summary,
                next_actions=plan.next_actions,
                plan=plan.public(),
            )
        return self._execute(plan, context)

    def confirm_armsoft_sync(
        self,
        idempotency_key: str,
        *,
        context: AgentContext,
        locale: str | None = None,
    ) -> AgentResponse:
        resolved_locale = detect_locale("", locale)
        plan = AgentPlan(
            state="ready",
            intent="confirmed_armsoft_sync",
            locale=resolved_locale,
            summary=_localized(
                resolved_locale,
                "Queue one confirmed read-only Armsoft synchronization.",
                "Հերթագրել Armsoft-ի մեկ հաստատված, միայն կարդալու համաժամեցում։",
                "Поставить в очередь одну подтверждённую синхронизацию Armsoft только для чтения.",
                "جدول مزامنة Armsoft واحدة مؤكدة للقراءة فقط.",
            ),
            capability="task.armsoft_sync",
            payload={"confirm": True, "idempotency_key": idempotency_key},
            confirmation_required=True,
        )
        if not isinstance(idempotency_key, str) or not IDEMPOTENCY_KEY.fullmatch(idempotency_key):
            return _error(
                plan,
                code="InvalidIdempotencyKey",
                summary=_localized(
                    plan.locale,
                    "The Armsoft synchronization confirmation key is invalid.",
                    "Armsoft-ի համաժամեցման հաստատման բանալին անվավեր է։",
                    "Ключ подтверждения синхронизации Armsoft недействителен.",
                    "مفتاح تأكيد مزامنة Armsoft غير صالح.",
                ),
                root_cause_hint="The key must be 2-128 safe identifier characters.",
                safe_retry=_localized(
                    plan.locale,
                    "Use a unique key such as manual-2026-07-19-001.",
                    "Օգտագործեք եզակի բանալի, օրինակ՝ manual-2026-07-19-001։",
                    "Используйте уникальный ключ, например manual-2026-07-19-001.",
                    "استخدم مفتاحاً فريداً مثل manual-2026-07-19-001.",
                ),
                stop_condition="Stop if the request cannot be tied to one reviewed operator action.",
            )
        return self._execute(plan, context)
