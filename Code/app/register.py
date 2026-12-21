"""Business rules of the register: IDs, projects, budgets, payments, change log, rights.

Every function that writes expects to be called inside db.tx(), so a change and its
log entry are saved together or not at all.
"""
import re
from datetime import date, timedelta

from .db import fold, now
from .formats import clean_text, fmt_date, fmt_eur, parse_date, parse_money

STATUSES = {"planned": "Planned", "active": "Active", "on_hold": "On hold",
            "completed": "Completed", "cancelled": "Cancelled"}
PAYMENT_STATUSES = {"overdue": "Overdue", "to_invoice": "Invoice to send", "open": "Open",
                    "planned": "Planned", "paid": "Paid"}
PROJECT_NO = re.compile(r"(\d{2})\.(\d{2})\.(\d{3})")
SYSTEM_USER = {"id": None, "username": "system", "role": "admin"}


class RuleError(Exception):
    """A rule was broken. Carries one message per field, written for the user."""

    def __init__(self, errors):
        self.errors = errors if isinstance(errors, dict) else {"form": errors}
        super().__init__("; ".join(self.errors.values()))


class Forbidden(Exception):
    pass


class Conflict(Exception):
    pass


def today() -> str:
    return date.today().isoformat()


# --- change log ---------------------------------------------------------------

def log(conn, user, entity, ref, action, *, field="", old="", new="", project_id=None, source="web"):
    conn.execute(
        "INSERT INTO audit_log (ts, user_id, username, source, project_id, entity, entity_ref,"
        " action, field, old_value, new_value) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
        (now(), user["id"], user["username"], source, project_id, entity, str(ref), action, field,
         "" if old is None else str(old), "" if new is None else str(new)),
    )


def log_changes(conn, user, entity, ref, before, after, fields, **kw):
    """One entry per field that really changed. Returns how many there were."""
    changed = 0
    for key, (label, show) in fields.items():
        if before[key] != after[key]:
            log(conn, user, entity, ref, "changed", field=label, old=show(before[key]), new=show(after[key]), **kw)
            changed += 1
    return changed


def text(value):
    return "" if value is None else str(value)


# --- rights -------------------------------------------------------------------

def can_access(user, project) -> bool:
    return user["role"] == "admin" or project["pm_id"] == user["id"]


def scope(user, alias="p"):
    """SQL condition limiting any list to the projects this user may see."""
    return ("1=1", []) if user["role"] == "admin" else (f"{alias}.pm_id = ?", [user["id"]])


# --- project numbers ----------------------------------------------------------

def next_project_no(conn, year: int, area: str) -> str:
    """Take the next free number for a year and practice area: YY.PP.NNN."""
    seq = conn.execute(
        "INSERT INTO id_counters VALUES (?, ?, 1)"
        " ON CONFLICT (year, area_code) DO UPDATE SET last_seq = last_seq + 1 RETURNING last_seq",
        (year, area),
    ).fetchone()[0]
    if seq > 999:
        raise RuleError({"area_code": f"All 999 numbers for {year % 100:02d}.{area} are used."})
    return f"{year % 100:02d}.{area}.{seq:03d}"


def reserve_project_no(conn, project_no: str) -> None:
    """Keep a number that came from the old system, and move the counter past it."""
    yy, area, seq = PROJECT_NO.fullmatch(project_no).groups()
    conn.execute(
        "INSERT INTO id_counters VALUES (?, ?, ?)"
        " ON CONFLICT (year, area_code) DO UPDATE SET last_seq = max(last_seq, excluded.last_seq)",
        (2000 + int(yy), area, int(seq)),
    )


# --- projects -----------------------------------------------------------------

PROJECT_SQL = """
SELECT p.*, c.name AS client, u.full_name AS pm_name, a.name AS area_name
FROM projects p JOIN clients c ON c.id = p.client_id JOIN users u ON u.id = p.pm_id
JOIN practice_areas a ON a.code = p.area_code
"""
PROJECT_FIELDS = {
    "title": ("Title", text), "client": ("Client", text), "pm_name": ("Project manager", text),
    "status": ("Status", lambda v: STATUSES.get(v, v)), "start_date": ("Start", fmt_date),
    "end_date": ("End", fmt_date), "contract_cents": ("Contract value (net)", fmt_eur),
    "payment_days": ("Payment terms (days)", text), "notes": ("Notes", text),
}


