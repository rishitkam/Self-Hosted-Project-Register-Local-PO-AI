"""Which values of a purchase order get a warning, and which do not. All without a model."""
import pytest

from app.extraction.checks import review
from app.extraction.document import Document
from app.extraction.engines import FIELDS
from app.extraction.prompt import (COMPANY, DEFAULT_SYSTEM, DEFAULT_USER, FIRST_SYSTEM, FIRST_USER, PLACEHOLDER)

ORDER = """Beispiel GmbH
Bestellnummer: B-1
Bestelldatum: 12.01.2027
Projekt: Energieaudit
Leistungszeitraum: 01.02.2027 bis 31.10.2027
Nettosumme 10.000,00 €
19 % MwSt. 1.900,00 €
Bruttosumme 11.900,00 €
Zahlungsziel: 30 Tage"""
ANSWER = {"po_number": "B-1", "po_date": "12.01.2027", "client_name": "Beispiel GmbH", "project_title": "Energieaudit",
          "net_amount": "10.000,00", "vat_rate": "19", "gross_amount": "11.900,00", "currency": "EUR",
          "start_date": "01.02.2027", "end_date": "31.10.2027", "payment_days": "30", "milestones": []}


def check(text, pages=(), **answer):
    """Result for a short text. Fields that a test does not name stay empty, so their warnings do not matter."""
    return review(dict.fromkeys(FIELDS, "") | {"milestones": []} | answer, text, pages, "Wir GmbH")


def warning(key, text, pages=(), **answer):
    return check(text, pages, **answer)["warnings"].get(key, "")


def words(*lines):
    """Page with words at fixed places: (left edge, line number, text)."""
    found = []
    for x, line, text in lines:
        for word in text.split():
            found.append((word, x, 14 * line, x + 5 * len(word), 14 * line + 10))
            x += 5 * len(word) + 3
    return [{"w": 600, "h": 800, "hidden": "", "words": found}]


def pay(*entries):
    return [{"description": "Rate", "date": d, "amount": a} for d, a in entries]


def test_a_clean_order_has_no_warning():
    assert check(ORDER, **ANSWER)["warnings"] == {}


@pytest.mark.parametrize("extra", [
    "Abruf aus Rahmenvertrag RV-7 vom 01.12.2026", "Rabatte werden nicht gewährt.", "Änderungen bedürfen der Schriftform.",
    "Any amendment to this order must be made in writing.", "Bank: Muster Bank AG", "Ihr Angebot A-5 vom 02.12.2026",
    "Laufzeit Rahmenvertrag: 01.01.2026 bis 31.12.2029", "Abschlagszahlungen werden nicht geleistet.",
    "Auftragsänderungen bedürfen der Schriftform.", "Installation am 05.05.2027 für 500,00 €", "Zahlbar in 10 Tagen mit 2 % Skonto"])
def test_ordinary_sentences_do_not_cause_a_warning(extra):
    assert check(f"{ORDER}\n{extra}", **ANSWER)["warnings"] == {}


# --- amount ---------------------------------------------------------------------

def amount(text, net, gross="", vat="19", **answer):
    result = check(text, net_amount=net, gross_amount=gross, vat_rate=vat, currency="EUR", **answer)
    return result["values"]["contract"], result["warnings"].get("contract", "")


def test_net_amount_is_corrected_when_only_one_amount_fits_the_total():
    text = "Zwischensumme netto 50.000,00 €\nabzgl. 8 % Rabatt 4.000,00 €\nSumme netto 46.000,00 €\nSumme mit MwSt. 54.740,00 €"
    value, warned = amount(text, "50.000,00", "54.740,00")
    assert value == "46.000,00" and "that amount was entered" in warned
    assert amount(text, "46.000,00", "54.740,00") == ("46.000,00", "")
    assert amount(text, "999.999,00", "54.740,00")[0] == "46.000,00"  # invented by the reader
    assert "does not appear" in amount(text, "999.999,00", "54.000,00")[1]


def test_old_and_new_total():
    text = "bisher 84.000,00 € / 99.960,00 €, neu 97.500,00 € / 116.025,00 €\nZahlungsplan: 97.500,00 € am 30.06.2027"
    assert "several totals, also 97.500,00 €" in amount(text, "84.000,00", "99.960,00")[1]
    value, warned = amount(text, "84.000,00", "99.960,00", milestones=pay(("30.06.2027", "97.500,00")))
    assert value == "97.500,00" and "payments add up" in warned
    # Payments for a part of the order do not replace a larger total.
    assert amount(text, "97.500,00", "116.025,00", milestones=pay(("30.06.2027", "84.000,00")))[0] == "97.500,00"


