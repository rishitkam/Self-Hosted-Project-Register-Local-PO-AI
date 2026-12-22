"""Combinations of features that were built one by one, and rules that no other test would miss."""
import json
import logging
import re
from io import BytesIO

import pytest
from openpyxl import load_workbook

import manage
from app import register as reg
from app import routes_admin, routes_po, routes_projects
from app.db import tx
from app.excel_io import plan_import
from app.security import LoginThrottle, check_password, hash_password
from conftest import PASSWORD, project_data
from test_protection import HEAD, INVOICE, PAY, RATE, book, new_project, row
from test_purchase_orders import PO1, form_of, upload
from test_undo_import import admin_of, load

OPEN_TO_ALL = {"/", "/projects", "/projects/new", "/invoices", "/export.xlsx", "/po"}  # for everybody who is signed in


def entries(conn, action, entity="%"):
    """Who did it, which field, before and after."""
    return [tuple(r) for r in conn.execute("SELECT username, field, old_value, new_value FROM audit_log"
                                           " WHERE action LIKE ? AND entity LIKE ? ORDER BY id", (action, entity))]


# --- rights and versions ------------------------------------------------------

def test_every_address_is_closed_to_strangers_and_to_other_project_managers(site):
    """Goes through the list of routes, so an address that is added later is checked as well."""
    visitor, ben, clara, forger = site(), site("ben"), site("clara"), site("ben")
    no = new_project(ben, po_number="A-1")
    ben.post(f"/projects/{no}/payments/new", **INVOICE)
    upload(ben, PO1)
    forger.token = "wrong"
    before = list(site.conn.iterdump())
    for module in (routes_projects, routes_po, routes_admin):
        for route in module.router.routes:
            url = re.sub(r"\{\w+\}", "1", route.path.replace("{project_no}", no))
            post = "POST" in route.methods

            def reply(browser):
                return browser.post(url, version="1", reason="x") if post else browser.get(url)
            assert reply(visitor).headers["location"] == "/login", url
            if route.path not in OPEN_TO_ALL:
                assert reply(clara).status_code == 403, url
            if post:
                assert reply(forger).status_code == 400, url
    assert list(site.conn.iterdump()) == before


def test_a_form_without_its_version_is_refused(site):
    ben = site("ben")
    no = new_project(ben, split="1")
    ben.post(f"/projects/{no}/payments/new", **INVOICE)
    assert ben.post(f"/projects/{no}/edit", **project_data(title="Alt")).status_code == 409
    assert ben.post(f"/projects/{no}/budgets", year="2027", planned="1", actual="0").status_code == 409
    assert ben.post("/payments/1", **INVOICE | {"due_date": "2027-01-01"}).status_code == 409
    assert entries(site.conn, "changed", "budget")[0][3] == "40.416,66 €" and not entries(site.conn, "changed", "p%")


# --- first password -----------------------------------------------------------

def test_password_from_an_admin_must_be_changed_first(site):
    admin, eva = site("admin"), site()
    admin.post("/users", username="eva", full_name="Eva Test", role="pm", password="from-the-admin")

    def sign_in(password):
        assert eva.post("/login", username="eva", password=password).headers["location"] == "/"
        eva.token = eva._token("/password")
    sign_in("from-the-admin")
    assert eva.get("/").headers["location"] == eva.get("/export.xlsx").headers["location"] == "/password"
    assert eva.post("/projects/new", **project_data()).headers["location"] == "/password"
    assert site.conn.execute("SELECT count(*) FROM projects").fetchone()[0] == 0
    assert eva.post("/password", old="from-the-admin", new="from-the-admin").status_code == 422
    assert eva.post("/password", old="from-the-admin", new="only-eva-knows").headers["location"] == "/"
    assert eva.get("/").status_code == 200

    user_id = site.conn.execute("SELECT id FROM users WHERE username = 'eva'").fetchone()[0]
    admin.post(f"/users/{user_id}", role="pm", active="1")  # another change does not ask for a new password
    sign_in("only-eva-knows")
    assert eva.get("/").status_code == 200
    admin.post(f"/users/{user_id}", role="pm", active="1", password="reset-by-admin")
    sign_in("reset-by-admin")
    assert eva.get("/").headers["location"] == "/password"
    assert entries(site.conn, "changed", "user")[-1] == ("admin", "Password", "", "(not shown)")


