"""Deterministic text preparation for Eastern Armenian business speech."""

from __future__ import annotations

import re
import unicodedata

from .contract import VoiceTTSError

_ONES = {
    0: "զրո",
    1: "մեկ",
    2: "երկու",
    3: "երեք",
    4: "չորս",
    5: "հինգ",
    6: "վեց",
    7: "յոթ",
    8: "ութ",
    9: "ինը",
}
_TEENS = {
    10: "տասը",
    11: "տասնմեկ",
    12: "տասներկու",
    13: "տասներեք",
    14: "տասնչորս",
    15: "տասնհինգ",
    16: "տասնվեց",
    17: "տասնյոթ",
    18: "տասնութ",
    19: "տասնինը",
}
_TENS = {
    20: "քսան",
    30: "երեսուն",
    40: "քառասուն",
    50: "հիսուն",
    60: "վաթսուն",
    70: "յոթանասուն",
    80: "ութսուն",
    90: "իննսուն",
}
_SCALES = ((1_000_000_000, "միլիարդ"), (1_000_000, "միլիոն"), (1_000, "հազար"))
_MONTHS = {
    1: "հունվարի",
    2: "փետրվարի",
    3: "մարտի",
    4: "ապրիլի",
    5: "մայիսի",
    6: "հունիսի",
    7: "հուլիսի",
    8: "օգոստոսի",
    9: "սեպտեմբերի",
    10: "հոկտեմբերի",
    11: "նոյեմբերի",
    12: "դեկտեմբերի",
}
_LATIN_LETTERS = {
    "A": "էյ",
    "B": "բի",
    "C": "սի",
    "D": "դի",
    "E": "ի",
    "F": "էֆ",
    "G": "ջի",
    "H": "էյչ",
    "I": "այ",
    "J": "ջեյ",
    "K": "քեյ",
    "L": "էլ",
    "M": "էմ",
    "N": "էն",
    "O": "օու",
    "P": "փի",
    "Q": "քյու",
    "R": "ար",
    "S": "էս",
    "T": "թի",
    "U": "յու",
    "V": "վի",
    "W": "դաբլյու",
    "X": "էքս",
    "Y": "ուայ",
    "Z": "զի",
}
_ABBREVIATION_FORMS = {
    "ՍՊԸ-ին": "սահմանափակ պատասխանատվությամբ ընկերությանը",
    "ՍՊԸ-ից": "սահմանափակ պատասխանատվությամբ ընկերությունից",
    "ՍՊԸ-ով": "սահմանափակ պատասխանատվությամբ ընկերությամբ",
    "ՍՊԸ-ի": "սահմանափակ պատասխանատվությամբ ընկերության",
    "ՍՊԸ-ն": "սահմանափակ պատասխանատվությամբ ընկերությունը",
    "ՍՊԸ": "սահմանափակ պատասխանատվությամբ ընկերություն",
    "ՓԲԸ-ին": "փակ բաժնետիրական ընկերությանը",
    "ՓԲԸ-ից": "փակ բաժնետիրական ընկերությունից",
    "ՓԲԸ-ով": "փակ բաժնետիրական ընկերությամբ",
    "ՓԲԸ-ի": "փակ բաժնետիրական ընկերության",
    "ՓԲԸ-ն": "փակ բաժնետիրական ընկերությունը",
    "ՓԲԸ": "փակ բաժնետիրական ընկերություն",
    "ԲԲԸ-ին": "բաց բաժնետիրական ընկերությանը",
    "ԲԲԸ-ից": "բաց բաժնետիրական ընկերությունից",
    "ԲԲԸ-ով": "բաց բաժնետիրական ընկերությամբ",
    "ԲԲԸ-ի": "բաց բաժնետիրական ընկերության",
    "ԲԲԸ-ն": "բաց բաժնետիրական ընկերությունը",
    "ԲԲԸ": "բաց բաժնետիրական ընկերություն",
    "ՀՎՀՀ-ին": "հարկ վճարողի հաշվառման համարին",
    "ՀՎՀՀ-ից": "հարկ վճարողի հաշվառման համարից",
    "ՀՎՀՀ-ով": "հարկ վճարողի հաշվառման համարով",
    "ՀՎՀՀ-ի": "հարկ վճարողի հաշվառման համարի",
    "ՀՎՀՀ-ն": "հարկ վճարողի հաշվառման համարը",
    "ՀՎՀՀ": "հարկ վճարողի հաշվառման համար",
    "ԱԱՀ-ին": "ավելացված արժեքի հարկին",
    "ԱԱՀ-ից": "ավելացված արժեքի հարկից",
    "ԱԱՀ-ով": "ավելացված արժեքի հարկով",
    "ԱԱՀ-ի": "ավելացված արժեքի հարկի",
    "ԱԱՀ-ն": "ավելացված արժեքի հարկը",
    "ԱԱՀ": "ավելացված արժեքի հարկ",
}
_ABBREVIATION_RE = re.compile(
    r"(?<![\w])(" + "|".join(re.escape(value) for value in sorted(_ABBREVIATION_FORMS, key=len, reverse=True)) + r")(?![\w])"
)

