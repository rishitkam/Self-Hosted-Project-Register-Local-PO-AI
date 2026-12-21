"""Several purchase orders per project: booking, uniqueness, rights, upgrade, Excel."""
from io import BytesIO

import pytest
from openpyxl import Workbook, load_workbook

from app.db import tx
from app.excel_io import commit_import, export_workbook, plan_import, store_preview
from conftest import project_data
from test_purchase_orders import PO1, form_of, upload

SWB = "Stadtwerke Beispielstadt GmbH"  # the client in PO1, its number is SWB-2027-00418
CALL_OFF = {"po_number": "A-2", "po_date": "2027-05-03", "value": "12.000,00"}


def new_project(browser, **changes):
    return browser.post("/projects/new", **project_data(**changes)).headers["location"].split("/")[-1]


def rows(conn):
    return [tuple(r) for r in conn.execute("SELECT number, order_date, net_cents FROM purchase_orders ORDER BY id")]


def contract(conn):
    return conn.execute("SELECT contract_cents FROM projects ORDER BY id").fetchone()[0]


# --- orders entered by hand ---------------------------------------------------

def test_call_off_is_listed_and_can_raise_the_contract_value(site):
    ben = site("ben")
    no = new_project(ben, po_number="A-1", po_date="2027-01-14")
    assert "contract value is now" not in ben.get(f"/projects/{no}").text
    assert "which is now 48.500,00 €" in ben.get(f"/projects/{no}/orders/new").text
    reply = ben.post(f"/projects/{no}/orders/new", **CALL_OFF, add_value="1")
    assert reply.headers["location"] == f"/projects/{no}#orders"
    assert rows(site.conn) == [("A-1", "2027-01-14", 4850000), ("A-2", "2027-05-03", 1200000)]
    assert contract(site.conn) == 6050000
    page = ben.get(f"/projects/{no}").text
    assert "03.05.2027" in page and "12.000,00 €" in page and "The orders add up to" not in page
    log = site.conn.execute("SELECT old_value, new_value FROM audit_log WHERE field = 'Contract value (net)'").fetchone()
    assert tuple(log) == ("48.500,00 €", "60.500,00 €")


def test_notice_if_orders_and_contract_value_differ(site):
    ben = site("ben")
    no = new_project(ben)
    assert "No purchase orders." in ben.get(f"/projects/{no}").text
    ben.post(f"/projects/{no}/orders/new", **CALL_OFF)  # without the tick, the contract value stays
    assert contract(site.conn) == 4850000
    assert "The orders add up to 12.000,00 €, the contract value is 48.500,00 €." in ben.get(f"/projects/{no}").text


def test_open_project_form_cannot_undo_an_added_order_value(site):
    ben = site("ben")
    no = new_project(ben)
    ben.post(f"/projects/{no}/orders/new", **CALL_OFF, add_value="1")
    assert ben.post(f"/projects/{no}/edit", **project_data(), version="1").status_code == 409
    assert contract(site.conn) == 6050000


@pytest.mark.parametrize("change, message", [
    ({"po_number": " "}, "Enter the order number"), ({"po_number": "x" * 101}, "at most 100 characters"),
    ({"po_date": "2027-02-30"}, "not a valid date"), ({"po_date": "0027-02-03"}, "not a valid date"),
    ({"value": "viel"}, "not an amount"), ({"value": "-5"}, "not an amount")])
def test_wrong_input_is_refused_and_stays_in_the_form(site, change, message):
    ben = site("ben")
    reply = ben.post(f"/projects/{new_project(ben)}/orders/new", **CALL_OFF | change)
    assert reply.status_code == 422 and message in reply.text
    assert change.get("value", "12.000,00") in reply.text and rows(site.conn) == []


# --- the same order cannot be booked twice -------------------------------------

def test_order_entered_by_hand_is_found_when_its_pdf_arrives(site):
    ben = site("ben")
    no = new_project(ben, client=SWB)
    ben.post(f"/projects/{no}/orders/new", **CALL_OFF | {"po_number": "swb-2027-00418"})
    url = upload(ben, PO1)
    for target in ("", no):
        reply = ben.post(url + "/confirm", **form_of(site.conn, url), checked="1", target=target)
        assert reply.status_code == 422 and f"already in the register as {no}" in reply.text
    assert len(rows(site.conn)) == 1