def test_own_and_documented_passwords_stay(site):
    admin = site("admin")
    admin.post("/users/1", role="admin", active="1", password="chosen-by-myself")
    assert admin.get("/").status_code == 200
    with tx(site.conn):
        manage.add_user(site.conn, "demo", "Demo Person", "pm", "documented-password")
    assert site.conn.execute("SELECT must_change FROM users WHERE username = 'demo'").fetchone()[0] == 0


@pytest.mark.parametrize("host, https, warned", [
    ("0.0.0.0", "", True), ("0.0.0.0", "1", False), ("127.0.0.1", "", False)])
def test_start_warns_if_the_network_can_listen(tmp_path, monkeypatch, caplog, capsys, host, https, warned):
    monkeypatch.setattr(manage, "DATA", tmp_path)
    monkeypatch.setenv("REGISTER_HTTPS", https)
    monkeypatch.setattr("uvicorn.run", lambda *args, **kwargs: None)
    with caplog.at_level(logging.WARNING, "register"):
        manage.serve(manage.argparse.Namespace(host=host, port=1, allow_demo=False))
    assert ("REGISTER_HTTPS=1" in caplog.text) == ("REGISTER_HTTPS=1" in capsys.readouterr().out) == warned


# --- orders, payments and undo together ---------------------------------------

def test_undo_keeps_a_client_who_only_sent_an_order(site):
    """The order in Anna's project came from another company, which has no project of its own."""
    admin = site("admin")
    no = new_project(admin, pm_id="1")
    url = upload(admin, PO1)
    form = form_of(site.conn, url) | {"pm_id": "1", "checked": "1", "target": no}
    assert admin.post(url + "/confirm", **form).status_code == 422
    assert admin.post(url + "/confirm", **form, ack_target="1").status_code == 303
    import_id = load(site.conn, admin_of(site))
    assert admin.post(f"/import/{import_id}/undo").status_code == 303
    assert [r[0] for r in site.conn.execute("SELECT project_no FROM projects")] == [no]
    assert "Stadtwerke Beispielstadt GmbH" in admin.get(f"/projects/{no}").text
    # The tick that allowed this is in the change log, with the name of the person.
    who, _, _, message = entries(site.conn, "warning accepted")[-1]
    assert who == "admin" and "Beispiel GmbH" in message and "Stadtwerke Beispielstadt GmbH" in message


def test_accepted_difference_between_payments_and_order_is_logged(site):
    ben = site("ben")
    url = upload(ben, PO1)
    form = form_of(site.conn, url) | {"checked": "1", "contract": "90.000,00"}
    assert ben.post(url + "/confirm", **form).status_code == 422
    assert ben.post(url + "/confirm", **form, ack_milestones="1").status_code == 303
    who, _, _, message = entries(site.conn, "warning accepted")[-1]
    assert who == "ben" and "85.100,00 €" in message and "90.000,00 €" in message


def test_several_numbers_in_one_order_are_refused(site):
    """Saved as one row, the order 'A-2' alone would later be booked a second time."""
    ben = site("ben")
    no = new_project(ben)
    assert ben.post(f"/projects/{no}/orders/new", po_number="A-1, A-2", value="10").status_code == 422
    assert new_project(ben, po_number="A-1, A-2")  # the form of a new project makes two orders of it
    assert ben.post(f"/projects/{no}/orders/new", po_number="a-2", value="10").status_code == 422


def test_an_order_is_found_again_by_hand_by_pdf_and_by_import(site):
    ben, admin = site("ben"), site("admin")
    no = new_project(ben, po_number="Änderung 1")
    assert ben.post(f"/projects/{no}/orders/new", po_number="änderung  1", value="10").status_code == 422

    url = upload(ben, PO1)  # from another client than the one of the project
    form = form_of(site.conn, url) | {"checked": "1", "target": no, "ack_target": "1"}
    assert ben.post(url + "/confirm", **form).status_code == 303
    number = form["po_number"].lower()
    assert ben.post(f"/projects/{no}/orders/new", po_number=number, value="10").status_code == 422
    url = upload(admin, PO1)
    for change in ({}, {"target": ""}, {"target": "", "po_number": "A new number for the same PDF"}):
        assert admin.post(url + "/confirm", **form | {"pm_id": "1"} | change).status_code == 422, change

    client = form["client"].upper()
    load(site.conn, admin_of(site), book(P=[[*HEAD, "Bestellnr"], [*row("A", Kunde=client), number],
                                            [*row("B", Kunde="Andere AG"), number]]))
    owners = [tuple(r) for r in site.conn.execute("SELECT o.number, c.name FROM purchase_orders o"
                                                  " JOIN clients c ON c.id = o.client_id ORDER BY o.id")]
    assert owners == [("Änderung 1", "Beispiel GmbH"), (form["po_number"], form["client"]), (number, "Andere AG")]


