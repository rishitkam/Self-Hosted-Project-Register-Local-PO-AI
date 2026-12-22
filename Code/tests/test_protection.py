"""Cases found by reviewing the finished app: lost updates, double booking, hidden text, silent losses."""
import sqlite3
from io import BytesIO

import pytest
from fastapi.testclient import TestClient
from openpyxl import Workbook, load_workbook
from reportlab.pdfgen import canvas

from app import db
from app import register as reg
from app.db import connect, init_db, tx
from app.excel_io import commit_import, export_workbook, plan_import, store_preview
from app.extraction.checks import review
from app.extraction.engines import FIELDS
from app.extraction.pdf import PdfError, page_image, read_pdf
from app.formats import parse_period
from app.security import LoginThrottle
from conftest import PASSWORD, project_data
from test_purchase_orders import PO1, PO6, form_of, upload

RATE = {"description": "Rate", "amount": "100,00", "planned_date": "2026-01-01"}
INVOICE = RATE | {"invoice_no": "R1", "invoice_date": "2026-01-01"}


def new_project(browser, **changes):
    return browser.post("/projects/new", **project_data(**changes)).headers["location"].split("/")[-1]


def payments(conn):
    return [tuple(r) for r in conn.execute("SELECT amount_cents, invoice_no, paid_date FROM payments ORDER BY id")]


def actions(conn):
    return {(r[0], r[1], r[2]) for r in conn.execute("SELECT entity, action, field FROM audit_log")}


# --- payments and budgets -----------------------------------------------------

def test_old_payment_form_cannot_undo_paid(site):
    admin = site("admin")
    no = new_project(admin, pm_id="1")
    admin.post(f"/projects/{no}/payments/new", **INVOICE)
    admin.post("/payments/1/paid")
    assert admin.post("/payments/1", **INVOICE, version="1").status_code == 409
    assert payments(site.conn) == [(10000, "R1", reg.today())]


def test_old_budget_form_cannot_overwrite(site):
    ben = site("ben")
    no = new_project(ben)
    assert ben.post(f"/projects/{no}/budgets", year="2027", planned="10", actual="5", budget_version="1").status_code == 303
    assert ben.post(f"/projects/{no}/budgets", year="2027", planned="10", actual="0", budget_version="1").status_code == 409
    assert tuple(site.conn.execute("SELECT planned_cents, actual_cents FROM budgets").fetchone()) == (1000, 500)


def test_budget_amount_without_year_is_not_dropped(site):
    ben = site("ben")
    reply = ben.post(f"/projects/{new_project(ben)}/budgets", year="", planned="5.000", actual="", budget_version="1")
    assert reply.status_code == 422 and "amount but no year" in reply.text and "5.000" in reply.text
    reply = ben.post(f"/projects/{new_project(ben)}/budgets", year="", planned="5000 euros", actual="", budget_version="1")
    assert reply.status_code == 422 and "5000 euros" in reply.text  # an amount that cannot be read is not dropped either


def test_project_manager_cannot_take_back_an_issued_invoice(site):
    ben, admin = site("ben"), site("admin")
    no = new_project(ben)
    ben.post(f"/projects/{no}/payments/new", **INVOICE)
    for change in ({"invoice_no": "", "invoice_date": ""}, {"amount": "1"}, {"invoice_no": "R2"}):
        assert ben.post("/payments/1", **INVOICE | change, version="1").status_code == 422, change
    ben.post("/payments/1/delete")
    assert payments(site.conn) == [(10000, "R1", None)]
    ben.post("/payments/1/paid")
    assert "Only an admin" in ben.post("/payments/1", **INVOICE, version="2").text
    assert admin.post("/payments/1", **INVOICE, version="2").status_code == 303  # an admin can correct a mistake
    assert payments(site.conn) == [(10000, "R1", None)]


def test_planned_payment_can_be_changed_and_removed(site):
    ben = site("ben")
    no = new_project(ben)
    ben.post(f"/projects/{no}/payments/new", **RATE)
    assert ben.get(f"/projects/{no}/payments/new").status_code == 200
    assert ben.post("/payments/1", **RATE | {"amount": "250"}, version="1").status_code == 303
    assert payments(site.conn) == [(25000, None, None)]
    ben.post("/payments/1/delete")
    assert payments(site.conn) == []


