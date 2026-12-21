"""Project numbers, budgets, payments, change log."""
import sqlite3
import threading

import pytest

from app import register as reg
from app.db import connect, tx
from app.formats import fmt_eur, parse_date, parse_money


@pytest.mark.parametrize("raw, cents", [
    ("48.500,00 €", 4850000), ("EUR 48,500.00", 4850000), ("48'500.00", 4850000), ("48 500,00", 4850000),
    ("12.500", 1250000), ("12,5", 1250), ("1.234.567,89", 123456789), ("500,-", 50000), (99.9, 9990), (0, 0),
    ("", None), ("-5", None), ("abc", None), ("1.23.456", None), ("12,3456", None), (float("nan"), None),
    ("1,234.567,00", 123456700)])
def test_money_is_read_in_german_and_english_notation(raw, cents):
    assert parse_money(raw) == cents


@pytest.mark.parametrize("raw, iso", [
    ("01.03.2027", "2027-03-01"), ("1. März 2027", "2027-03-01"), ("March 1, 2027", "2027-03-01"),
    ("1 March 2027", "2027-03-01"), ("22/04/2027", "2027-04-22"), ("2027-02-18", "2027-02-18"),
    ("31.02.2027", None), ("soon", None), (None, None)])
def test_dates_are_read_and_impossible_dates_refused(raw, iso):
    assert parse_date(raw) == iso


def test_project_number_is_year_area_running_number(make):
    assert make(start_date="2027-03-01", area_code="02")["project_no"] == "27.02.001"
    assert make(start_date="2027-11-01", area_code="02")["project_no"] == "27.02.002"
    assert make(start_date="2027-03-01", area_code="03")["project_no"] == "27.03.001"
    assert make(start_date="2026-12-31", area_code="02")["project_no"] == "26.02.001"


def test_failed_save_uses_no_number(conn, users, make):
    with pytest.raises(ZeroDivisionError), tx(conn):
        reg.next_project_no(conn, 2027, "02")
        1 / 0
    assert make()["project_no"] == "27.02.001"


def test_numbers_stay_unique_when_many_people_save_at_once(conn, users, tmp_path):
    numbers, problems = [], []

    def work():
        c = connect(tmp_path / "register.db")
        try:
            for _ in range(5):
                with tx(c):
                    data = reg.clean_project(c, users["ben"], {
                        "title": "x", "client": "y", "area_code": "02", "contract": "1", "start_date": "2027-01-01",
                        "end_date": "2027-01-02"})
                    numbers.append(reg.create_project(c, users["ben"], data)["project_no"])
        except Exception as exc:
            problems.append(exc)
        finally:
            c.close()

    threads = [threading.Thread(target=work) for _ in range(8)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert not problems
    assert sorted(numbers) == [f"27.02.{n:03d}" for n in range(1, 41)]


def test_number_999_is_the_last_one(conn):
    with tx(conn):
        reg.reserve_project_no(conn, "27.02.999")
    with pytest.raises(reg.RuleError, match="999"), tx(conn):
        reg.next_project_no(conn, 2027, "02")


def test_number_stays_when_the_start_year_changes(conn, users, make):
    p = make()
    with tx(conn):
        after = reg.update_project(conn, users["ben"], p["project_no"], dict(p) | {
            "contract": "1", "start_date": "2026-01-01", "area_code": "05"})
    assert (after["project_no"], after["area_code"], after["start_date"]) == ("27.02.001", "02", "2026-01-01")


def test_budget_is_split_by_months_without_losing_a_cent():
    assert reg.split_by_months(10_000_00, "2027-11-15", "2029-01-31") == {2027: 133333, 2028: 800000, 2029: 66667}
    assert reg.split_by_months(100, "2027-01-01", "2027-12-31") == {2027: 100}


def test_budget_years_must_be_unique(conn, users, make):
    p = make()
    with pytest.raises(reg.RuleError, match="only once"), tx(conn):
        reg.save_budgets(conn, users["ben"], p, [(2027, 1, 0), (2027, 2, 0)])


def payment(**changes):
    return reg.clean_payment({"description": "Rate 1", "amount": "1.000,00", "planned_date": "2027-03-31"} | changes, 30)


@pytest.mark.parametrize("changes, today, state", [
    ({}, "2027-03-30", "planned"),
    ({}, "2027-03-31", "to_invoice"),
    ({"invoice_no": "R1", "invoice_date": "2027-04-01"}, "2027-05-01", "open"),      # last day of the 30 days
    ({"invoice_no": "R1", "invoice_date": "2027-04-01"}, "2027-05-02", "overdue"),   # one day late
    ({"invoice_no": "R1", "invoice_date": "2027-04-01", "paid_date": "2027-06-01"}, "2027-07-01", "paid")])
def test_payment_status_follows_from_its_dates(changes, today, state, monkeypatch):
    monkeypatch.setattr(reg, "today", lambda: "2027-12-31")
    assert reg.payment_status(payment(**changes), today) == state


def test_payment_cannot_be_paid_without_invoice():
    with pytest.raises(reg.RuleError) as exc:
        payment(paid_date="2027-04-01")
    assert "paid_date" in exc.value.errors


def test_overdue_alert_counts_days_and_ignores_unsent_invoices_of_cancelled_projects(conn, users, make):
    p = make()
    with tx(conn):
        reg.save_payment(conn, users["ben"], p, payment(invoice_no="R1", invoice_date="2027-04-01"))
        reg.save_payment(conn, users["ben"], p, payment(description="Rate 2"))
        conn.execute("UPDATE projects SET status = 'cancelled'")
    rows = reg.list_payments(conn, users["ben"], on="2027-05-11")
    assert [(r["state"], r["days_overdue"]) for r in rows] == [("overdue", 10)]


def test_change_log_has_old_and_new_value_per_field(conn, users, make):
    p = make()
    with tx(conn):
        reg.update_project(conn, users["ben"], p["project_no"], dict(p) | {"contract": "50.000,00", "title": "Neu"})
    rows = conn.execute("SELECT field, old_value, new_value, username FROM audit_log WHERE action = 'changed'")
    assert {tuple(r) for r in rows} == {("Title", "Testprojekt", "Neu", "ben"),
                                        ("Contract value (net)", "48.500,00 €", "50.000,00 €", "ben")}


@pytest.mark.parametrize("sql", ["DELETE FROM audit_log", "UPDATE audit_log SET username = 'x'"])
def test_change_log_cannot_be_changed(conn, make, sql):
    make()
    with pytest.raises(sqlite3.IntegrityError, match="change log cannot"):
        conn.execute(sql)


def test_stale_form_does_not_overwrite_newer_change(conn, users, make):
    p = make()
    form = dict(p) | {"contract": "1"}
    with tx(conn):
        reg.update_project(conn, users["ben"], p["project_no"], form)
    with pytest.raises(reg.Conflict), tx(conn):
        reg.update_project(conn, users["ben"], p["project_no"], form)


def test_euro_format():
    assert [fmt_eur(c) for c in (0, 5, 123456789, -100)] == ["0,00 €", "0,05 €", "1.234.567,89 €", "-1,00 €"]