def test_another_client_takes_only_its_own_orders_along(site):
    ben = site("ben")
    no = new_project(ben, po_number="A-1", client="Wärme AG")
    url = upload(ben, PO1)
    ben.post(url + "/confirm", **form_of(site.conn, url) | {"checked": "1", "target": no, "ack_target": "1"})
    new_project(ben, client="KÄLTE AG")
    assert ben.post(f"/projects/{no}/edit", **project_data(client="Kälte AG"), version="1").status_code == 303
    assert [r[0] for r in site.conn.execute("SELECT c.name FROM purchase_orders o JOIN clients c ON c.id = o.client_id"
                                            " ORDER BY o.id")] == ["KÄLTE AG", "Stadtwerke Beispielstadt GmbH"]
    assert site.conn.execute("SELECT count(*) FROM clients").fetchone()[0] == 3  # Kälte AG is not a fourth one


def test_a_list_cannot_bring_an_invoice_number_a_second_time(conn, users, make):
    project, admin = make(), users["admin"]
    with tx(conn):
        reg.save_payment(conn, admin, project, reg.clean_payment(INVOICE, 30))
        reg.cancel_invoice(conn, admin, project, conn.execute("SELECT * FROM payments").fetchone(), "Wrong address")
    head = [*PAY, "Rechnungsnr", "Rechnungsdatum"]
    data = book(P=[HEAD, row("A")], Z=[head, *(["A", f"Rate {i}", 100, "01.02.2026", number, "01.02.2026"]
                                             for i, number in enumerate(["r1", "R2", "r2"], 1))])
    assert [e["row"] for e in plan_import(conn, admin, data)["payment_errors"]] == [2, 4]  # cancelled, twice in the list
    load(conn, admin, data)
    assert [r[0] for r in conn.execute("SELECT invoice_no FROM payments WHERE invoice_no IS NOT NULL")] == ["R2"]


def test_order_date_outside_of_this_century_is_a_typing_mistake(site):
    ben = site("ben")
    for day in ("0202-01-14", "2207-01-14", "x"):
        assert ben.post("/projects/new", **project_data(po_number="A", po_date=day)).status_code == 422, day


# --- totals -------------------------------------------------------------------

def euros(text):
    """All amounts on a page or a part of it, in the order in which they are printed."""
    return re.findall(r"[\d.]+,\d\d €", text)


def test_overview_invoices_project_and_export_show_the_same_totals(site):
    ben, clara = site("ben"), site("clara")
    no, stopped = new_project(ben, contract="1.000", split="1"), new_project(ben, contract="500", status="cancelled", split="1")
    new_project(ben, contract="4.000", status="planned")
    new_project(clara, contract="70.000", split="1")
    today = reg.today()
    for number, change in (
            (no, {"amount": "300", "invoice_no": "A", "invoice_date": "2026-01-01", "received": "100"}),  # overdue, partly paid
            (no, {"amount": "200", "invoice_no": "B", "invoice_date": today, "due_date": today}),  # due today, still open
            (no, {"amount": "50", "planned_date": today}),  # ready to invoice from today on
            (no, {"amount": "10", "invoice_no": "C", "invoice_date": "2026-01-01", "paid_date": "2026-01-05"}),
            (no, {"amount": "7", "planned_date": "2099-01-01"}),
            (stopped, {"amount": "70", "invoice_no": "D", "invoice_date": "2026-01-01"}),  # an invoice that was sent still counts
            (stopped, {"amount": "80"}), (stopped, {"amount": "90", "planned_date": "2099-01-01"})):  # never invoiced
        assert ben.post(f"/projects/{number}/payments/new", **RATE | change).status_code == 303
    overview = ben.get("/").text
    figures, budget = overview.split("</dl>")[0], overview.split('class="bar"', 1)[1]
    assert euros(figures) == ["270,00 €", "200,00 €", "50,00 €", "1.000,00 €"]  # overdue, open, to invoice, active contracts
    assert euros(budget) == ["833,33 €", "166,67 €"]  # 2027 and 2028, without the cancelled project
    for state, rows, amount, outstanding in (
            ("overdue", 2, "370,00 €", "270,00 €"), ("open", 1, "200,00 €", "200,00 €"), ("to_invoice", 1, "50,00 €", "0,00 €"),
            ("planned", 1, "7,00 €", "0,00 €"), ("paid", 1, "10,00 €", "0,00 €"), ("", 6, "637,00 €", "470,00 €")):
        page = ben.get(f"/invoices?state={state}").text
        assert page.count('<th scope="row"><a') == rows and euros(page.split("<tfoot>")[1]) == [amount, outstanding], state
    ben_row = site.conn.execute("SELECT * FROM users WHERE username = 'ben'").fetchone()
    assert reg.overdue_count(site.conn, ben_row) == 2  # the number in the menu
    assert euros(ben.get(f"/projects/{no}").text.split("<tfoot>")[-1])[:2] == ["567,00 €", "400,00 €"]
    sheet = load_workbook(BytesIO(ben.get("/export.xlsx").content))["Projects"]
    assert [[c.value for c in row[8:13]] for row in sheet.iter_rows(min_row=5, max_row=6)] == [
        [1000, 510, 110, 200, 490], [500, 70, 0, 70, 430]]  # contract, invoiced, paid, overdue, not yet invoiced