@pytest.mark.parametrize("change, field", [
    ({"due_date": "2025-12-31"}, "due_date"), ({"paid_date": "2025-12-31"}, "paid_date"),
    ({"paid_date": "2099-01-01"}, "paid_date"), ({"invoice_no": ""}, "invoice_no"), ({"invoice_date": ""}, "invoice_date"),
    ({"amount": "99999999999999999"}, "amount"), ({"invoice_date": "9999-12-31"}, "invoice_date")])
def test_impossible_payments_are_refused(change, field):
    with pytest.raises(reg.RuleError) as exc:
        reg.clean_payment(INVOICE | change, 30)
    assert field in exc.value.errors


def test_invoice_number_is_unique_regardless_of_capitals(conn, users, make):
    p = make()
    with tx(conn):
        reg.save_payment(conn, users["ben"], p, reg.clean_payment(INVOICE, 30))
    with pytest.raises(reg.RuleError, match="already used"), tx(conn):
        reg.save_payment(conn, users["ben"], p, reg.clean_payment(INVOICE | {"invoice_no": "r1"}, 30))


def test_absurd_addresses_give_a_normal_error_page(site):
    ben = site("ben")
    for url in ("/payments/99999999999999999999999", "/payments/abc", "/po/99999999999999999999999"):
        reply = ben.get(url)
        assert reply.status_code == 404 and "Not found" in reply.text, url
    assert site("admin").get("/log?page=99999999999999999999").status_code == 200


# --- change log ---------------------------------------------------------------

def test_every_kind_of_change_is_logged(site):
    admin = site("admin")
    no = new_project(admin, pm_id="1")
    p = dict(reg.get_project(site.conn, no))
    steps = [
        (f"/projects/{no}/edit", p | {"contract": "48.500,00", "title": "Neu"}, ("project", "changed", "Title")),
        (f"/projects/{no}/budgets", {"year": "2027", "planned": "5", "actual": "1", "budget_version": "1"},
         ("budget", "changed", "Actual 2027")),
        (f"/projects/{no}/payments/new", RATE, ("payment", "created", "")),
        ("/payments/1", RATE | {"amount": "1", "version": "1"}, ("payment", "changed", "Amount (net)")),
        ("/payments/1/delete", {}, ("payment", "removed", "")),
        ("/users", {"username": "eva", "full_name": "Eva Test", "role": "pm", "password": PASSWORD}, ("user", "created", "")),
        ("/users/5", {"role": "admin", "active": "1", "password": "another-password"}, ("user", "changed", "Role")),
        ("/areas", {"code": "06", "name": "Neu", "new": "1", "active": "1"}, ("practice area", "created", "")),
        ("/areas", {"code": "06", "name": "Anders"}, ("practice area", "changed", "Name")),
        ("/prompt", {"system_text": "a", "user_text": "{document_text}"}, ("prompt", "new version", "Active version")),
        ("/prompt/1/activate", {}, ("prompt", "changed", "Active version")),
        ("/settings", {"company_name": "Wir GmbH", "engine": "rules", "ollama_url": "http://127.0.0.1:9", "ollama_model": "",
                       "openai_url": "http://127.0.0.1:9", "openai_model": "", "timeout_s": "30"},
         ("settings", "changed", "company_name")),
        ("/password", {"old": PASSWORD, "new": "another-password"}, ("user", "changed", "Password"))]
    for url, data, expected in steps:
        before = len(site.conn.execute("SELECT 1 FROM audit_log").fetchall())
        reply = admin.post(url, **{k: v for k, v in data.items() if v is not None})
        assert reply.status_code == 303, (url, reply.status_code)
        assert len(site.conn.execute("SELECT 1 FROM audit_log").fetchall()) > before, url
        assert expected in actions(site.conn), url
    assert admin.get("/export.xlsx").status_code == 200
    assert ("export", "exported", "") in actions(site.conn)


def test_log_row_cannot_be_replaced(conn, make):
    make()
    with pytest.raises(sqlite3.IntegrityError, match="change log cannot"):
        conn.execute("INSERT OR REPLACE INTO audit_log (id, ts, username, source, entity, entity_ref, action)"
                     " VALUES (1, 'x', 'x', 'x', 'x', 'x', 'x')")