def test_amount_with_vat_is_not_taken_as_net():
    text = "Festpreis 21.420,00 € inkl. MwSt."
    assert amount(text, "21.420,00", "21.420,00") == ("", "The PDF gives only an amount with VAT (21.420,00 €). Please enter the net amount.")
    assert amount(text, "", "21.420,00")[0] == ""


@pytest.mark.parametrize("text, net, gross, vat", [
    ("Festpreis 45.000,00 € zzgl. gesetzlicher MwSt.", "45.000,00", "", ""),                      # the only net amount
    ("Netto 42.200,00 (38.000,00 zu 19 %, 4.200,00 zu 7 %), brutto 49.714,00", "42.200,00", "49.714,00", "19"),
    ("Gesamtbetrag 33.500,00 €, Reverse Charge", "33.500,00", "33.500,00", "0"),
    ("Netto 10.000,00, mit VAT 12.000,00", "10.000,00", "12.000,00", "20"),                       # Austria
    ("Netto 10.000,00 €, brutto 11.900,00 €", "10.000.00", "11.900.00", "19")])                  # a typical slip of small models
def test_amounts_that_add_up_need_no_warning(text, net, gross, vat):
    assert amount(text, net, gross, vat)[1] == ""


@pytest.mark.parametrize("text, net, reason", [
    ("Angebot 29.900,00 € netto, Festpreis 26.500,00 € netto", "29.900,00", "no matching total"),
    ("Netto 50.000,00 €\nabzüglich 8 % Nachlass", "50.000,00", "after the discount"),
    ("Netto 50.000,00 €\nOptional: Schulung 6.000,00 €", "50.000,00", "Optional: Schulung"),
    ("Total CHF 50'000.00 excl. VAT", "50'000.00", "The order is in CHF")])
def test_amounts_that_need_a_look(text, net, reason):
    value, warned = amount(text, net, vat="")
    assert value and reason in warned


# --- dates ----------------------------------------------------------------------

def test_another_date_shows_whether_the_day_comes_first():
    assert check("Date 03/05/2027, due 29/10/2027", po_date="03/05/2027")["values"]["po_date"] == "2027-05-03"
    assert check("Date 03/05/2027, due 10/29/2027", po_date="03/05/2027")["values"]["po_date"] == "2027-03-05"
    assert warning("po_date", "Date 03/05/2027, due 29/10/2027", po_date="03/05/2027") == ""
    assert "month/day" in warning("po_date", "Date 03/05/2027", po_date="2027-05-03")


@pytest.mark.parametrize("printed", ["12.04.27", "12th April 2027", "12-Apr-2027", "12.4.2027"])
def test_other_ways_to_write_a_date(printed):
    result = check(f"Datum: {printed}", po_date=printed)
    assert result["values"]["po_date"] == "2027-04-12" and "po_date" not in result["warnings"]


def test_months_and_weeks_become_days_without_a_warning():
    result = check("Laufzeit: März 2027 bis KW 39/2027", start_date="März 2027", end_date="2027-10-03")
    assert (result["values"]["start_date"], result["values"]["end_date"]) == ("2027-03-01", "2027-10-03")
    assert not {"start_date", "end_date"} & result["warnings"].keys()
    assert "only “März 2027”" in warning("po_date", "Ort, im März 2027", po_date="im März 2027")


@pytest.mark.parametrize("key, text, value", [
    ("po_date", "Danke für Ihr Angebot vom 06.04.2027.", "06.04.2027"),
    ("po_date", "Ihr Angebot A-17 vom 06.04.2027", "2027-04-06"),
    ("po_number", "Bestellung zu Angebot: A-17", "A-17"),
    ("start_date", "Laufzeit Rahmenvertrag: 01.01.2026 bis 31.12.2029", "01.01.2026"),
    ("end_date", "Laufzeit Rahmenvertrag: 01.01.2026 bis 31.12.2029", "31.12.2029"),
    ("client_name", "Lieferung an: Spedition Nord GmbH", "Spedition Nord GmbH")])
