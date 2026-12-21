"""Undoing an import, differences on a second import, and the export of a filtered list."""
import re
from io import BytesIO

import pytest
from openpyxl import load_workbook

from app import register as reg
from app.db import tx
from app.excel_io import commit_import, export_workbook, plan_import, store_preview, undo_import
from conftest import SAMPLES
from test_excel import LEGACY, count
from test_protection import HEAD, PAY, PO1, book, form_of, row, upload

BRANCH = (SAMPLES / "branch_office_projects.xlsx").read_bytes()
LIST = book(P=[HEAD, row("A"), row("27.02.007", Beginn="01.01.2027", Ende="31.12.2027"), row("B", Kunde="Andere AG")],
            Z=[PAY, ["A", "Rate 1", 500, "01.02.2026"], ["A", "Rate 2", 500, "01.06.2026"]])


def load(conn, user, data=LIST):
    """Import a list. Returns the id of the import."""
    plan = plan_import(conn, user, data)
    with tx(conn):
        import_id = store_preview(conn, user, "list.xlsx", plan)
        commit_import(conn, user, import_id)
    return import_id


def undo(conn, user, import_id):
    with tx(conn):
        return undo_import(conn, user, import_id)


def admin_of(site):
    return site.conn.execute("SELECT * FROM users WHERE username = 'admin'").fetchone()


def numbers(conn):
    return [r[0] for r in conn.execute("SELECT project_no FROM projects ORDER BY 1")]


# --- undo ---------------------------------------------------------------------

def test_undo_removes_the_projects_and_keeps_the_log(conn, users, make):
    own = make()
    import_id = load(conn, users["admin"], LEGACY)
    entries = count(conn, "audit_log")
    assert undo(conn, users["admin"], import_id) == 37
    assert numbers(conn) == [own["project_no"]] and count(conn, "payments") == count(conn, "budgets") == 0
    assert [r[0] for r in conn.execute("SELECT name FROM clients")] == ["Beispiel GmbH"]
    assert count(conn, "audit_log") == entries + 37 + 1
    with pytest.raises(reg.RuleError, match="cannot be undone"):
        undo(conn, users["admin"], import_id)


def test_the_same_file_can_be_imported_again_and_gets_new_numbers(conn, users):
    undo(conn, users["admin"], load(conn, users["admin"], BRANCH))
    load(conn, users["admin"], BRANCH)
    # 27.05.010 stands in the list and comes back. The other numbers were given out by the register.
    assert numbers(conn) == ["26.03.002", "26.04.003", "26.04.004", "27.05.010"]


def change_project(conn, user, p):
    reg.update_project(conn, user, p["project_no"], dict(p) | {"contract": "1", "title": "Neu"})


def change_budget(conn, user, p):
    reg.save_budgets(conn, user, p, [(2026, 100, 0)])


def first_payment(conn, p):
    return conn.execute("SELECT * FROM payments WHERE project_id = ? ORDER BY id", (p["id"],)).fetchone()


def change_payment(conn, user, p):
    y = first_payment(conn, p)
    reg.save_payment(conn, user, p, dict(y) | {"description": "Neu"}, y["id"], version=y["version"])


def add_payment(conn, user, p):
    reg.save_payment(conn, user, p, reg.clean_payment({"description": "x", "amount": "5", "planned_date": "2026-01-01"}, 30))


def remove_payment(conn, user, p):
    reg.delete_payment(conn, user, p, first_payment(conn, p)["id"])


@pytest.mark.parametrize("change", [change_project, change_budget, change_payment, add_payment, remove_payment])
def test_undo_is_refused_after_any_change(conn, users, change):
    import_id = load(conn, users["admin"])
    with tx(conn):
        change(conn, users["ben"], reg.get_project(conn, "26.02.001"))
    with pytest.raises(reg.RuleError, match=r"changed since: 26\.02\.001\. Nothing was removed"):
        undo(conn, users["admin"], import_id)
    assert len(numbers(conn)) == 3


def test_undo_is_refused_after_a_purchase_order_was_saved_to_a_project(site):
    admin = site("admin")
    load(site.conn, admin_of(site))
    url = upload(admin, PO1)
    assert admin.post(url + "/confirm", **form_of(site.conn, url), checked="1", target="26.02.001", ack_target="1",
                      pm_id="2").status_code == 303
    admin.post("/import/1/undo")
    assert "changed since: 26.02.001." in admin.get("/import").text and len(numbers(site.conn)) == 3


def test_saving_a_form_without_a_change_does_not_prevent_undo(conn, users):
    import_id = load(conn, users["admin"])
    p = reg.get_project(conn, "26.02.001")
    with tx(conn):
        reg.update_project(conn, users["ben"], p["project_no"], dict(p) | {"contract": reg.fmt_eur(p["contract_cents"])})
    assert undo(conn, users["admin"], import_id) == 3


def test_a_number_coming_back_with_another_title_is_pointed_out(conn, users):
    undo(conn, users["admin"], load(conn, users["admin"]))
    again, other = (plan_import(conn, users["admin"], book(P=[HEAD, row(
        "27.02.007", Projektname=title, Beginn="01.01.2027", Ende="31.12.2027")]))["rows"][0]
        for title in ("TITEL 27.02.007", "Etwas anderes"))
    assert (again["state"], other["state"]) == ("ok", "error") and "belonged to “Titel 27.02.007”" in other["messages"][0]


def test_log_of_a_removed_project_is_not_shown_on_a_new_one(conn, users, make):
    undo(conn, users["admin"], load(conn, users["admin"]))
    entries = conn.execute("SELECT action FROM audit_log WHERE project_id = ?", (make()["id"],)).fetchall()
    assert [e[0] for e in entries] == ["created"]