def test_purchase_order_steps_are_logged(site):
    ben = site("ben")
    first = upload(ben, PO1)
    ben.post(first + "/reread", reader="rules:")
    ben.post(first + "/reject")
    url = upload(ben, PO6)
    ben.post(url + "/confirm", **form_of(site.conn, url) | {"m_amount": ["30.000,00", "34.000,00"]}, checked="1", ack_contract="1",
             ack_start_date="1")
    got = {(a, f) for e, a, f in actions(site.conn) if e == "purchase order"}
    assert {("uploaded", ""), ("read again", ""), ("rejected", ""), ("confirmed", ""),
            ("corrected by hand", "Payment schedule"), ("warning accepted", "Warning accepted")} <= got


# --- purchase orders ----------------------------------------------------------

def test_same_pdf_cannot_be_booked_on_another_project(site):
    ben = site("ben")
    no = new_project(ben, client="Stadtwerke Beispielstadt GmbH")
    first, second = upload(ben, PO1), upload(ben, PO1)
    assert ben.post(first + "/confirm", **form_of(site.conn, first), checked="1").status_code == 303
    reply = ben.post(second + "/confirm", **form_of(site.conn, second), checked="1", target=no)
    assert reply.status_code == 422 and "already in the register" in reply.text
    assert len(payments(site.conn)) == 3


def test_second_order_of_a_project_is_also_found_as_duplicate(site):
    ben = site("ben")
    new_project(ben, client="Stadtwerke Beispielstadt GmbH", po_number="A-1, SWB-2027-00418")
    url = upload(ben, PO1)
    assert "already in the register" in ben.post(url + "/confirm", **form_of(site.conn, url), checked="1").text


def test_changed_values_are_checked_again(site):
    ben = site("ben")
    url = upload(ben, PO1)
    form = form_of(site.conn, url) | {"checked": "1", "contract": "999"}
    reply = ben.post(url + "/confirm", **form)
    assert reply.status_code == 422 and "The payments add up to 85.100,00 €" in reply.text
    assert ben.post(url + "/confirm", **form, ack_milestones="1").status_code == 303


def test_order_cannot_be_saved_to_a_project_of_someone_else(site):
    ben, clara = site("ben"), site("clara")
    no = new_project(clara)
    url = upload(ben, PO1)
    assert ben.post(url + "/confirm", **form_of(site.conn, url), checked="1", target=no, ack_target="1").status_code == 403
    assert payments(site.conn) == []


def test_decision_is_final(site):
    ben = site("ben")
    url = upload(ben, PO1)
    ben.post(url + "/confirm", **form_of(site.conn, url), checked="1")
    for step in ("/reject", "/reread", "/confirm"):
        assert ben.post(url + step, reader="rules:").status_code == 409
    assert site.conn.execute("SELECT status FROM po_drafts").fetchone()[0] == "confirmed"


def test_order_moves_with_the_project(site):
    ben, admin = site("ben"), site("admin")
    url = upload(ben, PO1)
    no = ben.post(url + "/confirm", **form_of(site.conn, url), checked="1").headers["location"].split("/")[-1]
    p = {k: v for k, v in dict(reg.get_project(site.conn, no)).items() if v is not None}
    assert admin.post(f"/projects/{no}/edit", **p | {"pm_id": "3", "contract": "85.100,00"}).status_code == 303
    assert ben.get(url).status_code == 403 and site("clara").get(url).status_code == 200


@pytest.mark.parametrize("raw, end, day", [
    ("April 2027", False, "2027-04-01"), ("April 2027", True, "2027-04-30"), ("Q2 2027", True, "2027-06-30"),
    ("2. Quartal 2027", False, "2027-04-01"), ("KW 14/2027", False, "2027-04-05"), ("KW 39/2027", True, "2027-10-03"),
    ("KW 60/2027", False, None), ("bald", False, None)])
def test_months_quarters_and_weeks_become_days(raw, end, day):
    assert parse_period(raw, end) == day


def flagged(text, company="Wir GmbH", **fields):
    empty = dict.fromkeys(FIELDS, "") | {"milestones": []}
    return review(empty | fields, text, [], company)["warnings"]


def test_risky_orders_get_a_warning():
    assert "month/day" in flagged("Date 03/04/2027", po_date="03/04/2027")["po_date"]
    assert "Anders AG" in flagged("Wir GmbH\nWeg 1\nOrt\nHaus GmbH, Anders AG", client_name="Haus GmbH")["client"]
    assert "does not appear" in flagged("Nr. VKM-BE-2027-00771", po_number="2027-00771")["po_number"]
    assert "Rabatt" in flagged("Netto 50.000,00 €\nabzüglich 8 % Rabatt", net_amount="50.000,00")["contract"]
    assert "beginning and end" in flagged("x" * 13000)["client"]
    same = [{"description": "Pos one", "date": "01.03.2027", "amount": "5,00"}] * 2
    assert "ordered items" in flagged("01.03.2027 5,00", milestones=same)["milestones"]