_DATE_RE = re.compile(
    r"(?<!\d)(?P<day>0?[1-9]|[12]\d|3[01])[./-](?P<month>0?[1-9]|1[0-2])[./-]"
    r"(?P<year>20\d{2})(?P<suffix>-(?:ի|ին|ից|ով))?(?!\d)"
)
_CURRENCY_RE = re.compile(
    r"(?<![\w])(?P<amount>\d[\d\s\u00a0,.]*\d|\d)\s*(?P<currency>AMD|֏|դրամ(?:ի)?)(?![\w])",
    re.IGNORECASE,
)
_PERCENT_RE = re.compile(r"(?<![\w])(?P<amount>\d+(?:[.,]\d{1,3})?)\s*%")
_ACCOUNT_RE = re.compile(
    r"(?P<label>հաշիվ(?:ը|ի|ների)?|account)\s+(?P<code>\d{3,12})(?P<suffix>-(?:ի|ին|ից|ով))?",
    re.IGNORECASE,
)
_CODE_RE = re.compile(
    r"(?P<label>ապրանքի կոդը|կոդը|հարկ վճարողի հաշվառման համար)\s+(?P<code>\d{4,20})",
    re.IGNORECASE,
)
_IDENTIFIER_RE = re.compile(r"(?<![\w])(?P<identifier>[A-Z]{1,4}\d{4,20})(?![\w])")
_SUFFIXED_INTEGER_RE = re.compile(r"(?<![\w])(?P<number>\d{1,12})-(?P<suffix>ը|ն|ում|ից|ով|ի)(?![\w])")
_DECIMAL_RE = re.compile(r"(?<![\w])(?P<amount>\d+[.,]\d{1,3})(?![\w])")
_INTEGER_RE = re.compile(r"(?<![\w])\d{1,12}(?![\w])")


def armenian_integer_to_words(value: int) -> str:
    """Return a stable Eastern Armenian cardinal form for 0..999,999,999,999."""

    if not isinstance(value, int) or isinstance(value, bool) or not 0 <= value < 1_000_000_000_000:
        raise VoiceTTSError("armenian_integer_out_of_range")
    if value == 0:
        return _ONES[0]

    parts: list[str] = []
    remainder = value
    for scale, label in _SCALES:
        group, remainder = divmod(remainder, scale)
        if group:
            if scale == 1_000 and group == 1:
                parts.append(label)
            else:
                parts.extend((_under_thousand(group), label))
    if remainder:
        parts.append(_under_thousand(remainder))
    return " ".join(parts)


def _under_thousand(value: int) -> str:
    if not 0 < value < 1_000:
        raise VoiceTTSError("armenian_number_group_invalid")
    parts: list[str] = []
    hundreds, remainder = divmod(value, 100)
    if hundreds:
        if hundreds == 1:
            parts.append("հարյուր")
        else:
            parts.extend((_ONES[hundreds], "հարյուր"))
    if remainder:
        if remainder < 10:
            parts.append(_ONES[remainder])
        elif remainder < 20:
            parts.append(_TEENS[remainder])
        else:
            tens, ones = divmod(remainder, 10)
            word = _TENS[tens * 10]
            parts.append(word + (_ONES[ones] if ones else ""))
    return " ".join(parts)


def _digit_words(value: str) -> str:
    return " ".join(_ONES[int(character)] for character in value)


def _attach_suffix(value: str, suffix: str) -> str:
    if not suffix:
        return value
    words = value.split()
    last = words[-1]
    if last.endswith("ինը"):
        last = last[:-3] + "ինն"
    elif last.endswith("երկու"):
        last += "ս"
    elif last.endswith("ը"):
        last = last[:-1]
    words[-1] = last + suffix
    return " ".join(words)


