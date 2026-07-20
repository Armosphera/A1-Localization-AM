"""Deterministic Armenian/English/Russian planner for governed A1 tools."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

MAX_MESSAGE_CHARS = 4_000
SOURCE_ISN = re.compile(r"[0-9A-F]{8}-[0-9A-F]{4}-[0-9A-F]{4}-[0-9A-F]{4}-[0-9A-F]{12}\Z")
SAFE_TOKEN = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:@/-]{1,127}\Z")
TOKEN_CANDIDATE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:@/-]{1,127}")
ARMENIAN = re.compile(r"[\u0530-\u058f]")
CYRILLIC = re.compile(r"[\u0400-\u04ff]")
ARABIC = re.compile(r"[\u0600-\u06ff]")
DOCUMENT_LABEL = re.compile(
    r"(?:document|invoice|փաստաթղ\w*|հաշիվ\w*|документ\w*|сч[её]т\w*|مستند\w*|فاتور\w*)"
    r"(?:\s+(?:number|no\.?|համար\w*|номер\w*|رقم))?\s*[:#-]?\s*"
    r"([A-Za-z0-9][A-Za-z0-9_.:@/-]{1,127})",
    re.IGNORECASE,
)

HELP_TERMS = (
    "help",
    "what can you do",
    "օգն",
    "ինչ կարող",
    "կարող ես",
    "помощ",
    "что ты умеешь",
    "مساعدة",
    "ماذا تستطيع",
    "ما الذي يمكنك",
)
GENERAL_STATUS_TERMS = (
    "status",
    "health",
    "ready",
    "վիճակ",
    "պատրաստ",
    "статус",
    "готов",
    "الحالة",
    "جاهز",
    "الجاهزية",
)
ARMSOFT_TERMS = ("armsoft", "արմսոֆթ", "արմսոֆտ", "армсофт", "أرمسوفت", "ارمسوفت")
SYNC_TERMS = ("sync", "synchron", "համաժամ", "синхрон", "مزامن", "تزامن")
ACTION_TERMS = (
    "start",
    "run",
    "queue",
    "now",
    "սկս",
    "գործարկ",
    "հիմա",
    "запуст",
    "начн",
    "сейчас",
    "ابدأ",
    "شغل",
    "نفذ",
    "الآن",
)
LEGAL_TERMS = (
    "law",
    "legal",
    "tax",
    "arlis",
    "օրենք",
    "իրավ",
    "հարկ",
    "օրենս",
    "закон",
    "право",
    "налог",
    "قانون",
    "قانوني",
    "ضريب",
    "تشريع",
)
SUPPLIER_TERMS = (
    "supplier",
    "vendor",
    "payable",
    "մատակարար",
    "կրեդիտոր",
    "վճարման ենթակա",
    "поставщик",
    "кредитор",
    "مورد",
    "دائن",
    "مستحق الدفع",
)
DOCUMENT_TERMS = (
    "document",
    "invoice",
    "trace",
    "փաստաթուղթ",
    "հաշիվ",
    "հետք",
    "документ",
    "счет",
    "счёт",
    "трасс",
    "مستند",
    "فاتور",
    "تتبع",
)
RECONCILE_TERMS = (
    "reconcile",
    "reconciliation",
    "tie out",
    "համադր",
    "հաշտեց",
    "сверк",
    "согласован",
    "مطابق",
    "تسوي",
    "مصالحة",
)
UNMAPPED_TERMS = (
    "unmapped",
    "quarantine",
    "չհամապատասխան",
    "չկապակցված",
    "կարանտին",
    "несопостав",
    "карантин",
    "غير مطابق",
    "غير مربوط",
    "حجر",
)


@dataclass(frozen=True)
class AgentPlan:
    """One bounded action selected from the A1 Copilot action space."""

    state: str
    intent: str
    summary: str
    locale: str = "en_US"
    capability: str | None = None
    payload: dict[str, Any] = field(default_factory=dict, repr=False)
    confirmation_required: bool = False
    next_actions: tuple[str, ...] = ()

    def public(self) -> dict[str, Any]:
        return {
            "state": self.state,
            "intent": self.intent,
            "locale": self.locale,
            "capability": self.capability,
            "confirmation_required": self.confirmation_required,
            "payload_keys": sorted(self.payload),
        }


def detect_locale(message: str, requested: str | None = None) -> str:
    value = (requested or "").strip().lower().replace("-", "_")
    if value and value != "auto":
        if value.startswith("hy"):
            return "hy_AM"
        if value.startswith("ru"):
            return "ru_RU"
        if value.startswith("en"):
            return "en_US"
        if value.startswith("ar"):
            return "ar"
        raise ValueError("A1 Agent locale must be Armenian, Russian, English, Arabic, or auto")
    if ARMENIAN.search(message):
        return "hy_AM"
    if CYRILLIC.search(message):
        return "ru_RU"
    if ARABIC.search(message):
        return "ar"
    return "en_US"


def _contains(value: str, terms: tuple[str, ...]) -> bool:
    return any(term in value for term in terms)


def _localized(locale: str, english: str, armenian: str, russian: str, arabic: str) -> str:
    if locale == "hy_AM":
        return armenian
    if locale == "ru_RU":
        return russian
    if locale == "ar":
        return arabic
    return english


def _unique(values: list[str]) -> list[str]:
    return list(dict.fromkeys(values))


def _document_selector(message: str) -> tuple[str, dict[str, Any] | None]:
    tokens = [value.strip(".,;:()[]{}<>'\"") for value in TOKEN_CANDIDATE.findall(message)]
    source_ids = _unique([value.upper() for value in tokens if SOURCE_ISN.fullmatch(value.upper())])
    if len(source_ids) > 1:
        return "ambiguous", None
    if source_ids:
        return "exact", {"source_isn": source_ids[0]}

    labelled = []
    for match in DOCUMENT_LABEL.finditer(message):
        value = match.group(1).strip(".,;:()[]{}<>'\"")
        if SAFE_TOKEN.fullmatch(value) and any(character.isdigit() for character in value):
            labelled.append(value)
    labelled = _unique(labelled)
    if len(labelled) > 1:
        return "ambiguous", None
    if labelled:
        return "exact", {"document_number": labelled[0]}

    # Unlabelled tokens are never promoted to source identity. They may be an
    # amount, date, quantity, price, partner code, or another business key.
    return "missing", None


def plan_message(message: str, *, locale: str | None = None) -> AgentPlan:
    if not isinstance(message, str) or not message.strip() or "\x00" in message or len(message.strip()) > MAX_MESSAGE_CHARS:
        raise ValueError("A1 Agent message is empty, too long, or invalid")
    text = message.strip()
    lowered = text.casefold()
    resolved_locale = detect_locale(text, locale)

    if _contains(lowered, HELP_TERMS) or lowered in {"?", "/help"}:
        return AgentPlan(
            state="ready",
            intent="help",
            locale=resolved_locale,
            summary=_localized(
                resolved_locale,
                "I can check A1 status, answer grounded Armenian legal questions, and inspect governed Armsoft evidence.",
                "Ես կարող եմ ստուգել A1-ի վիճակը, պատասխանել ՀՀ իրավական հարցերին պաշտոնական աղբյուրներով և դիտել վերահսկվող Armsoft ապացույցները։",
                "Я могу проверить состояние A1, ответить на правовые вопросы Армении по официальным источникам и показать контролируемые данные Armsoft.",
                "يمكنني التحقق من حالة A1، والإجابة عن الأسئلة القانونية الأرمنية بمصادر رسمية، وعرض أدلة Armsoft الخاضعة للرقابة.",
            ),
            next_actions=(
                _localized(
                    resolved_locale,
                    "Ask for status, an Armenian legal or tax answer, Armsoft sync status, supplier balances, a document trace, reconciliation, or unmapped records.",
                    "Հարցրեք համակարգի վիճակի, ՀՀ իրավական կամ հարկային հարցի, Armsoft-ի համաժամացման, մատակարարների պարտքերի, փաստաթղթի հետագծման, հաշտեցման կամ չկապակցված գրառումների մասին։",
                    "Спросите о состоянии системы, праве или налогах Армении, синхронизации Armsoft, задолженности поставщикам, трассировке документа, сверке или несопоставленных записях.",
                    "اسأل عن حالة النظام، أو قانون وضرائب أرمينيا، أو مزامنة Armsoft، أو مستحقات الموردين، أو تتبع مستند، أو المطابقة، أو السجلات غير المربوطة.",
                ),
            ),
        )

    has_armsoft = _contains(lowered, ARMSOFT_TERMS)
    has_sync = _contains(lowered, SYNC_TERMS)
    if has_armsoft and has_sync and _contains(lowered, ACTION_TERMS):
        return AgentPlan(
            state="requires_confirmation",
            intent="armsoft_sync_request",
            locale=resolved_locale,
            summary=_localized(
                resolved_locale,
                "The agent will not start synchronization from a natural-language request.",
                "Գործակալը բնական լեզվով հարցումից համաժամեցում չի սկսի։",
                "Агент не запускает синхронизацию по обычной текстовой просьбе.",
                "لن يبدأ الوكيل المزامنة بناءً على طلب مكتوب باللغة الطبيعية.",
            ),
            confirmation_required=True,
            next_actions=(
                _localized(
                    resolved_locale,
                    "After reviewing the request, an owner must use the separate confirmed synchronization command with a unique idempotency key.",
                    "Հարցումը ստուգելուց հետո սեփականատերը պետք է օգտագործի համաժամացման առանձին հաստատված հրամանը՝ եզակի իդեմպոտենտության բանալիով։",
                    "После проверки запроса владелец должен использовать отдельную подтверждённую команду синхронизации с уникальным ключом идемпотентности.",
                    "بعد مراجعة الطلب، يجب على المالك استخدام أمر المزامنة المؤكد المنفصل مع مفتاح فريد لعدم التكرار.",
                ),
            ),
        )

    if has_armsoft and has_sync:
        return AgentPlan(
            state="ready",
            intent="armsoft_sync_status",
            locale=resolved_locale,
            summary=_localized(
                resolved_locale,
                "Check the latest reconciled Armsoft synchronization status.",
                "Ստուգել Armsoft-ի վերջին հաշտեցված համաժամացման վիճակը։",
                "Проверить состояние последней сверенной синхронизации Armsoft.",
                "تحقق من حالة أحدث مزامنة مطابقة في Armsoft.",
            ),
            capability="armsoft.sync_status",
        )

    if _contains(lowered, SUPPLIER_TERMS):
        return AgentPlan(
            state="ready",
            intent="armsoft_supplier_balances",
            locale=resolved_locale,
            summary=_localized(
                resolved_locale,
                "Load bounded supplier payable balances from the reconciled Armsoft projection.",
                "Բեռնել մատակարարներին վճարման ենթակա գումարների սահմանափակ ցուցակը Armsoft-ի հաշտեցված պրոյեկցիայից։",
                "Загрузить ограниченный список задолженности поставщикам из сверенной проекции Armsoft.",
                "حمّل قائمة محدودة لمستحقات الموردين من إسقاط Armsoft المطابق.",
            ),
            capability="armsoft.supplier_balances",
            payload={"limit": 50, "locale": resolved_locale},
        )

    if _contains(lowered, UNMAPPED_TERMS):
        return AgentPlan(
            state="ready",
            intent="armsoft_unmapped_records",
            locale=resolved_locale,
            summary=_localized(
                resolved_locale,
                "Load bounded unmapped and quarantined Armsoft records.",
                "Բեռնել Armsoft-ի չկապակցված և կարանտինացված գրառումների սահմանափակ ցուցակը։",
                "Загрузить ограниченный список несопоставленных и карантинных записей Armsoft.",
                "حمّل قائمة محدودة من سجلات Armsoft غير المربوطة والمعزولة.",
            ),
            capability="armsoft.unmapped_records",
            payload={"limit": 50},
        )

    if _contains(lowered, RECONCILE_TERMS):
        return AgentPlan(
            state="ready",
            intent="armsoft_reconciliation",
            locale=resolved_locale,
            summary=_localized(
                resolved_locale,
                "Run the read-only Armsoft reconciliation checks.",
                "Գործարկել Armsoft-ի միայն կարդալու հաշտեցման ստուգումները։",
                "Запустить проверки сверки Armsoft в режиме только чтения.",
                "شغّل فحوص مطابقة Armsoft للقراءة فقط.",
            ),
            capability="armsoft.reconcile",
        )

    if _contains(lowered, DOCUMENT_TERMS):
        selector_state, selector = _document_selector(text)
        if selector_state != "exact" or selector is None:
            ambiguous = selector_state == "ambiguous"
            return AgentPlan(
                state="needs_input",
                intent="armsoft_document_trace",
                locale=resolved_locale,
                summary=_localized(
                    resolved_locale,
                    "More than one possible document identity was found; provide exactly one." if ambiguous else "A document number or exact Armsoft source identity is required.",
                    "Հայտնաբերվել է փաստաթղթի մեկից ավելի հնարավոր նույնացուցիչ․ նշեք ճշգրիտ մեկը։" if ambiguous else "Պահանջվում է փաստաթղթի համարը կամ Armsoft-ի աղբյուրի ճշգրիտ նույնացուցիչը։",
                    "Найдено несколько возможных идентификаторов документа; укажите ровно один." if ambiguous else "Нужен номер документа или точный идентификатор источника Armsoft.",
                    "عُثر على أكثر من معرّف محتمل للمستند؛ أدخل معرّفاً واحداً فقط." if ambiguous else "يلزم رقم المستند أو معرّف مصدر Armsoft الدقيق.",
                ),
                next_actions=(
                    _localized(
                        resolved_locale,
                        "Send the request again with exactly one document number or source UUID.",
                        "Կրկին ուղարկեք հարցումը՝ նշելով փաստաթղթի ճշգրիտ մեկ համար կամ աղբյուրի UUID։",
                        "Повторите запрос, указав ровно один номер документа или UUID источника.",
                        "أعد إرسال الطلب مع رقم مستند واحد فقط أو UUID واحد للمصدر.",
                    ),
                ),
            )
        return AgentPlan(
            state="ready",
            intent="armsoft_document_trace",
            locale=resolved_locale,
            summary=_localized(
                resolved_locale,
                "Trace one exact Armsoft document through the governed projection.",
                "Հետագծել Armsoft-ի մեկ ճշգրիտ փաստաթուղթ վերահսկվող պրոյեկցիայում։",
                "Проследить один точный документ Armsoft по контролируемой проекции.",
                "تتبّع مستند Armsoft دقيقاً واحداً عبر الإسقاط الخاضع للرقابة.",
            ),
            capability="armsoft.trace_document",
            payload={**selector, "limit": 100, "locale": resolved_locale},
        )

    if _contains(lowered, LEGAL_TERMS):
        return AgentPlan(
            state="ready",
            intent="armenian_legal_answer",
            locale=resolved_locale,
            summary=_localized(
                resolved_locale,
                "Request an official-source-grounded Armenian legal or tax answer.",
                "Ստանալ պաշտոնական աղբյուրներով հիմնավորված պատասխան ՀՀ իրավական կամ հարկային հարցին։",
                "Получить ответ по праву или налогам Армении, основанный на официальных источниках.",
                "اطلب إجابة عن قانون أو ضرائب أرمينيا تستند إلى مصادر رسمية.",
            ),
            capability="legal.answer",
            payload={"question": text},
        )

    if _contains(lowered, GENERAL_STATUS_TERMS):
        return AgentPlan(
            state="ready",
            intent="a1_status",
            locale=resolved_locale,
            summary=_localized(
                resolved_locale,
                "Check the local A1 Copilot provider status.",
                "Ստուգել տեղային A1 Copilot ծառայությունների վիճակը։",
                "Проверить состояние локальных сервисов A1 Copilot.",
                "تحقق من حالة خدمات A1 Copilot المحلية.",
            ),
            capability="copilot.status",
        )

    return AgentPlan(
        state="needs_input",
        intent="unknown",
        locale=resolved_locale,
        summary=_localized(
            resolved_locale,
            "I could not safely map that request to an approved A1 capability.",
            "Չկարողացա հարցումը անվտանգ կապել A1-ի թույլատրված հնարավորություններից որևէ մեկին։",
            "Не удалось безопасно сопоставить запрос с разрешенной функцией A1.",
            "تعذر ربط الطلب بأمان بإحدى وظائف A1 المعتمدة.",
        ),
        next_actions=(
            _localized(
                resolved_locale,
                "Ask for help or name one task: status, Armenian law/tax, Armsoft sync status, supplier balances, document trace, reconciliation, or unmapped records.",
                "Խնդրեք օգնություն կամ նշեք մեկ խնդիր՝ վիճակ, ՀՀ իրավունք/հարկեր, Armsoft-ի համաժամացման վիճակ, մատակարարների պարտքեր, փաստաթղթի հետագծում, հաշտեցում կամ չկապակցված գրառումներ։",
                "Попросите помощь или назовите одну задачу: состояние, право/налоги Армении, синхронизация Armsoft, задолженность поставщикам, трассировка документа, сверка или несопоставленные записи.",
                "اطلب المساعدة أو حدّد مهمة واحدة: الحالة، قانون/ضرائب أرمينيا، مزامنة Armsoft، مستحقات الموردين، تتبع مستند، المطابقة، أو السجلات غير المربوطة.",
            ),
        ),
    )