def get_project(conn, project_no):
    return conn.execute(PROJECT_SQL + " WHERE p.project_no = ?", (project_no,)).fetchone()


def _project_by_id(conn, project_id):
    return conn.execute(PROJECT_SQL + " WHERE p.id = ?", (project_id,)).fetchone()


def clean_project(conn, user, form, existing=None) -> dict:
    """Check all fields of a project form and return clean values, or raise RuleError."""
    errors, data = {}, {}
    for key, label, limit in (("title", "Title", 200), ("client", "Client", 200)):
        data[key] = " ".join(clean_text(form.get(key)).split())
        if not data[key]:
            errors[key] = f"{label} is required."
        elif len(data[key]) > limit:
            errors[key] = f"{label} may have at most {limit} characters."
    for key, label in (("start_date", "Start date"), ("end_date", "End date")):
        data[key] = parse_date(form.get(key))
        if not data[key]:
            errors[key] = f"{label} is missing or not a valid date."
        elif not "2000" <= data[key][:4] <= "2099":
            errors[key] = f"{label} must be between 2000 and 2099."
    if data["start_date"] and data["end_date"] and data["end_date"] < data["start_date"]:
        errors["end_date"] = "End date is before the start date."
    data["contract_cents"] = parse_money(form.get("contract"))
    if data["contract_cents"] is None:
        errors["contract"] = "Contract value is missing or not an amount, for example 48.500,00."
    data["status"] = form.get("status") or "planned"
    if data["status"] not in STATUSES:
        errors["status"] = "Unknown status."
    days = str(form.get("payment_days") or "30").strip()
    data["payment_days"] = int(days) if re.fullmatch(r"\d{1,3}", days) else -1
    if not 0 <= data["payment_days"] <= 365:
        errors["payment_days"] = "Payment terms must be 0 to 365 days."
    data["po_number"] = " ".join(clean_text(form.get("po_number")).split())[:100]
    data["po_date"] = parse_date(form.get("po_date"))
    if form.get("po_date") and not (data["po_date"] and "2000" <= data["po_date"][:4] <= "2099"):
        errors["po_date"] = "PO date is not a valid date."
    data["notes"] = clean_text(form.get("notes")).strip()[:5000]

    # A PM always works on their own projects. Only an admin can hand one over.
    if user["role"] == "admin":
        pm_id = str(form.get("pm_id") or "")
        pm = conn.execute("SELECT id, active FROM users WHERE id = ?", (pm_id,)).fetchone()
        keeps_pm = pm and existing and pm["id"] == existing["pm_id"]
        if not pm or not (pm["active"] or keeps_pm):
            errors["pm_id"] = "Choose a project manager."
        else:
            data["pm_id"] = pm["id"]
    else:
        data["pm_id"] = existing["pm_id"] if existing else user["id"]

    if existing:  # part of the project number, so it stays as it is
        data["area_code"] = existing["area_code"]
    else:
        data["area_code"] = str(form.get("area_code") or "")
        if not conn.execute("SELECT 1 FROM practice_areas WHERE code = ? AND active = 1",
                            (data["area_code"],)).fetchone():
            errors["area_code"] = "Choose a practice area."
    if errors:
        raise RuleError(errors)
    return data


def client_id(conn, name) -> int:
    """Find a client regardless of capitals, or add a new one."""
    found = conn.execute("SELECT id FROM clients WHERE fold(name) = ?", (fold(name),)).fetchone()
    return found[0] if found else conn.execute("INSERT INTO clients (name) VALUES (?)", (name,)).lastrowid


