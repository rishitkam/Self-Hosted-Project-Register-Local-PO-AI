"""Partial payments, the paid date, taking back "paid", and cancelling an invoice."""
from datetime import date, timedelta
from io import BytesIO

import pytest
from openpyxl import Workbook, load_workbook

from app import register as reg
from app.db import tx
from app.excel_io import commit_import, plan_import, store_preview
from conftest import SAMPLES, project_data

INVOICE = {"description": "Rate", "amount": "1.000,00", "planned_date": "2026-01-01",
           "invoice_no": "R1", "invoice_date": "2026-01-01"}


def open_invoice(browser):
    """A new project with one overdue invoice of 1,000 euros. Returns the project number."""
    no = browser.post("/projects/new", **project_data(pm_id="2")).headers["location"].split("/")[-1]
    assert browser.post(f"/projects/{no}/payments/new", **INVOICE).status_code == 303
    return no


def stored(conn):
    return tuple(conn.execute("SELECT received_cents, paid_date, invoice_no FROM payments WHERE id = 1").fetchone())


# --- rules --------------------------------------------------------------------

@pytest.mark.parametrize("change, received, paid", [
    ({}, 0, None), ({"received": ""}, 0, None), ({"received": "400"}, 40000, None),
    ({"paid_date": "2026-02-01"}, 100000, "2026-02-01"),  # a date alone means everything arrived
    ({"received": "1.000,00", "paid_date": "2026-02-01"}, 100000, "2026-02-01")])
def test_received_amount_and_paid_date_belong_together(change, received, paid):
    data = reg.clean_payment(INVOICE | change, 30)
    assert (data["received_cents"], data["paid_date"]) == (received, paid)


@pytest.mark.parametrize("change, field, message", [
    ({"received": "1.190,00"}, "received", "without VAT"), ({"received": "some"}, "received", "not an amount"),
    ({"received": "1.000,00"}, "paid_date", "Enter the date"),
    ({"received": "400", "paid_date": "2026-02-01"}, "received", "only a part"),
    ({"received": "400", "invoice_no": "", "invoice_date": ""}, "received", "needs an invoice"),
    ({"received": "400", "amount": "x"}, "amount", "not valid")])
def test_impossible_receipts_are_refused(change, field, message):
    with pytest.raises(reg.RuleError) as exc:
        reg.clean_payment(INVOICE | change, 30)
    assert list(exc.value.errors) == [field] and message in exc.value.errors[field]


# --- in the browser -----------------------------------------------------------

def test_only_the_outstanding_part_counts_everywhere(site):
    ben = site("ben")
    no = open_invoice(ben)
    assert ben.post("/payments/1", **INVOICE, received="400", version="1").status_code == 303
    for page in ("/", "/invoices", f"/projects/{no}"):
        assert "600,00 €" in ben.get(page).text, page
    assert "Partly paid" in ben.get("/invoices").text and "Overdue" in ben.get("/invoices").text
    assert 'value="400,00"' in ben.get("/payments/1").text
    log = site.conn.execute("SELECT old_value, new_value FROM audit_log WHERE field = 'Received'").fetchone()
    assert tuple(log) == ("0,00 €", "400,00 €")

    book = load_workbook(BytesIO(ben.get("/export.xlsx").content))
    heads = {c.value: c.column for c in book["Projects"][4]}
    assert [book["Projects"].cell(5, heads[k]).value for k in ("Invoiced", "Paid", "Overdue")] == [1000, 400, 600]
    heads = {c.value: c.column for c in book["Payments"][4]}
    assert [book["Payments"].cell(5, heads[k]).value for k in ("Amount", "Received", "Outstanding")] == [1000, 400, 600]
    assert book["Payments"]["A5"].fill.fgColor.rgb.endswith("FBE3DC")  # still marked as overdue


def test_paid_date_can_be_chosen_but_not_in_the_future(site):
    ben = site("ben")
    no = open_invoice(ben)
    assert 'name="paid_date"' in ben.get("/invoices").text
    tomorrow = (date.today() + timedelta(days=1)).isoformat()
    for wrong, message in ((tomorrow, "in the future"), ("2025-12-31", "before the invoice date"), ("x", "not a valid date")):
        assert message in ben.get(ben.post("/payments/1/paid", paid_date=wrong).headers["location"]).text
        assert stored(site.conn) == (0, None, "R1")
    assert ben.post("/payments/1/paid", paid_date="2026-01-20").status_code == 303
    assert stored(site.conn) == (100000, "2026-01-20", "R1")
    assert "20.01.2026" in ben.get(f"/projects/{no}").text


def test_rest_of_a_partly_paid_invoice_can_be_marked_as_paid(site):
    ben = site("ben")
    open_invoice(ben)
    ben.post("/payments/1", **INVOICE, received="400", version="1")
    ben.post("/payments/1/paid")
    assert stored(site.conn) == (100000, reg.today(), "R1")