def test_paid_invoices_are_not_marked_as_overdue(site):
    ben = site("ben")
    no = new_project(ben)
    ben.post(f"/projects/{no}/payments/new", **INVOICE)
    assert len(reg.overdue_projects(site.conn)) == 1
    ben.post("/payments/1/paid", paid_date="2026-01-20")
    assert not reg.overdue_projects(site.conn)


def test_due_date_follows_the_payment_terms_of_the_project(site):
    ben = site("ben")
    for days in ("0", "14"):
        ben.post(f"/projects/{new_project(ben, payment_days=days)}/payments/new", **INVOICE | {"invoice_no": f"R{days}"})
    assert [r[0] for r in site.conn.execute("SELECT due_date FROM payments ORDER BY id")] == ["2026-01-01", "2026-01-15"]


def test_dates_of_an_issued_and_of_a_paid_invoice_stay(site):
    ben, admin = site("ben"), site("admin")
    ben.post(f"/projects/{new_project(ben)}/payments/new", **INVOICE)
    moved = INVOICE | {"invoice_date": "2026-03-01", "due_date": "2026-03-31"}  # would hide that it is overdue
    assert ben.post("/payments/1", **moved, version="1").status_code == 422
    for person, day in ((ben, "2026-01-20"), (ben, "2026-01-25"), (admin, "2026-01-30")):  # a second click, another day
        person.post("/payments/1/paid", paid_date=day)
    assert tuple(site.conn.execute("SELECT invoice_date, paid_date FROM payments").fetchone()) == ("2026-01-01", "2026-01-20")


# --- who did what -------------------------------------------------------------

def test_log_names_the_person_and_what_was_there_before(site):
    ben, admin = site("ben"), site("admin")
    no = new_project(ben, po_number="A-1")
    ben.post(f"/projects/{no}/payments/new", **RATE)
    ben.post("/payments/1/delete")
    admin.post("/orders/1/delete")
    ben.get("/export.xlsx?q=Test&status=active")
    ben.post(f"/projects/{no}/payments/new", **INVOICE)
    admin.post("/payments/2/cancel-invoice", reason="Wrong address")
    assert entries(site.conn, "removed") == [("ben", "", "100,00 €", ""), ("admin", "", "48.500,00 €", "")]
    who, _, _, filters = entries(site.conn, "exported")[0]
    assert who == "ben" and "Test" in filters and "Active" in filters
    assert entries(site.conn, "invoice cancelled") == [("admin", "", "R1", "Wrong address")]


def test_the_person_who_confirmed_an_order_is_kept(site):
    ben, admin = site("ben"), site("admin")
    url = upload(ben, PO1)
    admin.post(url + "/confirm", **form_of(site.conn, url) | {"checked": "1", "pm_id": "2", "title": "Neuer Titel"})
    assert site.conn.execute("SELECT u.username FROM po_drafts d JOIN users u ON u.id = d.decided_by").fetchone()[0] == "admin"
    assert entries(site.conn, "confirmed")[0][0] == "admin"
    read = json.loads(site.conn.execute("SELECT result_json FROM po_drafts").fetchone()[0])["values"]["title"]
    [(who, _, before, after)] = entries(site.conn, "corrected by hand")
    assert (who, before, after) == ("admin", read, "Neuer Titel")