def test_a_value_that_belongs_to_something_else(key, text, value):
    result, key = check(text, **{key: value}), key.removesuffix("_name")
    assert result["values"][key] == "" and "In the PDF this stands after" in result["warnings"][key]


def test_label_of_the_neighbour_on_the_same_line_does_not_count():
    text = "Supplier: Wir GmbH PO Number: 4711-A\nIhr Angebot: A-17 vom 02.07.2027 Belegdatum: 19.07.2027"
    assert warning("po_number", text, po_number="4711-A") == "" == warning("po_date", text, po_date="19.07.2027")


def test_an_offer_in_the_same_sentence_does_not_count():
    text = "Gemäß Ihrem Angebot beginnt die Leistung am 01.02.2027. Im Rahmen des Projekts endet sie am 31.10.2027."
    assert not {"start_date", "end_date"} & check(text, start_date="01.02.2027", end_date="31.10.2027")["warnings"].keys()


def test_period_of_the_first_phase_is_not_the_whole_project():
    text = "Phase 1 vom 01.02.2027 bis 30.06.2027\nGesamt 01.02.2027 bis 31.12.2027"
    assert "ends later" in warning("end_date", text, start_date="01.02.2027", end_date="30.06.2027")
    assert warning("end_date", text, start_date="01.02.2027", end_date="31.12.2027") == ""


def test_missing_period_is_taken_from_the_only_one_in_the_pdf():
    result = check("Lieferzeitraum KW 14/2027 bis KW 39/2027")
    assert (result["values"]["start_date"], result["values"]["end_date"]) == ("2027-04-05", "2027-10-03")
    assert "only period" in result["warnings"]["start_date"]


def test_one_printed_date_cannot_fill_two_fields():
    text = "Laufzeit 12.04.2027 bis 30.06.2027"
    found = check(text, po_date="12.04.2027", start_date="12.04.2027", end_date="30.06.2027")["warnings"]
    assert "for 2 fields" in found["po_date"] and "start_date" not in found  # the period is printed as such


def test_changed_order_is_flagged_as_a_whole():
    assert "earlier one" in warning("special", "2. Änderungsbestellung") and warning("special", ORDER) == ""


# --- payment terms, number, client, title ---------------------------------------------

def test_payment_term_is_not_the_cash_discount():
    text = "30 Tage netto, 14 Tage 3 % Skonto"
    assert "cash discount" in warning("payment_days", text, payment_days="14")
    assert warning("payment_days", text, payment_days="30") == ""
    assert "cash discount" in warning("payment_days", "2 % Skonto bei Zahlung in 14 Tagen, sonst 30 Tage", payment_days="14")
    assert warning("payment_days", "Zahlungsziel: 10 Tage mit 2 % Skonto, 30 Tage netto", payment_days="30") == ""
    assert warning("payment_days", "Zahlungsziel (Tage): 30", payment_days="30") == "" == warning("payment_days", "Net 30.", payment_days="30")
    assert "near a word about payment" in warning("payment_days", "Beratung 40 Tage zu 1.250,00 €", payment_days="40")
    assert "does not appear" in warning("payment_days", "Beginn am 30.04.2027", payment_days="30")
    assert check("Zahlbar sofort ohne Abzug", payment_days="")["values"]["payment_days"] == "0"


def test_label_search_is_the_second_opinion():
    text = "Interner Auftrag 880012774\nBestellnummer: B-99\nZahlungsziel: 45 Tage, Rügefrist 10 Tage"
    assert "B-99" in warning("po_number", text, po_number="880012774")
    assert "45" in warning("payment_days", text, payment_days="10")
    assert check(text)["values"]["po_number"] == "B-99"


def test_number_and_title_cut_by_a_narrow_column():
    page = words((60, 1, "Bestellnummer"), (160, 1, "Projekt"), (60, 2, "VKM-BE-"), (160, 2, "Neuordnung der Ablage"),
                 (60, 3, "2027-00771"), (160, 3, "und Schulung"))
    text = "Bestellnummer Projekt\nVKM-BE- Neuordnung der Ablage\n2027-00771 und Schulung"
    result = check(text, page, po_number="2027-00771", project_title="Neuordnung der Ablage")
    assert result["values"]["po_number"] == "VKM-BE-2027-00771" and "completed" in result["warnings"]["po_number"]
    assert "und Schulung" in result["warnings"]["title"]
    assert "very short" in warning("po_number", "Abruf Nr. 7", po_number="7")
    whole = check(text, page, po_number="VKM-BE-2027-00771", project_title="Neuordnung der Ablage und Schulung")
    assert not {"po_number", "title"} & whole["warnings"].keys()