def create_project(conn, user, data, *, source="web", project_no=None, legacy_ref=None):
    """Insert a project. The number is YY of the start year, practice area, running number."""
    if project_no:
        reserve_project_no(conn, project_no)
    else:
        project_no = next_project_no(conn, int(data["start_date"][:4]), data["area_code"])
    cur = conn.execute(
        "INSERT INTO projects (project_no, title, client_id, area_code, pm_id, status, start_date, end_date,"
        " contract_cents, payment_days, legacy_ref, notes, created_at)"
        " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (project_no, data["title"], client_id(conn, data["client"]), data["area_code"], data["pm_id"],
         data["status"], data["start_date"], data["end_date"], data["contract_cents"], data["payment_days"],
         legacy_ref, data["notes"], now()),
    )
    log(conn, user, "project", project_no, "created", new=data["title"], project_id=cur.lastrowid, source=source)
    return _project_by_id(conn, cur.lastrowid)


def move_orders(conn, project, new_client):
    """The orders of a project follow it to another client, unless they came from somebody else."""
    twice = conn.execute(
        "SELECT mine.number, p.project_no FROM purchase_orders mine"
        " JOIN purchase_orders theirs ON theirs.client_id = ? AND fold(theirs.number) = fold(mine.number)"
        " JOIN projects p ON p.id = theirs.project_id WHERE mine.project_id = ? AND mine.client_id = ?",
        (new_client, project["id"], project["client_id"])).fetchone()
    if twice:
        raise RuleError({"client": f"Order {twice['number']} of this client is already in project {twice['project_no']}. "
                                   "Please check whether both projects have the same order."})
    conn.execute("UPDATE purchase_orders SET client_id = ? WHERE project_id = ? AND client_id = ?",
                 (new_client, project["id"], project["client_id"]))


def update_project(conn, user, project_no, form, *, source="web"):
    before = get_project(conn, project_no)
    if not can_access(user, before):
        raise Forbidden
    if str(form.get("version")) != str(before["version"]):
        raise Conflict
    data = clean_project(conn, user, form, existing=before)
    new_client = client_id(conn, data["client"])
    if new_client != before["client_id"]:
        move_orders(conn, before, new_client)
    conn.execute(
        "UPDATE projects SET title=?, client_id=?, pm_id=?, status=?, start_date=?, end_date=?, contract_cents=?,"
        " payment_days=?, notes=?, version=version+1 WHERE id=?",
        (data["title"], new_client, data["pm_id"], data["status"], data["start_date"],
         data["end_date"], data["contract_cents"], data["payment_days"], data["notes"], before["id"]),
    )
    after = _project_by_id(conn, before["id"])
    log_changes(conn, user, "project", project_no, before, after, PROJECT_FIELDS,
                project_id=before["id"], source=source)
    return after


# --- budgets ------------------------------------------------------------------