def test_failed_reading_is_not_logged_as_read(site):
    ben = site("ben")
    url = upload(ben, PO1)
    site.conn.execute("UPDATE po_drafts SET model = 'qwen3:4b'")
    for pdf in site.app.state.uploads.glob("*.pdf"):
        pdf.unlink()
    ben.post(url + "/reread", reader="rules:")
    assert len(entries(site.conn, "read")) == len(entries(site.conn, "could not be read")) == 1
    [(who, _, earlier, _)] = entries(site.conn, "read again")
    assert (who, earlier) == ("ben", "qwen3:4b")


# --- rights of people who leave, passwords ------------------------------------

def test_projects_of_a_manager_who_left_stay_usable(site):
    ben, admin = site("ben"), site("admin")
    no = new_project(ben)
    admin.post("/users/2", role="pm")
    assert admin.post(f"/projects/{no}/edit", **project_data(pm_id="2", title="Neu"), version="1").status_code == 303
    assert admin.post(f"/projects/{no}/edit", **project_data(pm_id="3", title="Neu"), version="2").status_code == 303


def test_an_inactive_admin_does_not_count_as_the_last_one(site):
    admin = site("admin")
    admin.post("/users/4", role="admin")  # David becomes an admin, but his account is closed
    assert admin.post("/users/1", role="pm", active="1").status_code == 422


def test_overview_mentions_only_own_orders_to_check(site):
    upload(site("ben"), PO1)
    waiting = {name: site(name).get("/").text.count('href="/po"') for name in ("ben", "clara", "admin")}
    assert waiting == {"ben": 2, "clara": 1, "admin": 2}  # one is the menu


def test_passwords_and_signing_key_are_stored_safely(site):
    one, two = hash_password(PASSWORD), hash_password(PASSWORD)
    assert one != two and PASSWORD not in one and check_password(PASSWORD, one) and not check_password("x", one)
    key = site.app.state.db_path.parent / "secret.key"
    assert key.stat().st_mode & 0o077 == 0 and len(key.read_text()) == 64


# --- project numbers ----------------------------------------------------------

def test_an_old_number_never_moves_the_counter_back(conn, users, make):
    with tx(conn):
        reg.reserve_project_no(conn, "27.02.007")
        reg.reserve_project_no(conn, "27.02.003")
    assert make()["project_no"] == "27.02.008"


def test_numbers_of_the_list_are_taken_before_new_ones(conn, users):
    """The first row has no number in the new format. It must not get the number that the second row brings along."""
    days = {"Beginn": "01.01.2027", "Ende": "31.12.2027"}
    load(conn, users["admin"], book(P=[HEAD, row("A", **days), row("27.02.001", **days)]))
    assert {r["legacy_ref"]: r["project_no"] for r in conn.execute("SELECT * FROM projects")} == {
        "27.02.001": "27.02.001", "A": "27.02.002"}


# --- limits: the last value that is still allowed, and the first one that is not -------------------

def test_values_at_the_limits(site):
    ben, admin = site("ben"), site("admin")
    no = new_project(ben, start_date="2027-03-01", end_date="2027-03-01")  # a workshop of one day
    assert ben.post("/projects/new", **project_data(start_date="2027-03-02", end_date="2027-03-01")).status_code == 422
    assert ben.post(f"/projects/{no}/payments/new", **INVOICE, paid_date=INVOICE["invoice_date"]).status_code == 303
    for year, code in (("1999", 422), ("2100", 422), ("2000", 303)):
        assert ben.post(f"/projects/{no}/budgets", year=year, planned="1", actual="0", budget_version="1").status_code == code
    for length, code in ((9, 422), (10, 303)):
        new_user = {"username": f"user{length}", "full_name": "Eva Test", "role": "pm", "password": "x" * length}
        assert admin.post("/users", **new_user).status_code == code


def test_search_takes_every_sign_literally(site):
    ben = site("ben")
    no = new_project(ben)
    assert no in ben.get("/projects").text and no in ben.get("/projects?q=test").text
    for text in ("%25", "_", "%5C"):  # %25 is how an address writes a percent sign
        assert no not in ben.get(f"/projects?q={text}").text, text
        assert no not in site("admin").get(f"/log?q={text}").text, text