@pytest.mark.parametrize("raw, title", [
    ("Thema Barrierefreiheit", "Barrierefreiheit"), ("Projekt: Barrierefreiheit", "Barrierefreiheit"),
    ("Projekt 880012774 - Barrierefreiheit", "Barrierefreiheit"), ("„Barrierefreiheit“", "Barrierefreiheit"),
    ("Projekt Phoenix", "Projekt Phoenix"), ("Project Management Office", "Project Management Office")])
def test_label_is_removed_from_the_title(raw, title):
    result = check(raw, project_title=raw)
    assert result["values"]["title"] == title and "title" not in result["warnings"]


def test_client():
    others = "Haus GmbH\nBeispielweg 1\n\nRechnung an Anders AG"
    assert warning("client", others, client_name="Haus GmbH") == ""  # in the letterhead
    assert "Haus GmbH" in warning("client", others, client_name="Anders AG")
    assert warning("client", "PO 4711\nDate\nNet\nBuyer: Haus GmbH\nShip to: Anders AG", client_name="Haus GmbH") == ""
    behalf = "Haus GmbH\nim Namen und für Rechnung der Anders AG"
    assert warning("client", behalf, client_name="Anders AG") == ""
    assert check(behalf, client_name="Haus GmbH")["values"]["client"] == "Anders AG" and warning("client", behalf, client_name="Haus GmbH")
    assert check("Im Namen der Wir GmbH\n" + behalf, client_name="Haus GmbH")["values"]["client"] == "Anders AG"
    assert check(others)["values"]["client"] == "Haus GmbH" and "top of the PDF" in warning("client", others)
    assert check(others, client_name="Haus GmbH, Einkauf, Beispielweg 1")["values"]["client"] == "Haus GmbH"


# --- payments -------------------------------------------------------------------

def test_periods_and_percentages_of_payments():
    text = "Netto 10.000,00 € brutto 11.900,00 €\nFakturierung: 40 % Ende KW 20/2027, 60 % am 30. Juni 2027"
    result = check(text, net_amount="10.000,00", milestones=pay(("Ende KW 20/2027", "40"), ("30. Juni 2027", "60")))
    assert [(m["planned_date"], m["amount"]) for m in result["milestones"]] == [("2027-05-23", "4.000,00"), ("2027-06-30", "6.000,00")]
    assert "milestones" not in result["warnings"]


def test_ordered_items_are_not_payments():
    text = "Analyse 01.03.2027 bis 30.04.2027 4.000,00\nKonzept 01.05.2027 bis 30.06.2027 6.000,00"
    result = check(text, milestones=pay(("01.03.2027", "4.000,00"), ("01.05.2027", "6.000,00")))
    assert result["milestones"] == [] and "ordered items" in result["warnings"]["milestones"]


def test_payment_plan_that_the_reader_missed():
    assert "none were read" in warning("milestones", "Zahlungsplan: 4.000,00 € am 30.06.2027")
    assert warning("milestones", "Nach der Schlussrechnung, Abschlagszahlungen gibt es nicht.") == ""


# --- other ------------------------------------------------------------------------

@pytest.mark.parametrize("text", ["", "1," * 50_000, "A " * 50_000, "01.01.2027 bis 02.02.2028 " * 4_000, "netto 1.000,00 " * 6_000])
def test_strange_text_is_checked_quickly(text):
    import time
    start = time.monotonic()
    check(text, **ANSWER)
    assert time.monotonic() - start < 20
    assert Document(text).day("kein Datum") is None


def test_first_prompt_is_kept_for_comparison():
    assert FIRST_SYSTEM != DEFAULT_SYSTEM and FIRST_USER != DEFAULT_USER
    assert FIRST_USER.count(PLACEHOLDER) == DEFAULT_USER.count(PLACEHOLDER) == 1
    assert COMPANY in DEFAULT_SYSTEM and COMPANY not in FIRST_SYSTEM
    assert "Ordered items" not in FIRST_USER and "- po_date: date of the purchase order\n" in FIRST_USER
