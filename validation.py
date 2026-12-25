"""Input validation. Each parser returns a value or raises InvalidInput."""

import calendar
import re
from datetime import date, timedelta

EARLIEST = date(2000, 1, 1)
MAX_TEXT_LENGTH = 100

VAGUE_ANSWERS = {
    "maybe", "idk", "i don't know", "dont know", "don't know", "not sure", "unsure",
    "whatever", "anything", "something", "any", "none", "n/a", "na", "no", "yes", "ok",
}
# Words showing that the user has not settled on one option.
HEDGES = {
    "maybe", "perhaps", "possibly", "or", "either", "both", "any", "not", "no",
    "don't", "dont", "unsure", "neither", "whatever",
}

TIMEFRAME_HELP = (
    "Try `2024`, `Q1 2024`, `2022-2024`, `last 6 months`, "
    "or `2024-01-01 to 2024-06-30`."
)


class InvalidInput(ValueError):
    """The message is written for the user."""


def _normalize(text: str) -> str:
    return " ".join(text.replace("\u2019", "'").split())


def parse_text(text: str, label: str) -> str:
    value = _normalize(text)
    if not any(char.isalnum() for char in value):
        raise InvalidInput(f"I need a {label} to continue.")
    if value.lower().strip(".!?") in VAGUE_ANSWERS:
        raise InvalidInput(f"\"{value}\" doesn't tell me the {label}.")
    if len(value) > MAX_TEXT_LENGTH:
        raise InvalidInput(f"Please keep the {label} under {MAX_TEXT_LENGTH} characters.")
    return value


def parse_choice(text: str, options: dict[str, set[str]]) -> str:
    """Return the one option the user clearly chose. Never guess."""
    value = _normalize(text).lower()
    words = set(re.findall(r"[\w']+", value))
    matches = [name for name, keywords in options.items() if words & keywords]
    if len(matches) != 1 or words & HEDGES or "?" in value:
        raise InvalidInput("I couldn't tell which option you want.")
    return matches[0]


def _iso_date(text: str) -> date:
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise InvalidInput(f"{text} isn't a real date.") from None


def _months_before(day: date, months: int) -> date:
    year, month_index = divmod(day.year * 12 + day.month - 1 - months, 12)
    if year < 1:
        return date.min
    month = month_index + 1
    return date(year, month, min(day.day, calendar.monthrange(year, month)[1]))


def parse_timeframe(text: str, today: date | None = None) -> dict[str, str]:
    """Return ISO start and end dates, both between EARLIEST and today."""
    today = today or date.today()
    value = _normalize(text).lower()

    if match := re.fullmatch(r"(\d{4}-\d\d-\d\d) (?:to|until|-) (\d{4}-\d\d-\d\d)", value):
        start, end = _iso_date(match[1]), _iso_date(match[2])
        if end > today:
            raise InvalidInput("The timeframe can't end in the future.")
    elif match := re.fullmatch(r"([1-9]\d{3})(?: ?(?:-|to) ?([1-9]\d{3}))?", value):
        start = date(int(match[1]), 1, 1)
        end = date(int(match[2] or match[1]), 12, 31)
        if end.year > today.year:
            raise InvalidInput("The timeframe can't end in the future.")
    elif match := re.fullmatch(r"q([1-4]) ([1-9]\d{3})", value):
        last_month, year = int(match[1]) * 3, int(match[2])
        start = date(year, last_month - 2, 1)
        end = date(year, last_month, calendar.monthrange(year, last_month)[1])
    elif match := re.fullmatch(r"(?:the )?(?:last|past) (?:(\d{1,3}) )?(day|week|month|year)s?", value):
        count = int(match[1] or 1)
        if count == 0:
            raise InvalidInput("The timeframe must cover at least one day.")
        end = today
        if match[2] in ("day", "week"):
            start = today - timedelta(days=count * (7 if match[2] == "week" else 1))
        else:
            start = _months_before(today, count * (12 if match[2] == "year" else 1))
    else:
        raise InvalidInput("I couldn't read that as a timeframe.")

    if start > today:
        raise InvalidInput("The timeframe can't be in the future.")
    if start > end:
        raise InvalidInput("The start must come before the end.")
    if start < EARLIEST:
        raise InvalidInput(f"The timeframe can't start before {EARLIEST.isoformat()}.")
    # The current year or quarter runs up to today.
    return {"start": start.isoformat(), "end": min(end, today).isoformat()}
