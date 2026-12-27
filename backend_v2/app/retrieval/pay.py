"""Pay figures reach a visitor only from what the owner chose to share (C33).

A resume or a private note can hold a salary the owner never meant to give out.
So code cuts such figures from document text before a model or a visitor sees
it. The salary profile field and the owner's own answers are not document text.

This reads English wording, so it can miss unusual phrasings. A question about
pay is therefore also answered without searching documents at all.
"""

import re

REMOVED = "(pay details removed)"

_ABOUT_PAY = re.compile(
    r"\b(salary|salaries|compensation|remuneration|wages?|ctc|paid|pay|payslip|earns?|earned|earning|"
    r"hourly rate|day rate|stipend)\b",
    re.IGNORECASE,
)
# "How much do they make?", but not "how did they make it faster?".
_ASKS_ABOUT_PAY = re.compile(
    rf"{_ABOUT_PAY.pattern}|\bhow much (do|does|did) \w+ make\b|\bmake (a|per) (year|month)\b",
    re.IGNORECASE,
)
_AMOUNT = re.compile(
    r"[$£€₹¥]\s?\d|\b(usd|eur|gbp|inr|rs)\.?\s?\d|\d\s?(k|lpa|lakhs?|usd|eur|gbp|inr|dollars|euros|pounds|rupees)\b"
    r"|\b\d{1,3}(,\d{2,3})+\b|\b\d{5,}\b",
    re.IGNORECASE,
)
# Lines, then sentences. A label such as "Salary:" goes with what follows it.
_UNITS = re.compile(r"(\n|(?<=[.!?;])[ \t]+)")


def asks_about_pay(question: str) -> bool:
    return bool(_ASKS_ABOUT_PAY.search(question))


def without_pay(text: str) -> str:
    """The text with each sentence or line that gives a pay figure replaced."""
    pieces = _UNITS.split(text)  # units at even places, what separated them between
    label_waiting = False
    for i in range(0, len(pieces), 2):
        unit = pieces[i]
        about, amount = _ABOUT_PAY.search(unit), _AMOUNT.search(unit)
        if amount and (about or label_waiting):
            pieces[i] = REMOVED
        if unit.strip():
            label_waiting = bool(about) and not amount and unit.rstrip().endswith(":")
    return "".join(pieces)
