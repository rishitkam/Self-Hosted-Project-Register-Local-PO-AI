"""What is printed in the PDF: amounts, dates, periods, and the words in front of a value.

checks.py asks here before it trusts a value that the reader returned.
"""
import re

from ..formats import DATE_RE, MONTH_RE, NUMBER_RE, parse_date, parse_money, parse_period

MIN_TOTAL = 100_00  # cents; smaller numbers are quantities and days, not order values
SLASH_RE = re.compile(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b")
PERIOD_RE = re.compile(rf"(?<!\d\.\s)(?<!\d\s)\b(?:{MONTH_RE})\.?\s+\d{{4}}|\bQ[1-4][\s/]*\d{{4}}"
                       r"|\b[1-4]\.\s*Quartal\s+\d{4}|\bKW\s*\d{1,2}[\s/]+\d{4}", re.IGNORECASE)
_DAY = rf"{DATE_RE.pattern}|{PERIOD_RE.pattern}"
RANGE_RE = re.compile(rf"({_DAY})\s*(?:bis|to|until|[-–])\s*(?:zum\s+)?({_DAY})", re.IGNORECASE)
LEAD_RE = re.compile(r"(?:(?:am|im|in|ab|bis|zum|at|the|by|from|until|of|ende|end)\s+)*", re.IGNORECASE)
NUM = r"(?<![\d.,'’])\d[\d.,'’]*\d"


def squash(s):
    return re.sub(r"\s+", "", s).casefold()


def read_money(raw):
    """Like parse_money, but also takes “97.500.00” (small models write that for 97.500,00) and “45.000 € netto”."""
    raw = re.sub(r"(\.\d{3})\.(\d\d)(?!\d)", r"\1,\2", raw or "")
    numbers = re.findall(NUM, raw)
    return parse_money(raw) if parse_money(raw) is not None or len(numbers) != 1 else parse_money(numbers[0])


def amounts_in(text) -> dict[int, str]:
    """All amounts in a text as {cents: how it is printed}."""
    found = NUMBER_RE.findall(text)
    found += re.findall(r"(?<![\d.,])\d{1,3}(?: \d{3})+(?:,\d\d)?(?!\d)", text)  # 4 250,00
    found += [t.strip(".,;:()") for t in text.split()]  # single words, for numbers standing side by side
    return {parse_money(raw): raw for raw in found if parse_money(raw) is not None}


def plain_dates(text):
    """Write dates in the forms that parse_date knows: 12.04.27, 2027-4-12, 12-Apr-2027 and 12th April 2027."""
    text = re.sub(r"(?<![\d./])(\d{1,2})([./])(\d{1,2})\2(\d\d)(?![./]?\d)", r"\1\2\3\g<2>20\4", text)
    text = re.sub(r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b", lambda m: f"{m[1]}-{m[2]:0>2}-{m[3]:0>2}", text)
    text = re.sub(rf"\b(\d{{1,2}})-({MONTH_RE})-(\d{{4}})\b", r"\1 \2 \3", text, flags=re.IGNORECASE)
    return re.sub(r"(\d)(?:st|nd|rd|th)\b(?: of\b)?", r"\1", text)


def columns(pages) -> list[list[str]]:
    """Read column by column: lines that stand directly under each other, as in a table cell."""
    blocks = []
    for page in pages:
        lines, above = [], {}
        for text, x0, top, x1, bottom in page["words"]:
            if lines and abs(top - lines[-1][2]) < 3 and -1 < x0 - lines[-1][3] < bottom - top:
                lines[-1][0] += " " + text
                lines[-1][3] = x1
            else:  # a new line, or a gap wider than a letter: the next column
                lines.append([text, x0, top, x1, bottom])
        for text, x0, top, _, bottom in lines:
            block, end = above.get(round(x0 / 4), (None, 0))
            if block is None or not -1 < top - end < bottom - top:
                block = []
                blocks.append(block)
            block.append(text)
            above[round(x0 / 4)] = (block, bottom)
    return blocks


class Document:
    def __init__(self, text, pages=()):
        self.text, self.columns, self.amounts = plain_dates(text), columns(pages), amounts_in(text)
        # A narrow column cuts "VKM-BE-2027-00771" after a hyphen. Both halves belong together.
        self.cut = [(a.split()[-1], b.split()[0]) for block in self.columns for a, b in zip(block, block[1:])
                    if re.search(r"(?:^|\s)[A-Z0-9][A-Z0-9./-]*[./-]$", a) and b[0].isalnum()]
        self.joined = "\n".join([self.text, re.sub(r"-\n(?=[a-zäöüß])", "", text),
                                 *map(" ".join, self.columns), *(a + b for a, b in self.cut)])
        self.squashed = squash(self.joined)
        self._read_dates()

    def _read_dates(self):
        # 03/04/2027 is 3 April or March 4. Another date in the same order, such as 22/04/2027, can decide it.
        slash = SLASH_RE.findall(self.text)
        day_first, month_first = any(int(a) > 12 for a, _, _ in slash), any(int(b) > 12 for _, b, _ in slash)
        self.month_first = month_first or (not day_first and bool(re.search(r"\$|\bUSD\b", self.text)))
        self.unclear = set() if day_first != month_first else {
            parse_date(f"{x}/{y}/{year}") for a, b, year in slash for x, y in ((a, b), (b, a)) if int(a) != int(b)}
        self.dates = {self.day(raw): raw for raw in DATE_RE.findall(self.joined)}
        self.starts = {self.day(raw): raw for raw in PERIOD_RE.findall(self.text)}
        self.ends = {self.day(raw, end=True): raw for raw in PERIOD_RE.findall(self.text)}
        self.ranges = {}  # {(start, end): (how it is printed, the words in front of it)}
        for m in RANGE_RE.finditer(self.joined):
            self.ranges.setdefault((self.day(m[1]), self.day(m[2], end=True)), (m[0], self.label_at(m.start())))

    def day(self, raw, end=False):
        """ISO date. 'Q2 2027' or 'Ende KW 20/2027' become the first or last day of that period."""
        raw = plain_dates(raw)
        if self.month_first:
            raw = SLASH_RE.sub(r"\2/\1/\3", raw)
        dates, lead = DATE_RE.findall(raw), LEAD_RE.match(raw)[0]
        return parse_date(dates[0]) if len(dates) == 1 else parse_period(raw[len(lead):], end or "end" in lead.lower())

    def whole(self, raw):
        """The complete value, if the reader returned only one half of it."""
        found = {a + b for a, b in self.cut if raw in (a, b)}
        return found.pop() if len(found) == 1 else raw

    def contains(self, raw, number=False):
        if number:  # the whole number, not a part of a longer one
            return bool(re.search(rf"(?<![\w/\-.]){re.escape(raw)}(?![\w/\-]|\.\w)", self.joined))
        if len(squash(raw)) < 5:  # short text must stand alone, or "AG" would be found inside "Tage"
            return bool(re.search(rf"(?<!\w){re.escape(raw)}(?!\w)", self.text, re.IGNORECASE))
        return squash(raw) in self.squashed

    def label_at(self, start):
        """The words in front of a place in the text, for example 'Ihr Angebot vom'."""
        lines = self.joined[max(start - 120, 0):start].split("\n")
        before = lines[-1] if re.search(r"[^\W\d]{3}", lines[-1]) else " ".join(lines[-2:])
        # Keep "Angebot" in "Angebot A-17 vom 02.07.2027" and "Rahmenvertrag" in "Rahmenvertrag: 01.01.2026 bis 31.12.2029".
        before = re.sub(r"(?<!\S)(?=\S*\d)\S+\s+(?:vom|dated|from|of|bis|to|until|-|–)\s*(?:zum\s*)?$", "", before)
        # Other values, sentences and labels on the same line do not belong to this value.
        return re.split(r"\d[\d./-]*|\.\s+(?=[A-ZÄÖÜ])|:(?=.*[^\W\d]{3})", before)[-1].strip()

    def labels(self, printed) -> list[str]:
        return [self.label_at(m.start()) for m in re.finditer(rf"(?<!\w){re.escape(printed)}(?!\w|[/-]\w)", self.text)]

    def totals(self, rates) -> dict[int, int]:
        """{net: gross} for all pairs in which net plus VAT gives another amount printed in the PDF."""
        return {net: gross + d for net in self.amounts if net >= MIN_TOTAL for rate in rates
                for gross in [round(net * (100 + rate) / 100)] for d in (0, -1, 1, -2, 2) if gross + d in self.amounts}

    def marked(self, word) -> set[int]:
        """Amounts with a word such as 'netto' directly before or after them."""
        found = re.findall(rf"({NUM})[^\d]{{0,15}}?{word}|{word}[^\d\n]{{0,25}}({NUM})", self.text, re.IGNORECASE)
        return {a for a in (parse_money(x or y) for x, y in found) if a is not None and a >= MIN_TOTAL}
