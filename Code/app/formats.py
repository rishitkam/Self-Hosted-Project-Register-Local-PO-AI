"""Read and write amounts and dates the way German and English documents print them."""
import re
from calendar import monthrange
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal

MONTHS = {
    "jänner": 1, "feber": 2,
    "januar": 1, "january": 1, "jan": 1, "februar": 2, "february": 2, "feb": 2,
    "märz": 3, "maerz": 3, "march": 3, "mar": 3, "mär": 3, "april": 4, "apr": 4, "mai": 5, "may": 5,
    "juni": 6, "june": 6, "jun": 6, "juli": 7, "july": 7, "jul": 7, "august": 8, "aug": 8,
    "september": 9, "sep": 9, "sept": 9, "oktober": 10, "october": 10, "okt": 10, "oct": 10,
    "november": 11, "nov": 11, "dezember": 12, "december": 12, "dez": 12, "dec": 12,
}
MONTH_RE = "|".join(sorted(MONTHS, key=len, reverse=True))
DATE_RE = re.compile(
    rf"\d{{4}}-\d{{2}}-\d{{2}}|\d{{1,2}}[./]\d{{1,2}}[./]\d{{4}}"
    rf"|\d{{1,2}}\.?\s+(?:{MONTH_RE})\.?\s+\d{{4}}|(?:{MONTH_RE})\.?\s+\d{{1,2}},?\s+\d{{4}}",
    re.IGNORECASE,
)
NUMBER_RE = re.compile(r"\d[\d.,'’ \u00a0\u202f]*\d|\d")


MAX_CENTS = 10**12  # ten billion euros; anything larger is a typing mistake


def clean_text(value) -> str:
    """Remove invisible control characters. They break the Excel export."""
    return re.sub(r"[\x00-\x08\x0b-\x1f\x7f]", " ", str(value or "").replace("\r\n", "\n"))


def split_numbers(value) -> list[str]:
    """Order numbers from one text field: 'A-1, A-2' gives two. Repeated numbers count once."""
    parts = [" ".join(part.split()) for part in re.split("[,;]", clean_text(value))]
    return list({part.casefold(): part for part in parts if part}.values())


def parse_money(value) -> int | None:
    """Return whole cents, or None if this is not one clear, non-negative amount.

    '48.500,00 €', 'EUR 48,500.00', "48'500.00" and '48500' all give 4850000.
    With one separator followed by exactly three digits ('12.500'), it is read as
    a thousands separator, which is the normal meaning in both languages.
    """
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float, Decimal)):
        dec = Decimal(str(value))
        if not dec.is_finite() or dec < 0 or dec > MAX_CENTS // 100:
            return None
        return int((dec * 100).quantize(Decimal(1), ROUND_HALF_UP))
    text = re.sub(r"(?i)eur(?:o)?|US\$|[€$]|[\s'’\u00a0\u202f]", "", str(value))
    text = re.sub(r",[-–—]+$", "", text)  # '500,-' is a common way to write 500 euros
    if not re.fullmatch(r"\d[\d.,]*", text):
        return None
    dot, comma = text.rfind("."), text.rfind(",")
    if dot >= 0 and comma >= 0:
        decimal_sep = "." if dot > comma else ","
    elif dot >= 0 or comma >= 0:
        sep = "." if dot >= 0 else ","
        tail = len(text) - text.rfind(sep) - 1
        decimal_sep = sep if text.count(sep) == 1 and tail in (1, 2) else None
        if decimal_sep is None and tail != 3:
            return None
    else:
        decimal_sep = None
    if decimal_sep:
        whole, _, cents = text.rpartition(decimal_sep)
        if not re.fullmatch(r"\d{1,2}", cents):
            return None
    else:
        whole, cents = text, ""
    groups = re.split(r"[.,]", whole)
    if len(groups) > 1 and (not 1 <= len(groups[0]) <= 3 or any(len(g) != 3 for g in groups[1:])):
        return None
    if sum(map(len, groups)) > 12:
        return None
    total = int("".join(groups)) * 100 + int(cents.ljust(2, "0") or 0)
    return total if total <= MAX_CENTS else None


def parse_date(value) -> str | None:
    """Return an ISO date, or None. Slashes are read as day/month/year."""
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    text = str(value).strip()
    try:
        if m := re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", text):
            y, mth, d = map(int, m.groups())
        elif m := re.fullmatch(r"(\d{1,2})[./](\d{1,2})[./](\d{4})", text):
            d, mth, y = map(int, m.groups())
        elif m := re.fullmatch(rf"(\d{{1,2}})\.?\s+({MONTH_RE})\.?\s+(\d{{4}})", text, re.IGNORECASE):
            d, mth, y = int(m[1]), MONTHS[m[2].lower()], int(m[3])
        elif m := re.fullmatch(rf"({MONTH_RE})\.?\s+(\d{{1,2}}),?\s+(\d{{4}})", text, re.IGNORECASE):
            d, mth, y = int(m[2]), MONTHS[m[1].lower()], int(m[3])
        else:
            return None
        return date(y, mth, d).isoformat()
    except ValueError:
        return None


def fmt_eur(cents) -> str:
    if not isinstance(cents, int):  # None, or a value missing from a form
        return ""
    sign, cents = ("-" if cents < 0 else ""), abs(cents)
    return f"{sign}{cents // 100:,}".replace(",", ".") + f",{cents % 100:02d} €"


def fmt_amount(cents) -> str:
    """Amount for an input field: no currency sign."""
    return fmt_eur(cents).removesuffix(" €")


def fmt_date(iso) -> str:
    return f"{iso[8:10]}.{iso[5:7]}.{iso[:4]}" if iso else ""


def parse_period(value, end=False) -> str | None:
    """First or last day of 'April 2027', 'Q2 2027' or 'KW 14/2027', as German orders often give it."""
    text = str(value or "").strip().lower()
    if m := re.fullmatch(rf"({MONTH_RE})\.?\s+(\d{{4}})", text):
        first = last = MONTHS[m[1]]
        year = int(m[2])
    elif m := re.fullmatch(r"(?:q|quartal\s*)([1-4])[\s./]*(\d{4})|([1-4])\.\s*quartal\s+(\d{4})", text):
        quarter, year = int(m[1] or m[3]), int(m[2] or m[4])
        first, last = 3 * quarter - 2, 3 * quarter
    elif m := re.fullmatch(r"kw\s*(\d{1,2})[\s./]*(\d{4})", text):
        try:
            return date.fromisocalendar(int(m[2]), int(m[1]), 7 if end else 1).isoformat()
        except ValueError:
            return None
    else:
        return None
    return date(year, last, monthrange(year, last)[1]).isoformat() if end else date(year, first, 1).isoformat()