def test_undo_through_the_web_pages(site):
    admin, ben = site("admin"), site("ben")
    assert "Last imports" not in admin.get("/import").text
    page = admin.post("/import", files={"file": ("liste.xlsx", LIST)}).headers["location"]
    assert "Last imports" not in admin.get("/import").text  # only checked so far
    admin.post(page + "/commit")
    html = admin.get("/import").text
    assert "liste.xlsx" in html and "Anna Beispiel" in html and html.count("Undo import</button>") == 1
    assert ben.post(page + "/undo").status_code == 403 and len(numbers(site.conn)) == 3
    assert admin.post(page + "/undo").headers["location"] == "/import"
    html = admin.get("/import").text
    assert "3 projects were removed" in html and "Undone on" in html and "Undo import</button>" not in html
    assert "Undone import" in admin.get(page).text


def test_removing_old_import_records_keeps_the_projects(conn, users):
    load(conn, users["admin"])
    conn.execute("DELETE FROM imports")  # what manage.py cleanup does after 90 days
    assert len(numbers(conn)) == 3 and not conn.execute("SELECT 1 FROM projects WHERE import_id IS NOT NULL").fetchone()


# --- second import ------------------------------------------------------------

def test_second_import_shows_old_and_new_value(conn, users):
    load(conn, users["admin"], book(P=[HEAD, row("A")]))
    plan = plan_import(conn, users["admin"], book(P=[HEAD, row("A", Auftragswert=2000, Ende="31.01.2027")]))
    assert plan["rows"][0]["messages"][1] == (
        "This list has another end (31.01.2027 instead of 31.12.2026), contract value (2.000,00 € instead of"
        " 1.000,00 €). Please change it in the register by hand.")


# --- filtered export ----------------------------------------------------------

def sheets(reply):
    """Project numbers on each sheet, and the line that says what was exported."""
    wb = load_workbook(BytesIO(reply.content))
    found = {ws.title: {c.value for c in ws["A"][4:] if re.fullmatch(r"\d\d\.\d\d\.\d{3}", str(c.value))} for ws in wb}
    return found, wb["Projects"]["A2"].value


def test_export_contains_what_the_list_shows(site):
    admin = site("admin")
    load(site.conn, admin_of(site), LEGACY)
    for query in ("status=active", "area=02&year=2025", "pm=2&q=auswahl", "status=active&area=03&pm=3", "q=%01"):
        html = admin.get("/projects?" + query).text
        listed = set(re.findall(r'href="/projects/(\d\d\.\d\d\.\d{3})"', html))
        link = re.search(r'href="(/export\.xlsx\?[^"]+)"', html)[1].replace("&amp;", "&")
        found, line = sheets(admin.get(link))
        assert found["Projects"] == listed and found["Payments"] <= listed and found["Budget by year"] <= listed, query
        assert "Only projects with" in line or query == "q=%01"
    found, line = sheets(admin.get("/export.xlsx?area=02&pm=2"))
    assert "practice area “02 IT & Digitalisation”, project manager “Ben Muster”" in line and found["Payments"]
    assert site.conn.execute("SELECT new_value FROM audit_log ORDER BY id DESC").fetchone()[0] in line
    assert 'href="/export.xlsx"' in admin.get("/").text
    found, line = sheets(admin.get("/export.xlsx"))
    assert len(found["Projects"]) == 37 and "Only projects" not in line


def test_no_filter_shows_a_project_manager_other_projects(site):
    load(site.conn, admin_of(site), LEGACY)
    own = {r[0] for r in site.conn.execute("SELECT project_no FROM projects WHERE pm_id = 2")}
    for query in ("", "?pm=3", "?q=%25", "?q=') OR 1=1 --", "?status=active' OR '1'='1"):
        found, line = sheets(site("ben").get("/export.xlsx" + query))
        assert found["Projects"] | found["Payments"] | found["Budget by year"] <= own and "Clara" not in line
    assert sheets(site("ben").get("/export.xlsx?pm=3"))[0]["Projects"] == own


def test_export_adds_up_and_can_be_printed(conn, users):
    load(conn, users["admin"], LEGACY)
    wb = load_workbook(BytesIO(export_workbook(conn, users["admin"])))

    def total(sheet, heading):
        """Add up the cells that the total row of the sheet covers."""
        ws = wb[sheet]
        c = next(c for c in ws[4] if c.value == heading)
        letter, formula = c.column_letter, ws.cell(ws.max_row, c.column).value
        assert formula == f"=SUBTOTAL(109,{letter}5:{letter}{ws.max_row - 1})"
        return round(sum(x.value or 0 for x in ws[letter][4:-1]) * 100)

    def cents(sql):
        return conn.execute(f"SELECT sum({sql}").fetchone()[0]
    assert total("Projects", "Contract value") == cents("contract_cents) FROM projects")
    assert total("Projects", "Invoiced") == cents("amount_cents) FROM payments WHERE invoice_no IS NOT NULL")
    assert total("Projects", "Paid") == cents("amount_cents) FROM payments WHERE paid_date IS NOT NULL")
    assert total("Budget by year", "Planned total") == cents("planned_cents) FROM budgets")
    assert total("Budget by year", "Planned 2025") == cents("planned_cents) FROM budgets WHERE year = 2025")
    assert re.match(r"Exported \d\d\.\d\d\.\d{4} \d\d:\d\d by Anna Beispiel\.", wb["Projects"]["A2"].value)
    for ws in wb:
        assert ws.print_title_rows == "$4:$4" and ws.print_title_cols == "$A:$B" and ws.page_setup.fitToHeight == 0
        assert all(ws.column_dimensions[c.column_letter].width >= len(c.value) + 4 for c in ws[4])