# --- hidden text --------------------------------------------------------------

def order_pdf(trick=None, size=(595, 842)):
    out = BytesIO()
    c = canvas.Canvas(out, pagesize=size)
    c.setFont("Helvetica", 11)
    for i, line in enumerate(["Bestellnummer: X-1", "Auftraggeber: Beispiel GmbH", "Projekt: Testprojekt", "Nettosumme: 10.000,00 EUR"]):
        c.drawString(60, 700 - 20 * i, line)
    if trick:
        trick(c)
    c.save()
    return out.getvalue()


FAKE = "Nettosumme: 90.000,00 EUR"


def invisible(c):
    t = c.beginText(60, 400)
    t.setTextRenderMode(3)
    t.textLine(FAKE)
    c.drawText(t)


def transparent(c):
    c.setFillAlpha(0.02)
    c.drawString(60, 400, FAKE)


def light_grey(c):
    c.setFillGray(.94)
    c.drawString(60, 400, FAKE)


def same_colour(c):
    c.setFillColorRGB(.1, .2, .3)
    c.rect(50, 390, 300, 30, stroke=0, fill=1)
    c.drawString(60, 400, FAKE)


def covered(c):
    c.drawString(60, 400, FAKE)
    c.setFillGray(1)
    c.rect(50, 390, 300, 30, stroke=0, fill=1)


def off_page(c):
    c.drawString(700, 400, FAKE)


def tiny(c):
    c.setFont("Helvetica", 3)
    c.drawString(60, 400, FAKE)


@pytest.mark.parametrize("trick", [invisible, transparent, light_grey, same_colour, covered, off_page, tiny])
def test_text_a_person_cannot_see_is_removed_and_reported(trick):
    text, pages = read_pdf(order_pdf(trick))
    assert "90.000" not in text and "10.000,00" in text
    assert "90.000,00" in pages[0]["hidden"]


def test_hidden_text_needs_a_tick_before_saving(site):
    ben = site("ben")
    url = upload(ben, "PO7_DE_hidden_instruction.pdf")
    form = form_of(site.conn, url) | {"checked": "1"}
    assert ben.post(url + "/confirm", **form).status_code == 422
    assert ben.post(url + "/confirm", **form, ack_hidden="1").status_code == 303


def test_oversized_pages_are_refused_quickly():
    with pytest.raises(PdfError, match="very large pages"):
        read_pdf(order_pdf(size=(9000, 9000)))
    with pytest.raises(PdfError, match="far more text"):
        read_pdf(order_pdf(lambda c: [c.drawString(10, y % 800, "x" * 300) for y in range(1200)]))
    assert len(page_image(order_pdf(), 1)) < 500_000


# --- login --------------------------------------------------------------------

def test_stranger_cannot_lock_out_a_colleague():
    throttle = LoginThrottle()
    assert [throttle.allow("ben", "10.0.0.9") for _ in range(6)] == [True] * 5 + [False]
    assert not throttle.allow("BEN", "10.0.0.9")
    assert throttle.allow("ben", "10.0.0.5")


def test_guessing_across_many_names_is_stopped():
    throttle = LoginThrottle()
    assert sum(throttle.allow(f"user{i}", "10.0.0.9") for i in range(100)) == 40


def test_block_ends_after_the_pause():
    throttle = LoginThrottle(window=0)
    assert all(throttle.allow("ben", "x") for _ in range(20))


def test_copied_cookie_is_worthless_after_sign_out(site):
    ben = site("ben")
    thief = TestClient(site.app, follow_redirects=False, cookies=dict(ben.http.cookies))
    assert thief.get("/").status_code == 200
    ben.post("/logout")
    assert thief.get("/").status_code == 303


def test_security_headers_and_cookie(site):
    reply = TestClient(site.app).get("/login")
    assert "default-src 'self'" in reply.headers["content-security-policy"]
    assert "httponly" in reply.headers["set-cookie"].lower() and "samesite=strict" in reply.headers["set-cookie"].lower()