def test_only_an_admin_can_undo_paid(site):
    ben, admin = site("ben"), site("admin")
    no = open_invoice(ben)
    ben.post("/payments/1/paid", paid_date="2026-01-20")
    assert "Undo paid" not in ben.get(f"/projects/{no}").text and ben.post("/payments/1/unpaid").status_code == 403
    assert stored(site.conn) == (100000, "2026-01-20", "R1")
    assert "Undo paid" in admin.get(f"/projects/{no}").text and "Undo paid" in admin.get("/invoices").text
    assert admin.post("/payments/1/unpaid").status_code == 303
    assert stored(site.conn) == (0, None, "R1")
    last = site.conn.execute("SELECT username, field, old_value, new_value FROM audit_log ORDER BY id DESC").fetchone()
    assert tuple(last) == ("admin", "Paid on", "20.01.2026", "")


def test_cancelled_invoice_needs_a_reason_and_its_number_stays_reserved(site):
    ben, admin = site("ben"), site("admin")
    no = open_invoice(ben)
    assert ben.post("/payments/1/cancel-invoice", reason="x").status_code == 403
    admin.post("/payments/1/cancel-invoice", reason=" ")
    assert stored(site.conn)[2] == "R1"
    admin.post("/payments/1/cancel-invoice", reason="Wrong address")
    assert stored(site.conn) == (0, None, None)
    assert "Wrong address" in ben.get(f"/projects/{no}").text
    reply = ben.post("/payments/1", **INVOICE | {"invoice_no": "r1"}, version="2")
    assert reply.status_code == 422 and "was cancelled" in reply.text
    assert ben.post("/payments/1", **INVOICE | {"invoice_no": "R2"}, version="2").status_code == 303


def test_invoice_with_money_received_cannot_be_cancelled(site):
    admin = site("admin")
    open_invoice(admin)
    admin.post("/payments/1", **INVOICE, received="400", version="1")
    admin.post("/payments/1/cancel-invoice", reason="Wrong address")
    assert stored(site.conn) == (40000, None, "R1")


# --- Excel import, demo data, upgrade -----------------------------------------

def test_import_reads_paid_dates_and_partial_amounts(conn, users):
    book = Workbook()
    for row in (["Projekt-Nr.", "Projektname", "Kunde", "Projektleiter", "Bereich", "Beginn", "Ende", "Auftragswert", "Ist 2026"],
                ["A", "Alt", "Muster AG", "Ben Muster", "01", "01.01.2026", "31.12.2026", 300, 120]):
        book.active.append(row)
    pay = book.create_sheet("Zahlungen")
    for row in (["Projekt-Nr.", "Beschreibung", "Betrag", "Geplant am", "Rechnungs-Nr.", "Rechnungsdatum", "Bezahlt am", "Erhalten"],
                ["A", "1", 100, "01.02.2026", "R1", "01.02.2026", "20.02.2026", None],
                ["A", "2", 100, "01.03.2026", "R2", "01.03.2026", None, "40,00 €"],
                ["A", "3", 100, "01.04.2026", "R3", "01.04.2026", None, None]):
        pay.append(row)
    out = BytesIO()
    book.save(out)
    plan = plan_import(conn, users["admin"], out.getvalue())
    with tx(conn):
        commit_import(conn, users["admin"], store_preview(conn, users["admin"], "old.xlsx", plan))
    assert [r[0] for r in conn.execute("SELECT received_cents FROM payments ORDER BY id")] == [10000, 4000, 0]
    assert conn.execute("SELECT actual_cents FROM budgets").fetchone()[0] == 12000
    assert reg.list_payments(conn, users["ben"])[1]["outstanding_cents"] == 6000


def test_sample_list_has_actual_costs_only_for_past_years_and_not_for_cancelled_projects(conn, users):
    plan = plan_import(conn, users["admin"], (SAMPLES / "legacy_projects.xlsx").read_bytes())
    for row in plan["rows"]:
        costs = {year: actual for year, _, actual in row["budgets"] if actual}
        assert all(year <= 2026 for year in costs)
        assert bool(costs) == (row["data"].get("status", "active") != "cancelled"), row["legacy_ref"]


def test_project_manager_cannot_silence_an_overdue_invoice(conn, users, make):
    project = make("ben")
    form = {"description": "Rate", "amount": "100", "planned_date": "2026-01-01", "invoice_no": "R1",
            "invoice_date": "2026-01-01", "due_date": "2026-01-31", "received": "40"}
    with tx(conn):
        payment = reg.save_payment(conn, users["ben"], project, reg.clean_payment(form, 30))
    for change, field in (({"due_date": "2027-12-31"}, "due_date"), ({"received": "0"}, "received")):
        data = reg.clean_payment(form | change, 30)
        with pytest.raises(reg.RuleError) as exc, tx(conn):
            reg.save_payment(conn, users["ben"], project, data, payment, version=1)
        assert field in exc.value.errors
    with tx(conn):  # an admin can, and it is logged
        reg.save_payment(conn, users["admin"], project, reg.clean_payment(form | {"due_date": "2027-12-31"}, 30), payment, version=1)
    assert conn.execute("SELECT username FROM audit_log WHERE field = 'Due'").fetchone()[0] == "admin"
