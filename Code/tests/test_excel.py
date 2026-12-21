"""Historical import and formatted export."""
from io import BytesIO

import pytest
from openpyxl import Workbook, load_workbook

from app import register as reg
from app.db import tx
from app.excel_io import commit_import, export_workbook, plan_import, store_preview
from conftest import SAMPLES

LEGACY = (SAMPLES / "legacy_projects.xlsx").read_bytes()


def run_import(conn, user, data=LEGACY):
    plan = plan_import(conn, user, data)
    with tx(conn):
        return plan, commit_import(conn, user, store_preview(conn, user, "old.xlsx", plan))


def sheet(*rows):
    book = Workbook()
    for row in rows:
        book.active.append(row)
    out = BytesIO()
    book.save(out)
    return out.getvalue()


def count(conn, table):
    return conn.execute(f"SELECT count(*) FROM {table}").fetchone()[0]


def test_preview_checks_every_row_and_saves_nothing(conn, users):
    plan = plan_import(conn, users["admin"], LEGACY)
    by_state = {}
    for row in plan["rows"]:
        by_state.setdefault(row["state"], []).append(" ".join(row["messages"]))
    assert {k: len(v) for k, v in by_state.items()} == {"ok": 35, "warning": 2, "error": 3}
    problems = " | ".join(by_state["error"])
    for part in ("Client is required", "End date is missing or not a valid date", "Same project number as row"):
        assert part in problems
    assert "Erika Ehemalig" in " ".join(by_state["warning"])
    assert count(conn, "projects") == 0


def test_import_saves_over_30_projects_with_numbers_budgets_and_payments(conn, users):
    plan, saved = run_import(conn, users["admin"])
    assert saved == count(conn, "projects") == 37
    assert count(conn, "payments") == sum(len(r["payments"]) for r in plan["rows"] if r["state"] != "error") > 50
    off = conn.execute("SELECT p.project_no FROM projects p JOIN budgets b ON b.project_id = p.id"
                       " GROUP BY p.id HAVING sum(b.planned_cents) <> p.contract_cents").fetchall()
    assert not off
    p = conn.execute("SELECT * FROM projects WHERE legacy_ref = 'P-2022-004'").fetchone()  # typed as text in the file
    assert p["project_no"].startswith("22.") and p["start_date"] == "2022-07-25" and p["contract_cents"] > 0
    assert conn.execute("SELECT count(*) FROM audit_log WHERE source = 'import'").fetchone()[0] > 100


def test_second_import_of_the_same_file_changes_nothing(conn, users):
    run_import(conn, users["admin"])
    plan, saved = run_import(conn, users["admin"])
    assert saved == 0 and count(conn, "projects") == 37
    assert sum(r["state"] == "skip" for r in plan["rows"]) == 37


def test_second_list_with_english_headings(conn, users):
    plan, saved = run_import(conn, users["admin"], (SAMPLES / "branch_office_projects.xlsx").read_bytes())
    assert [r["state"] for r in plan["rows"]] == ["ok", "ok", "ok", "warning", "error"] and saved == 4
    assert {r[0] for r in conn.execute("SELECT project_no FROM projects")} == {
        "26.04.001", "26.03.001", "27.05.010", "26.04.002"}


def test_number_in_new_format_is_kept_and_the_counter_moves_on(conn, users, make):
    data = sheet(["Project no.", "Title", "Client", "Area", "Start", "End", "Contract value"],
                 ["27.02.007", "Alt", "Beispiel GmbH", "", "2027-01-01", "2027-06-30", 1000],
                 ["", "Neu", "Beispiel GmbH", "IT & Digitalisation", "2027-01-01", "2027-06-30", "2.000,50 €"])
    run_import(conn, users["admin"], data)
    assert {r[0] for r in conn.execute("SELECT project_no FROM projects")} == {"27.02.007", "27.02.008"}
    assert make()["project_no"] == "27.02.009"


def test_failed_import_leaves_nothing_behind(conn, users, monkeypatch):
    plan = plan_import(conn, users["admin"], LEGACY)
    real, calls = reg.save_payment, []

    def fails_late(*args, **kw):
        calls.append(1)
        if len(calls) > 20:
            raise RuntimeError
        return real(*args, **kw)
    monkeypatch.setattr(reg, "save_payment", fails_late)
    with pytest.raises(RuntimeError), tx(conn):
        commit_import(conn, users["admin"], store_preview(conn, users["admin"], "old.xlsx", plan))
    assert count(conn, "projects") == count(conn, "payments") == count(conn, "id_counters") == 0


@pytest.mark.parametrize("data", [b"not excel", sheet(["a", "b"], [1, 2])])
def test_unsuitable_files_are_refused(conn, users, data):
    with pytest.raises(reg.RuleError):
        plan_import(conn, users["admin"], data)


def test_import_through_the_web_pages(site):
    admin = site("admin")
    reply = admin.post("/import", files={"file": ("old.xlsx", LEGACY)})
    page = admin.get(reply.headers["location"])
    assert "Import 37 projects" in page.text
    assert admin.post(reply.headers["location"] + "/commit").status_code == 303
    admin.post(reply.headers["location"] + "/commit")
    assert count(site.conn, "projects") == 37 and "already imported" in admin.get("/import").text


def test_export_is_formatted_and_has_real_numbers_and_dates(conn, users):
    run_import(conn, users["admin"])
    book = load_workbook(BytesIO(export_workbook(conn, users["admin"])))
    assert book.sheetnames == ["Projects", "Budget by year", "Payments", "Orders"]
    ws = book["Projects"]
    assert ws.max_row == 4 + 37 + 1
    assert ws.freeze_panes == "C5" and ws.auto_filter.ref and ws["A4"].font.bold
    assert isinstance(ws["I5"].value, (int, float)) and "€" in ws["I5"].number_format
    assert ws["G5"].is_date and ws["G5"].number_format == "dd.mm.yyyy"
    assert ws.cell(42, 9).value == "=SUBTOTAL(109,I5:I41)"


def test_export_contains_only_own_projects_for_a_project_manager(conn, users):
    run_import(conn, users["admin"])
    own = conn.execute("SELECT count(*) FROM projects WHERE pm_id = ?", (users["ben"]["id"],)).fetchone()[0]
    book = load_workbook(BytesIO(export_workbook(conn, users["ben"])))
    managers = {r[4].value for r in book["Projects"].iter_rows(min_row=5, max_row=4 + own)}
    assert managers == {"Ben Muster"} and book["Projects"].max_row == 4 + own + 1


def test_export_does_not_run_text_as_a_formula(conn, users, make):
    make(title='=HYPERLINK("http://example.org")')
    cell = load_workbook(BytesIO(export_workbook(conn, users["ben"])))["Projects"]["B5"]
    assert cell.data_type == "s" and cell.value.startswith("=HYPERLINK")


def test_totals_are_stored_for_previews(conn, users):
    """Finder, mail programs and the protected view of Excel show stored results, not formulas."""
    run_import(conn, users["admin"])
    data = export_workbook(conn, users["admin"])
    shown, formulas = load_workbook(BytesIO(data), data_only=True), load_workbook(BytesIO(data))
    for sheet, column, sql in (("Projects", 9, "SELECT sum(contract_cents) FROM projects"),
                               ("Payments", 4, "SELECT sum(amount_cents) FROM payments")):
        row = formulas[sheet].max_row
        assert formulas[sheet].cell(row, column).value.startswith("=SUBTOTAL")
        assert shown[sheet].cell(row, column).value == conn.execute(sql).fetchone()[0] / 100