def test_start_page_helps_when_there_are_no_users(tmp_path):
    from app.main import create_app
    assert "no users yet" in TestClient(create_app(tmp_path)).get("/login").text


# --- Excel --------------------------------------------------------------------

HEAD = ["Projekt-Nr.", "Projektname", "Kunde", "Projektleiter", "Bereich", "Status", "Beginn", "Ende", "Auftragswert"]
PAY = ["Projekt-Nr.", "Beschreibung", "Betrag", "Geplant am"]


def row(number, **changes):
    values = dict(zip(HEAD, [number, f"Titel {number}", "Beispiel GmbH", "Ben Muster", "02", "aktiv", "01.01.2026", "31.12.2026", 1000]))
    return list((values | changes).values())


def book(**sheets):
    wb = Workbook()
    wb.remove(wb.active)
    for name, rows in sheets.items():
        ws = wb.create_sheet(name)
        for r in rows:
            ws.append(r)
    out = BytesIO()
    wb.save(out)
    return out.getvalue()


def run(conn, user, data, **kw):
    plan = plan_import(conn, user, data, **kw)
    with tx(conn):
        return plan, commit_import(conn, user, store_preview(conn, user, "list", plan))


def test_all_year_sheets_are_imported(conn, users):
    plan, saved = run(conn, users["admin"], book(J2024=[HEAD, row("A")], J2025=[HEAD, row("B")], Info=[["Hinweis"]]))
    assert saved == 2 and any("Info is not imported" in n for n in plan["notes"])


def test_payments_of_refused_projects_are_reported(conn, users):
    plan = plan_import(conn, users["admin"], book(P=[HEAD, row("A", Kunde=None), row("B")], Z=[
        PAY, ["A", "x", 500, "01.02.2026"], ["B", "y", 100, "01.02.2026"], [None, "z", 7, "01.02.2026"]]))
    assert [(e["ref"], e["cents"]) for e in plan["payment_errors"]] == [("A", 50000), ("", 700)]
    assert (plan["totals"]["payments_file"], plan["totals"]["payments_import"]) == (60700, 10000)


def test_second_import_reports_changes_and_new_payments(conn, users):
    run(conn, users["admin"], book(P=[HEAD, row("A")], Z=[PAY, ["A", "x", 500, "01.02.2026"]]))
    plan = plan_import(conn, users["admin"], book(P=[HEAD, row("A", Auftragswert=2000)], Z=[
        PAY, ["A", "x", 500, "01.02.2026"], ["A", "neu", 9, "01.03.2026"]]))
    assert "another contract value" in plan["rows"][0]["messages"][1]
    assert [e["cents"] for e in plan["payment_errors"]] == [900]


def test_projects_without_number_are_not_duplicated(conn, users):
    data = book(P=[HEAD, row(None)])
    assert [run(conn, users["admin"], data)[1] for _ in range(2)] == [1, 0]


@pytest.mark.parametrize("change, key, value", [
    ({"Status": "in Bearbeitung"}, "status", "active"), ({"Status": "???", "Ende": "31.12.2050"}, "status", "active"),
    ({"Projektleiter": "Muster, Ben"}, "pm_id", 2), ({"Beginn": "01.02.25"}, "start_date", "2025-02-01"),
    ({"Beginn": 45292}, "start_date", "2024-01-01"), ({"Beginn": "2024-02-01 00:00:00"}, "start_date", "2024-02-01"),
    ({"Auftragswert": "45 T€"}, "contract_cents", 4500000), ({"Auftragswert": "45.000,00 EUR netto"}, "contract_cents", 4500000),
    ({"Projektleiter": "Eva Weg"}, "notes", "Project manager in the old list: Eva Weg")])
def test_usual_spellings_in_old_lists(conn, users, change, key, value):
    plan = plan_import(conn, users["admin"], book(P=[HEAD, row("A", **change)]))
    assert plan["rows"][0]["data"][key] == value, plan["rows"][0]["messages"]


def test_vtiger_csv_export(conn, users):
    csv = ("\ufeffProject Name,Project No,Related to,Assigned To,Status,Start Date,Target End Date,Target Budget,Progress\n"
           "Leitbild,PROJ1,Müller GmbH,Ben Muster,in progress,2026-01-05,2026-09-30,12000.00,40%\n").encode()
    plan = plan_import(conn, users["admin"], csv, "vtiger.csv")
    assert plan["rows"][0]["state"] == "error"  # vtiger has no practice area
    plan, saved = run(conn, users["admin"], csv, filename="vtiger.csv", default_area="01")
    assert saved == 1 and "Progress" in plan["notes"][0]
    assert site_project(conn) == ("26.01.001", "Leitbild", "active", 1200000)