def test_new_practice_area_cannot_replace_an_old_one(site):
    assert site("admin").post("/areas", code="02", name="Neu", new="1", active="1").status_code == 422
    assert site.conn.execute("SELECT name FROM practice_areas WHERE code = '02'").fetchone()[0] != "Neu"


def test_confirmation_without_the_tick_makes_no_budget(site):
    ben = site("ben")
    url = upload(ben, PO1)
    form = form_of(site.conn, url) | {"checked": "1"}
    del form["split"]
    assert ben.post(url + "/confirm", **form).status_code == 303
    assert site.conn.execute("SELECT count(*) FROM budgets").fetchone()[0] == 0


def test_hidden_sheets_are_not_imported_but_mentioned(conn, users):
    wb = load_workbook(BytesIO(book(Liste=[HEAD, row("A")], Entwurf=[HEAD, row("B")])))
    wb["Entwurf"].sheet_state = "hidden"
    out = BytesIO()
    wb.save(out)
    plan = plan_import(conn, users["admin"], out.getvalue())
    assert [r["legacy_ref"] for r in plan["rows"]] == ["A"] and any("Entwurf" in note for note in plan["notes"])


def test_login_stays_closed_for_five_minutes(monkeypatch):
    clock = [1000.0]
    monkeypatch.setattr("app.security.time.monotonic", lambda: clock[0])
    throttle = LoginThrottle()
    assert [throttle.allow("ben", "10.0.0.5") for _ in range(6)] == [True] * 5 + [False]
    clock[0] += 299
    assert not throttle.allow("Ben", "10.0.0.5")
    clock[0] += 2
    assert throttle.allow("ben", "10.0.0.5")


def test_year_is_removed_by_clearing_its_row(site):
    """The hint under the budget table must be true."""
    ben = site("ben")
    no = ben.post("/projects/new", **project_data(split="1")).headers["location"].split("/")[-1]
    assert "clear the whole row" in ben.get(f"/projects/{no}").text
    version = site.conn.execute("SELECT budget_version FROM projects").fetchone()[0]
    reply = ben.post(f"/projects/{no}/budgets", year=["", "2028"], planned=["", "100"], actual=["", "0"], budget_version=version)
    assert reply.status_code == 303
    assert [r[0] for r in site.conn.execute("SELECT year FROM budgets")] == [2028]


def test_form_with_an_error_keeps_unticked_boxes(site):
    ben = site("ben")
    box = 'name="split" value="1"'
    assert f"{box} checked" in ben.get("/projects/new").text
    assert f"{box} checked" not in ben.post("/projects/new", **project_data(title="")).text
    assert f"{box} checked" in ben.post("/projects/new", **project_data(title="", split="1")).text


def test_all_wrong_payment_lines_are_named(site):
    ben = site("ben")
    url = upload(ben, PO1)
    form = form_of(site.conn, url) | {"checked": "1", "m_amount": ["x", "40.000,00", "y"]}
    page = ben.post(url + "/confirm", **form).text
    assert "Payment 1" in page and "Payment 3" in page and "Payment 2" not in page


def test_browser_asks_for_the_current_design(site):
    """Otherwise an updated app is shown with the old style file."""
    visitor = site()
    assert visitor.get("/static/app.css").headers["cache-control"] == "no-cache"
    assert visitor.get("/login").headers["cache-control"] == "no-store"


def test_order_pictures_are_not_kept_by_the_browser(site):
    visitor = site("admin")
    page = upload(visitor, PO1)
    picture = visitor.get(f"{page}/page/1.png")
    assert picture.headers["content-type"] == "image/png" and picture.headers["cache-control"] == "no-store"


def test_backup_holds_the_database_and_the_pdfs(site, tmp_path, monkeypatch, capsys):
    upload(site("admin"), PO1)
    data = tmp_path / "site"
    monkeypatch.setattr(manage, "DATA", data)
    target = tmp_path / "copy"
    for new in (1, 0):  # the second night has nothing new to copy
        manage.backup(manage.argparse.Namespace(folder=target))
        assert f"New PDFs copied: {new}." in capsys.readouterr().out
    name = next((data / "uploads").glob("*.pdf")).name
    assert (target / "uploads" / name).read_bytes() == (data / "uploads" / name).read_bytes()
    assert list(target.glob("register-*.db"))
