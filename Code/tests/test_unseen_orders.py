"""The exam set of purchase orders: are the files readable and is the answer file complete?

These tests do not run any reader. How well a reader does on this set is measured, not tested,
because nobody should change the prompt or the checks to please these 15 orders.
"""
import json
import re
from datetime import date

import pytest

from app.extraction.pdf import read_pdf
from conftest import SAMPLES

FOLDER = SAMPLES / "purchase_orders_unseen"
EXPECTED = json.loads((FOLDER / "expected.json").read_text(encoding="utf-8"))
KEYS = {"po_number", "po_date", "client", "title", "contract", "start_date", "end_date", "payment_days", "milestones"}
MONTHS = {"Januar": 1, "January": 1, "Jan": 1, "Februar": 2, "February": 2, "Feb": 2, "März": 3, "March": 3, "Mar": 3,
          "April": 4, "Apr": 4, "Mai": 5, "May": 5, "Juni": 6, "June": 6, "Jun": 6, "Juli": 7, "July": 7, "Jul": 7,
          "August": 8, "Aug": 8, "September": 9, "Sep": 9, "Oktober": 10, "October": 10, "Oct": 10,
          "November": 11, "Nov": 11, "Dezember": 12, "December": 12, "Dec": 12}


def text_of(name):
    text, pages = read_pdf((FOLDER / name).read_bytes())
    return " ".join(text.split()), pages  # one long line, so that a line break does not hide a value


def printed_amounts(text):
    """All amounts with two decimals as whole cents, in German or English notation."""
    return {int(re.sub(r"\D", "", a)) for a in re.findall(r"\d{1,3}(?:[.,]\d{3})*[.,]\d\d(?![\d])", text)}


def printed_days(text):
    """All (month, day) pairs. The year is checked on its own."""
    found = {(int(m), int(d)) for d, m in re.findall(r"\b(\d{1,2})\.(\d{1,2})\.20\d\d", text)}
    for day, name in re.findall(r"\b(\d{1,2})\.?[ -]([A-Zä][a-zä]+)", text):
        if name in MONTHS:
            found.add((MONTHS[name], int(day)))
    return found


def test_every_order_has_an_answer():
    assert {f.name for f in FOLDER.glob("*.pdf")} == set(EXPECTED)
    assert len(EXPECTED) == 15


@pytest.mark.parametrize("name", EXPECTED)
def test_answer_is_complete_and_consistent(name):
    truth = EXPECTED[name]
    assert set(truth) == KEYS
    assert truth["po_number"] and truth["client"] and truth["title"] and truth["contract"] > 0
    assert truth["payment_days"] == "" or truth["payment_days"].isdigit()
    days = [date.fromisoformat(truth[k]) for k in ("po_date", "start_date", "end_date") if truth[k]]
    assert days == sorted(days)  # ordered first, then started, then finished
    planned = [d for d, _ in truth["milestones"]]
    assert planned == sorted(planned)
    if planned:
        assert sum(cents for _, cents in truth["milestones"]) == truth["contract"]


@pytest.mark.parametrize("name", EXPECTED)
def test_every_answer_is_really_printed_in_the_order(name):
    truth, (text, pages) = EXPECTED[name], text_of(name)
    assert "SYNTHETIC SAMPLE / SYNTHETISCHES MUSTER" in text and "Musterberg Beratung GmbH" in text
    assert "(cid:" not in text and all(p["hidden"] == "" for p in pages)  # every letter is readable and visible
    for key in ("po_number", "client", "title"):
        assert truth[key] in text
    if truth["payment_days"]:
        assert re.search(rf"\b{truth['payment_days']} (Tage|Kalendertage|days)", text)
    assert {truth["contract"], *(cents for _, cents in truth["milestones"])} <= printed_amounts(text)
    dates = [truth[k] for k in ("po_date", "start_date", "end_date") if truth[k]] + [d for d, _ in truth["milestones"]]
    for day in map(date.fromisoformat, dates):
        assert (day.month, day.day) in printed_days(text) and str(day.year) in text


def test_orders_are_new():
    """Nothing is taken over from the two sets that were used while the reader was built."""
    for other in ("purchase_orders", "purchase_orders_hard"):
        known = json.loads((SAMPLES / other / "expected.json").read_text(encoding="utf-8")).values()
        for key in ("po_number", "client", "title"):
            assert not {t[key] for t in known} & {t[key] for t in EXPECTED.values()}