def test_order_from_a_pdf_is_found_when_entered_by_hand(site):
    ben = site("ben")
    url = upload(ben, PO1)
    ben.post(url + "/confirm", **form_of(site.conn, url), checked="1")
    other = new_project(ben, client=SWB)
    reply = ben.post(f"/projects/{other}/orders/new", **CALL_OFF | {"po_number": "SWB-2027-00418"})
    assert reply.status_code == 422 and "already in the register as 27.03.001" in reply.text
    reply = ben.post("/projects/new", **project_data(client=SWB, po_number="SWB-2027-00418"))
    assert reply.status_code == 422 and "already in the register as 27.03.001" in reply.text
    # another client may use the same number
    assert ben.post(f"/projects/{new_project(ben)}/orders/new", **CALL_OFF | {"po_number": "SWB-2027-00418"}).status_code == 303


def test_order_of_another_client_keeps_its_client(site):
    """An order can be saved to a project of another client. It must still be found under its real client."""
    ben = site("ben")
    no = new_project(ben, client="Klinikum Musterstadt gGmbH")
    url = upload(ben, PO1)
    ben.post(url + "/confirm", **form_of(site.conn, url), checked="1", target=no, ack_target="1")
    assert f"SWB-2027-00418 from {SWB}" in ben.get(f"/projects/{no}").text
    assert ben.post("/projects/new", **project_data(client=SWB, po_number="SWB-2027-00418")).status_code == 422


def test_database_itself_refuses_a_second_row(conn, make):
    p = make(client=SWB)
    insert = "INSERT INTO purchase_orders (project_id, client_id, number, created_at) VALUES (?, ?, ?, 'x')"
    conn.execute(insert, (p["id"], p["client_id"], "A-1"))
    with pytest.raises(Exception, match="UNIQUE"):
        conn.execute(insert, (p["id"], p["client_id"], "a-1"))


def test_orders_follow_a_corrected_client_name(site):
    ben = site("ben")
    first, second = new_project(ben, client="SWB", po_number="A-1"), new_project(ben, client=SWB, po_number="A-1")
    version = {"version": "1"}
    reply = ben.post(f"/projects/{first}/edit", **project_data(client=SWB) | version)
    assert reply.status_code == 422 and f"A-1 of this client is already in project {second}" in reply.text
    assert ben.post(f"/projects/{first}/edit", **project_data(client="SWB Netz") | version).status_code == 303
    assert ben.post("/projects/new", **project_data(client="SWB Netz", po_number="A-1")).status_code == 422


# --- confirming a PDF -----------------------------------------------------------

def test_confirmed_pdf_without_add_value_only_adds_the_order(site):
    ben = site("ben")
    no = new_project(ben, client=SWB)
    url = upload(ben, PO1)
    assert ben.post(url + "/confirm", **form_of(site.conn, url), checked="1", target=no).status_code == 303
    assert rows(site.conn) == [("SWB-2027-00418", "2027-01-14", 8510000)] and contract(site.conn) == 4850000
    page = ben.get(f"/projects/{no}").text
    assert f'<a href="{url}">{PO1}</a>' in page and "The contract value may need to be raised." in page


def test_order_without_a_number_is_not_saved(site):
    ben = site("ben")
    url = upload(ben, PO1)
    reply = ben.post(url + "/confirm", **form_of(site.conn, url) | {"po_number": ""}, checked="1")
    assert reply.status_code == 422 and "Enter the order number" in reply.text


# --- removing -------------------------------------------------------------------

def test_order_entered_by_hand_can_be_removed_and_is_logged(site):
    ben = site("ben")
    no = new_project(ben, po_number="A-1")
    assert ben.post("/orders/1/delete").headers["location"] == f"/projects/{no}#orders"
    assert rows(site.conn) == [] and contract(site.conn) == 4850000
    log = site.conn.execute("SELECT username, entity_ref, old_value FROM audit_log WHERE action = 'removed'").fetchone()
    assert tuple(log) == ("ben", "A-1", "48.500,00 €")
    assert ben.post("/orders/1/delete").status_code == 404