def _parse_decimal(value: str) -> tuple[int, str]:
    compact = value.replace("\u00a0", "").replace(" ", "")
    separators = [index for index, character in enumerate(compact) if character in ",."]
    decimal = ""
    if separators:
        last = separators[-1]
        tail = compact[last + 1 :]
        if len(tail) <= 2:
            decimal = tail
            compact = compact[:last]
    integer_digits = compact.replace(",", "").replace(".", "")
    if not integer_digits.isdigit() or (decimal and not decimal.isdigit()):
        raise VoiceTTSError("armenian_decimal_invalid")
    return int(integer_digits), decimal


def _currency_words(match: re.Match[str]) -> str:
    integer, decimal = _parse_decimal(match.group("amount"))
    parts = [armenian_integer_to_words(integer), "դրամ"]
    if decimal and int(decimal):
        luma = int(decimal.ljust(2, "0"))
        parts.extend((armenian_integer_to_words(luma), "լումա"))
    return " ".join(parts)


def _percentage_words(match: re.Match[str]) -> str:
    integer, decimal = _parse_decimal(match.group("amount"))
    if not decimal:
        return f"{armenian_integer_to_words(integer)} տոկոս"
    denominator = {1: "տասնորդական", 2: "հարյուրերորդական", 3: "հազարերորդական"}[len(decimal)]
    return f"{armenian_integer_to_words(integer)} ամբողջ {armenian_integer_to_words(int(decimal))} {denominator} տոկոս"


def _decimal_words(match: re.Match[str]) -> str:
    integer, decimal = _parse_decimal(match.group("amount"))
    denominator = {1: "տասնորդական", 2: "հարյուրերորդական", 3: "հազարերորդական"}[len(decimal)]
    return f"{armenian_integer_to_words(integer)} ամբողջ {armenian_integer_to_words(int(decimal))} {denominator}"


def _date_words(match: re.Match[str]) -> str:
    day = int(match.group("day"))
    month = int(match.group("month"))
    year = int(match.group("year"))
    day_words = armenian_integer_to_words(day)
    suffix = match.group("suffix")
    if suffix:
        day_words = _attach_suffix(day_words, suffix[1:])
    return f"{armenian_integer_to_words(year)} թվականի {_MONTHS[month]} {day_words}"


def _identifier_words(match: re.Match[str]) -> str:
    identifier = match.group("identifier")
    letters = " ".join(_LATIN_LETTERS[character] for character in re.match(r"[A-Z]+", identifier).group())
    digits = identifier[len(re.match(r"[A-Z]+", identifier).group()) :]
    return f"{letters} {_digit_words(digits)}"


def normalize_for_speech(text: str, language: str) -> str:
    """Normalize bounded text without translating or changing its business meaning."""

    if language not in {"hy", "ru", "ar", "en"}:
        raise VoiceTTSError("language_unsupported")
    if not isinstance(text, str) or not text.strip() or "\x00" in text:
        raise VoiceTTSError("tts_text_invalid")
    normalized = unicodedata.normalize("NFC", text).strip()
    if any(unicodedata.category(character) == "Cc" and character not in "\n\t" for character in normalized):
        raise VoiceTTSError("tts_text_invalid")
    if language != "hy":
        return re.sub(r"\s+", " ", normalized)

    normalized = _ABBREVIATION_RE.sub(lambda match: _ABBREVIATION_FORMS[match.group()], normalized)
    normalized = _DATE_RE.sub(_date_words, normalized)
    normalized = _CURRENCY_RE.sub(_currency_words, normalized)
    normalized = _PERCENT_RE.sub(_percentage_words, normalized)
    normalized = _ACCOUNT_RE.sub(
        lambda match: (
            f"{match.group('label')} "
            f"{_attach_suffix(_digit_words(match.group('code')), (match.group('suffix') or '')[1:])}"
        ),
        normalized,
    )
    normalized = _CODE_RE.sub(
        lambda match: f"{match.group('label')} {_digit_words(match.group('code'))}",
        normalized,
    )
    normalized = _IDENTIFIER_RE.sub(_identifier_words, normalized)
    normalized = _SUFFIXED_INTEGER_RE.sub(
        lambda match: armenian_integer_to_words(int(match.group("number"))) + match.group("suffix"),
        normalized,
    )
    normalized = _DECIMAL_RE.sub(_decimal_words, normalized)
    normalized = _INTEGER_RE.sub(lambda match: armenian_integer_to_words(int(match.group())), normalized)
    return re.sub(r"\s+", " ", normalized).strip()