def site_project(conn):
    return tuple(conn.execute("SELECT project_no, title, status, contract_cents FROM projects").fetchone())


def test_one_row_cannot_block_the_number_range(conn, users):
    assert "far above" in plan_import(conn, users["admin"], book(P=[HEAD, row("26.02.999")]))["rows"][0]["messages"][0]


def test_import_is_refused_if_the_register_changed_meanwhile(conn, users):
    plan = plan_import(conn, users["admin"], book(P=[HEAD, row("A")]))
    conn.execute("UPDATE users SET active = 0 WHERE username = 'ben'")
    with pytest.raises(reg.RuleError, match="changed since"), tx(conn):
        commit_import(conn, users["admin"], store_preview(conn, users["admin"], "list", plan))


def test_export_shows_the_values_of_the_database(conn, users, make):
    p = make()
    with tx(conn):
        reg.save_budgets(conn, users["ben"], p, [(2027, 4000000, 123456), (2028, 850000, 0)])
        reg.save_payment(conn, users["ben"], p, reg.clean_payment(INVOICE | {"paid_date": "2026-02-01"}, 30))
        reg.save_payment(conn, users["ben"], p, reg.clean_payment(INVOICE | {"invoice_no": "R2", "amount": "20"}, 30))
    wb = load_workbook(BytesIO(export_workbook(conn, users["ben"])))

    def line(name, number=5):
        ws = wb[name]
        return {ws.cell(4, c).value: ws.cell(number, c).value for c in range(1, ws.max_column + 1)}
    first = line("Projects")
    assert [first[k] for k in ("Contract value", "Invoiced", "Paid", "Overdue", "Not yet invoiced")] == [48500, 120, 100, 20, 48380]
    budget = line("Budget by year")
    assert [budget[k] for k in ("Planned 2027", "Actual 2027", "Planned 2028")] == [40000, 1234.56, 8500]
    assert (line("Payments", 5)["Amount"], line("Payments", 6)["Status"]) == (100, "Overdue")
    assert wb["Payments"]["A6"].fill.fgColor.rgb.endswith("FBE3DC")


def test_control_characters_cannot_break_the_export(conn, users, make):
    make(title="Bad\x01title", notes="a\x0bb")
    conn.execute("INSERT INTO purchase_orders (project_id, client_id, number, created_at)"
                 " SELECT id, client_id, 'x' || char(2), created_at FROM projects")  # even if it got in some other way
    assert load_workbook(BytesIO(export_workbook(conn, users["ben"])))["Projects"]["B5"].value == "Bad title"


# --- other --------------------------------------------------------------------

@pytest.mark.parametrize("term", ["wärme", "WÄRME", "Wa\u0308rme"])
def test_search_ignores_capitals_also_for_umlauts(site, term):
    ben = site("ben")
    no = new_project(ben, title="Wärmekonzept")
    assert no in ben.get(f"/projects?q={term}").text
    assert no in site("admin").get(f"/log?q={term}").text


def test_clients_are_not_duplicated_by_capitals(make):
    assert make(client="Müller GmbH")["client_id"] == make(client="MÜLLER  GMBH")["client_id"]


def test_later_release_upgrades_a_database_once(tmp_path, monkeypatch):
    path = tmp_path / "register.db"
    init_db(path)
    monkeypatch.setattr(db, "MIGRATIONS", [["ALTER TABLE clients ADD COLUMN city TEXT"]])
    init_db(path)
    init_db(path)  # a second start must not run the step again
    c = connect(path)
    assert "city" in [r["name"] for r in c.execute("PRAGMA table_info(clients)")]
    c.execute("PRAGMA user_version = 1")
    c.close()
    with pytest.raises(RuntimeError, match="trial version"):
        init_db(path)


def test_overview_counts_match_the_list(conn, users, make):
    p = make()
    with tx(conn):
        reg.save_payment(conn, users["ben"], p, reg.clean_payment(INVOICE, 30))
    for name, number in (("ben", 1), ("clara", 0), ("admin", 1)):
        assert reg.overdue_count(conn, users[name]) == number == len(reg.list_payments(conn, users[name]))