def split_by_months(total_cents, start, end) -> dict[int, int]:
    """Spread an amount over calendar years in proportion to the months in each year."""
    y0, m0, y1, m1 = int(start[:4]), int(start[5:7]), int(end[:4]), int(end[5:7])
    months = {y: (m1 if y == y1 else 12) - (m0 if y == y0 else 1) + 1 for y in range(y0, y1 + 1)}
    all_months = sum(months.values())
    result = {y: total_cents * n // all_months for y, n in months.items()}
    result[y1] += total_cents - sum(result.values())  # rounding cents go to the last year
    return result


def save_budgets(conn, user, project, rows, *, version=None, source="web"):
    """Replace the yearly budget. rows = [(year, planned_cents, actual_cents)].

    A form passes the version it was opened with, so an old form cannot overwrite newer values.
    None is only for a new project, where nobody can have another form open.
    """
    current = conn.execute("SELECT budget_version FROM projects WHERE id = ?", (project["id"],)).fetchone()[0]
    if version is not None and str(version) != str(current):
        raise Conflict
    years = [r[0] for r in rows]
    if len(years) != len(set(years)):
        raise RuleError("Each year can appear only once in the budget.")
    if any(not 2000 <= y <= 2099 for y in years):
        raise RuleError("Budget years must be between 2000 and 2099.")
    conn.execute("UPDATE projects SET budget_version = budget_version + 1 WHERE id = ?", (project["id"],))
    old = {r["year"]: r for r in conn.execute("SELECT * FROM budgets WHERE project_id = ?", (project["id"],))}
    conn.execute("DELETE FROM budgets WHERE project_id = ?", (project["id"],))
    conn.executemany("INSERT INTO budgets VALUES (?,?,?,?)", [(project["id"], *r) for r in rows])
    new = {r[0]: {"planned_cents": r[1], "actual_cents": r[2]} for r in rows}
    none = {"planned_cents": None, "actual_cents": 0}
    for year in sorted(old.keys() | new.keys()):
        log_changes(conn, user, "budget", f"{project['project_no']} / {year}", old.get(year, none),
                    new.get(year, none), {"planned_cents": (f"Planned {year}", fmt_eur),
                                          "actual_cents": (f"Actual {year}", fmt_eur)},
                    project_id=project["id"], source=source)


# --- payments and alerts ------------------------------------------------------

PAYMENT_FIELDS = {
    "description": ("Description", text), "amount_cents": ("Amount (net)", fmt_eur),
    "planned_date": ("Planned for", fmt_date), "invoice_no": ("Invoice number", text),
    "invoice_date": ("Invoice date", fmt_date), "due_date": ("Due", fmt_date),
    "received_cents": ("Received", fmt_eur), "paid_date": ("Paid on", fmt_date),
}


def payment_status(p, on=None) -> str:
    on = on or today()
    if p["paid_date"]:
        return "paid"
    if p["invoice_date"]:
        return "overdue" if p["due_date"] < on else "open"
    return "to_invoice" if p["planned_date"] <= on else "planned"


def clean_payment(form, payment_days) -> dict:
    """Check a payment. It counts as paid, and has a paid date, only when the whole amount has arrived."""
    errors = {}
    data = {"description": " ".join(clean_text(form.get("description")).split())[:200],
            "amount_cents": parse_money(form.get("amount")),
            "invoice_no": " ".join(clean_text(form.get("invoice_no")).split())[:60] or None}
    if not data["description"]:
        errors["description"] = "Description is required."
    if not data["amount_cents"]:
        errors["amount"] = "Amount is missing or not valid, for example 12.000,00."
    for key, label in (("planned_date", "Planned date"), ("invoice_date", "Invoice date"),
                       ("due_date", "Due date"), ("paid_date", "Paid date")):
        raw = form.get(key) or None
        data[key] = parse_date(raw)
        if raw and not (data[key] and "2000" <= data[key][:4] <= "2099"):
            errors[key] = f"{label} is not a valid date."
            data[key] = None
    if not data["planned_date"] and "planned_date" not in errors:
        errors["planned_date"] = "Planned date is required."
    if data["invoice_no"] and not data["invoice_date"]:
        errors.setdefault("invoice_date", "Enter the invoice date as well.")
    if data["invoice_date"] and not data["invoice_no"]:
        errors["invoice_no"] = "Enter the invoice number as well."
    if data["invoice_date"] and not data["due_date"]:
        data["due_date"] = (date.fromisoformat(data["invoice_date"]) + timedelta(days=payment_days)).isoformat()
    if not data["invoice_date"]:
        if data["paid_date"]:
            errors.setdefault("paid_date", "A payment needs an invoice before it can be marked as paid.")
        data["due_date"] = None
    elif data["due_date"] < data["invoice_date"]:
        errors["due_date"] = "Due date is before the invoice date."
    elif data["paid_date"] and data["paid_date"] < data["invoice_date"]:
        errors["paid_date"] = "Paid date is before the invoice date."
    elif data["paid_date"] and data["paid_date"] > today():
        errors["paid_date"] = "Paid date is in the future."

    amount = data["amount_cents"]
    if form.get("received") in (None, ""):  # only a paid date, as in old lists, means that everything arrived
        data["received_cents"] = amount if data["paid_date"] else 0
    else:
        data["received_cents"] = received = parse_money(form["received"])
        if received is None:
            errors["received"] = "Received is not an amount, for example 4.000,00."
        elif received and not data["invoice_date"]:
            errors["received"] = "A payment needs an invoice before money can be received."
        elif not amount:
            pass  # already reported above
        elif received > amount:
            errors["received"] = f"This is more than the amount of {fmt_eur(amount)}. Enter it net, without VAT."
        elif received == amount and not data["paid_date"]:
            errors.setdefault("paid_date", "The whole amount has arrived. Enter the date of the payment as well.")
        elif received < amount and data["paid_date"]:
            errors["received"] = (f"This is only a part of the amount. If everything has arrived, enter {fmt_eur(amount)}. "
                                  "If not, leave “Paid on” empty.")
    if errors:
        raise RuleError(errors)
    return data


def check_invoice_rules(user, before, data):
    """An issued invoice is a record. Project managers cannot take it back; an admin can correct it."""
    if before["paid_date"] and user["role"] != "admin":
        raise RuleError("This payment is marked as paid. Only an admin can change it.")
    if before["invoice_no"] and user["role"] != "admin":
        fixed = {"invoice_no": "The invoice number", "invoice_date": "The invoice date", "amount_cents": "The amount",
                 "due_date": "The due date"}  # a later due date would silence the overdue alert
        for key, label in fixed.items():
            if data[key] != before[key]:
                raise RuleError({"amount" if key == "amount_cents" else key:
                                 f"{label} of an issued invoice can only be changed by an admin."})
        if data["received_cents"] < before["received_cents"]:
            raise RuleError({"received": "Only an admin can lower the amount that was already received."})


def save_payment(conn, user, project, data, payment_id=None, *, version=None, source="web") -> int:
    """Add a payment, or change one. A change needs the version its form was opened with."""
    if data["invoice_no"]:
        other = conn.execute("SELECT id FROM payments WHERE fold(invoice_no) = fold(?) AND id IS NOT ?",
                             (data["invoice_no"], payment_id)).fetchone()
        if other:
            raise RuleError({"invoice_no": f"Invoice number {data['invoice_no']} is already used."})
        if fold(data["invoice_no"]) in cancelled_invoices(conn):
            raise RuleError({"invoice_no": f"Invoice {data['invoice_no']} was cancelled. Use a new number."})
    values = [data[k] for k in PAYMENT_FIELDS]
    kw = {"project_id": project["id"], "source": source}
    ref = f"{project['project_no']} / {data['description']}"
    if payment_id is None:
        columns = ", ".join(PAYMENT_FIELDS)
        payment_id = conn.execute(f"INSERT INTO payments ({columns}, project_id) VALUES (?,?,?,?,?,?,?,?,?)",
                                  (*values, project["id"])).lastrowid
        log(conn, user, "payment", ref, "created", new=fmt_eur(data["amount_cents"]), **kw)
        return payment_id
    before = conn.execute("SELECT * FROM payments WHERE id = ?", (payment_id,)).fetchone()
    if not before or str(before["version"]) != str(version):
        raise Conflict
    check_invoice_rules(user, before, data)
    assignments = ", ".join(f"{k} = ?" for k in PAYMENT_FIELDS)
    conn.execute(f"UPDATE payments SET {assignments}, version = version + 1 WHERE id = ?", (*values, payment_id))
    log_changes(conn, user, "payment", ref, before, data, PAYMENT_FIELDS, **kw)
    return payment_id


def mark_paid(conn, user, project, payment, paid_date):
    """The whole amount, or the rest of it, arrived on this day. Checked like the payment form. Returns the day."""
    if payment["paid_date"] or not payment["invoice_date"]:
        raise RuleError("This payment is already marked as paid, or it has no invoice yet.")
    data = clean_payment(dict(payment) | {"amount": fmt_eur(payment["amount_cents"]), "paid_date": paid_date}, 0)
    save_payment(conn, user, project, data, payment["id"], version=payment["version"])
    return data["paid_date"]


def undo_paid(conn, user, project, payment):
    """Take back "paid". check_invoice_rules allows this only to an admin."""
    data = {k: payment[k] for k in PAYMENT_FIELDS} | {"received_cents": 0, "paid_date": None}
    save_payment(conn, user, project, data, payment["id"], version=payment["version"])


def cancelled_invoices(conn) -> set:
    """Numbers of cancelled invoices. A client has them, so they are never used again. The change log keeps them."""
    return {fold(r[0]) for r in conn.execute("SELECT old_value FROM audit_log WHERE action = 'invoice cancelled'")}


def cancel_invoice(conn, user, project, payment, reason):
    """An invoice that was sent is withdrawn. The payment can then be invoiced again under a new number."""
    reason = " ".join(clean_text(reason).split())[:200]
    if not reason:
        raise RuleError("Enter the reason for cancelling the invoice.")
    if not payment["invoice_no"] or payment["received_cents"]:
        raise RuleError("Only an invoice without any money received can be cancelled.")
    data = {k: payment[k] for k in PAYMENT_FIELDS} | {"invoice_no": None, "invoice_date": None, "due_date": None}
    save_payment(conn, user, project, data, payment["id"], version=payment["version"])
    log(conn, user, "payment", f"{project['project_no']} / {payment['description']}", "invoice cancelled",
        old=payment["invoice_no"], new=reason, project_id=project["id"])


def delete_payment(conn, user, project, payment_id):
    payment = conn.execute("SELECT * FROM payments WHERE id = ?", (payment_id,)).fetchone()
    if not payment:
        raise Conflict
    if payment["invoice_no"]:
        raise RuleError("This payment has an invoice, so it cannot be removed.")
    conn.execute("DELETE FROM payments WHERE id = ?", (payment_id,))
    log(conn, user, "payment", f"{project['project_no']} / {payment['description']}", "removed",
        old=fmt_eur(payment["amount_cents"]), project_id=project["id"])


def overdue_count(conn, user) -> int:
    """For the number in the menu, shown on every page. Counted by the database, not in Python."""
    where, args = scope(user)
    return conn.execute("SELECT count(*) FROM payments y JOIN projects p ON p.id = y.project_id"
                        f" WHERE y.paid_date IS NULL AND y.due_date < ? AND {where}", [today(), *args]).fetchone()[0]


def overdue_projects(conn) -> set:
    """Ids of all projects with an overdue invoice, for the mark in the project list."""
    return {r[0] for r in conn.execute("SELECT DISTINCT project_id FROM payments"
                                       " WHERE paid_date IS NULL AND due_date < ?", (today(),))}


def list_payments(conn, user, on=None, project_id=None, unpaid=False) -> list[dict]:
    """Payments this user may see, of all projects or of one, with status and days overdue."""
    on = on or today()
    where, args = scope(user)
    if project_id is not None:
        where, args = where + " AND p.id = ?", [*args, project_id]
    if unpaid:  # old paid invoices are most of the table, and the overview does not need them
        where += " AND y.paid_date IS NULL"
    rows = conn.execute(
        "SELECT y.*, p.project_no, p.title, p.status AS project_status, c.name AS client, u.full_name AS pm_name"
        " FROM payments y JOIN projects p ON p.id = y.project_id JOIN clients c ON c.id = p.client_id"
        f" JOIN users u ON u.id = p.pm_id WHERE {where} ORDER BY coalesce(y.due_date, y.planned_date), y.id", args)
    result = []
    for row in rows:
        item = dict(row) | {"state": payment_status(row, on), "days_overdue": 0,
                            "outstanding_cents": row["amount_cents"] - row["received_cents"]}
        if item["state"] == "overdue":
            item["days_overdue"] = (date.fromisoformat(on) - date.fromisoformat(item["due_date"])).days
        # Nothing more will be invoiced on a cancelled project. Invoices already sent still count.
        if project_id is None and item["project_status"] == "cancelled" and item["state"] in ("to_invoice", "planned"):
            continue
        result.append(item)
    return result