def test_order_from_a_pdf_can_only_be_removed_by_an_admin(site):
    ben, admin = site("ben"), site("admin")
    url = upload(ben, PO1)
    ben.post(url + "/confirm", **form_of(site.conn, url), checked="1")
    assert "/orders/1/delete" not in ben.get("/projects/27.03.001").text
    ben.post("/orders/1/delete")
    assert "Only an admin can remove it" in ben.get("/projects/27.03.001").text and len(rows(site.conn)) == 1
    admin.post("/orders/1/delete")
    assert rows(site.conn) == []
    again, no = upload(ben, PO1), new_project(ben, client=SWB)  # it was on the wrong project, so it may be booked again
    assert ben.post(again + "/confirm", **form_of(site.conn, again), checked="1", target=no).status_code == 303


def test_orders_of_other_project_managers_are_closed(site):
    ben, clara = site("ben"), site("clara")
    no = new_project(ben, po_number="GEHEIM-1")
    assert clara.get(f"/projects/{no}/orders/new").status_code == 403
    assert clara.post(f"/projects/{no}/orders/new", **CALL_OFF).status_code == 403
    assert clara.post("/orders/1/delete").status_code == 403
    assert no in ben.get("/projects?q=geheim").text and no not in clara.get("/projects?q=geheim").text
    assert load_workbook(BytesIO(clara.get("/export.xlsx").content))["Orders"].max_row == 4


# --- search, import, export -----------------------------------------------------

def test_search_finds_a_project_by_each_of_its_orders(site):
    ben = site("ben")
    no, other = new_project(ben, po_number="A-1"), new_project(ben, title="Anderes")
    ben.post(f"/projects/{no}/orders/new", **CALL_OFF)
    for term in ("a-1", "A-2"):
        page = ben.get(f"/projects?q={term}").text
        assert no in page and other not in page


def sheet(*orders_of_rows):
    book = Workbook()
    book.active.append(["Projekt-Nr.", "Projektname", "Kunde", "Bereich", "Projektleiter", "Status", "Beginn", "Ende",
                        "Auftragswert", "Bestell-Nr."])
    for n, order in enumerate(orders_of_rows, 1):
        book.active.append([f"P-{n}", f"Projekt {n}", SWB, "02", "Ben Muster", "laufend", "01.02.2026", "31.12.2026", 1000, order])
    out = BytesIO()
    book.save(out)
    return out.getvalue()


def test_import_creates_orders_and_export_shows_them(conn, users):
    plan = plan_import(conn, users["admin"], sheet(4500123, "A-1, A-2", "a-1", None))
    assert [r["state"] for r in plan["rows"]] == ["ok", "ok", "warning", "ok"]
    assert "a-1 already belongs to another project" in plan["rows"][2]["messages"][0]
    with tx(conn):
        commit_import(conn, users["admin"], store_preview(conn, users["admin"], "list", plan))
    assert rows(conn) == [("4500123", None, 100000), ("A-1", None, None), ("A-2", None, None)]
    assert conn.execute("SELECT notes FROM projects WHERE legacy_ref = 'P-3'").fetchone()[0] == \
        "Order number in the old list: a-1"
    book = load_workbook(BytesIO(export_workbook(conn, users["admin"])))
    column = [c.value for c in book["Projects"][4]].index("PO number")
    assert [r[column].value for r in book["Projects"].iter_rows(min_row=5, max_row=8)] == ["4500123", "A-1, A-2", None, None]
    assert [c.value for c in book["Orders"][5]][:2] == ["26.02.001", "4500123"] and book["Orders"]["F5"].value == 1000
    assert book["Orders"]["F8"].value == "=SUBTOTAL(109,F5:F7)"


def test_several_numbers_without_values_are_explained(site):
    ben = site("ben")
    page = ben.get(f"/projects/{new_project(ben, po_number='A-1, A-2')}").text
    assert "The value of A-1, A-2 is not known" in page and "The orders add up to" not in page
