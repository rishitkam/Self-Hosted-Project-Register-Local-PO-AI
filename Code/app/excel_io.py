"""Historical Excel import (preview first, then commit) and the formatted export."""
import csv
import json
import re
import sqlite3
from datetime import date
from io import BytesIO, StringIO
from math import ceil
from zipfile import ZIP_DEFLATED, ZipFile

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.utils.datetime import from_excel

from . import orders
from . import register as reg
from .db import fold, now
from .formats import clean_text, fmt_date, fmt_eur, parse_date, parse_money, split_numbers
from .i18n import translate

MAX_ROWS = 5000

# --- import -------------------------------------------------------------------

# Column names seen in old lists and in vtiger exports. Compared without case, spaces or signs.
# The first name in each list is the most specific one and wins if a sheet has several.
COLUMNS = {
    "legacy_ref": ["projektnr", "projektnummer", "projectno", "projectnumber", "altenr", "legacyid", "nr"],
    "title": ["projektname", "projekttitel", "projectname", "bezeichnung", "titel", "title", "projekt"],
    "client": ["kunde", "auftraggeber", "kundenname", "client", "customer", "account", "relatedto"],
    "pm": ["projektleiter", "projektleitung", "projectmanager", "pl", "pm", "verantwortlich", "assignedto"],
    "area": ["bereich", "geschaeftsfeld", "fachbereich", "practicearea", "area"],
    "status": ["status", "projektstatus"],
    "start_date": ["beginn", "startdatum", "startdate", "start"],
    "end_date": ["ende", "enddatum", "enddate", "end", "targetenddate"],
    "contract": ["auftragswertnetto", "auftragswert", "auftragssumme", "contractvaluenet", "contractvalue",
                 "targetbudget"],
    "payment_days": ["zahlungsziel", "zahlungszieltage", "paymentterms", "paymentdays"],
    "po_number": ["bestellnr", "bestellnummer", "ponumber", "pono"],
    "notes": ["bemerkung", "bemerkungen", "notizen", "notes", "description"],
}
PAYMENT_COLUMNS = {
    "legacy_ref": COLUMNS["legacy_ref"],
    "description": ["beschreibung", "rate", "position", "description", "text", "leistung"],
    "amount": ["betragnetto", "betrag", "amountnet", "amount"],
    "planned_date": ["geplantam", "plandatum", "plannedfor", "planneddate"],
    "invoice_no": ["rechnungsnr", "rechnungsnummer", "invoiceno", "invoicenumber"],
    "invoice_date": ["rechnungsdatum", "invoicedate"],
    "due_date": ["faelligam", "faellig", "duedate", "due"],
    "paid_date": ["bezahltam", "paidon", "paiddate"],  # without an amount received: everything arrived
    "received": ["erhalten", "erhaltennetto", "received"],
}
STATUS_WORDS = {
    "planned": "geplant angebot planned prospecting offen open initiated",
    "active": "aktiv laufend inarbeit inbearbeitung beauftragt active inprogress running",
    "on_hold": "pausiert ruht wartet wartend onhold waitingforfeedback",
    "completed": "abgeschlossen fertig beendet erledigt completed delivered archived closed",
    "cancelled": "storniert abgebrochen verloren cancelled canceled",
}
STATUS_WORDS = {word: status for status, words in STATUS_WORDS.items() for word in words.split()}


def _key(value) -> str:
    text = fold(value)
    for a, b in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
        text = text.replace(a, b)
    return re.sub(r"[^a-z0-9]", "", text)


def _text(value) -> str:
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return " ".join(str(value if value is not None else "").split())


def _date(value):
    """Dates as Excel lists have them: real dates, day numbers, two-digit years, or with a time."""
    if isinstance(value, (int, float)) and not isinstance(value, bool) and 36526 <= value <= 73050:
        return from_excel(value).date().isoformat()  # Excel's day number, 2000 to 2099
    if isinstance(value, str):
        value = re.sub(r"[ T]00:00(:00)?$", "", value.strip())
        value = re.sub(r"^(\d{1,2}\.\d{1,2}\.)(\d\d)$", r"\g<1>20\2", value)
    return value


def _money(value):
    """'45 T€' means 45,000 euros. Words such as 'netto' are ignored."""
    if not isinstance(value, str):
        return value
    text = re.sub(r"(?i)\b(netto|net)\b", "", value).strip()
    if m := re.fullmatch(r"(?i)([\d.,]+)\s*(?:T€|TEUR|k€)", text):
        cents = parse_money(m[1])
        return cents * 10 if cents is not None else value  # cents * 1000 / 100, as an amount in euros
    return text


def _open_book(filename, data):
    """Return [(sheet name, hidden?, rows)]. CSV exports, as vtiger writes them, count as one sheet."""
    if data[:4] == b"PK\x03\x04":
        try:
            book = load_workbook(BytesIO(data), read_only=True, data_only=True)
            return [(ws.title, ws.sheet_state != "visible", list(ws.iter_rows(values_only=True, max_row=MAX_ROWS + 50)))
                    for ws in book.worksheets]
        except Exception as exc:
            raise reg.RuleError("This file is damaged or protected and cannot be read.") from exc
    if not filename.lower().endswith(".csv"):
        raise reg.RuleError("Please upload an .xlsx or .csv file. Old .xls files can be saved as .xlsx in Excel.")
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = data.decode("cp1252", errors="replace")
    first = text.split("\n", 1)[0]
    delimiter = max(";,\t", key=first.count)
    return [(filename, False, list(csv.reader(StringIO(text), delimiter=delimiter))[:MAX_ROWS + 50])]


def _read_sheet(rows, columns, required):
    """Find the header in the first 25 rows. Returns (rows as dicts, ignored column names) or None."""
    for head, row in enumerate(rows[:25]):
        keys, mapping, years = [_key(c) for c in row], {}, {}
        for field, names in columns.items():
            found = next((keys.index(n) for n in names if n in keys and keys.index(n) not in mapping), None)
            if found is not None:
                mapping[found] = field
        if not required <= set(mapping.values()):
            continue
        for i, key in enumerate(keys):
            if m := re.fullmatch(r"(budget|planned|geplant|ist|istkosten|actual)(20\d\d)(netto|net)?", key):
                years[i] = ("actual" if m[1] in ("ist", "istkosten", "actual") else "planned", int(m[2]))
        ignored = [_text(c) for i, c in enumerate(row) if keys[i] and i not in mapping and i not in years]
        result = []
        for number, values in enumerate(rows[head + 1:], head + 2):
            filled = [c for c in values if c not in (None, "")]
            if not filled or re.match(r"(gesamt|summe|total)", _key(filled[0])):
                continue
            item = {"row": number, **dict.fromkeys(columns)}
            item |= {field: values[i] for i, field in mapping.items() if i < len(values)}
            item["years"] = [(kind, year, values[i]) for i, (kind, year) in years.items()
                             if i < len(values) and values[i] not in (None, "", 0, "-", "–")]
            result.append(item)
        if len(result) > MAX_ROWS:
            raise reg.RuleError(f"A sheet has more than {MAX_ROWS} rows. Please split the file.")
        return result, ignored
    return None


def _find_pm(people, value):
    """'Ben Muster', 'Muster, Ben' and the username all find the same person."""
    name = _text(value)
    last, comma, first = name.partition(",")
    return people.get(_key(name)) or (people.get(_key(first + last)) if comma else None)


def _differences(conn, ref, row):
    """What a list says differently about a project that was already imported."""
    old = conn.execute(reg.PROJECT_SQL + " WHERE p.legacy_ref = ?", (ref,)).fetchone()
    fields = (("title", "title"), ("start_date", "start"), ("end_date", "end"), ("contract_cents", "contract value"),
              ("status", "status"))
    changes = []
    for key, label in fields:
        if key in row["data"] and row["data"][key] != old[key]:
            show = reg.PROJECT_FIELDS[key][1]
            changes.append(f"{label} ({show(row['data'][key])} instead of {show(old[key])})")
    return old, changes


def plan_import(conn, user, data: bytes, filename="list.xlsx", default_area="") -> dict:
    """Check every row without saving anything. Returns rows marked ok, warning, skip or error."""
    projects, payments, notes, sheets = [], [], [], []
    for name, hidden, rows in _open_book(filename, data):
        for kind, columns, required, target in (
                ("payments", PAYMENT_COLUMNS, {"legacy_ref", "description", "amount"}, payments),
                ("projects", COLUMNS, {"title", "client", "start_date", "end_date"}, projects)):
            found = None if hidden else _read_sheet(rows, columns, required)
            if found:
                target += [r | {"sheet": name} for r in found[0]]
                sheets.append(f"{name}: {len(found[0])} {kind}")
                if found[1]:
                    notes.append(f"Sheet {name}: these columns are not imported: {', '.join(found[1])}.")
                break
        else:
            if any(any(c not in (None, "") for c in r) for r in rows):
                notes.append(f"Sheet {name} is not imported, because it is hidden." if hidden else
                             f"Sheet {name} is not imported, because it has no known column headings.")
    if not projects:
        raise reg.RuleError("No project list found. A sheet needs at least the columns "
                            "Projektname, Kunde, Beginn and Ende (or Title, Client, Start, End).")

    areas = {_key(v): r["code"] for r in conn.execute("SELECT code, name FROM practice_areas WHERE active = 1")
             for v in (r["code"], r["name"], f"{r['code']} {r['name']}")}
    people = {_key(v): r["id"] for r in conn.execute("SELECT id, username, full_name FROM users WHERE active = 1")
              for v in (r["full_name"], r["username"])}
    known_refs = {r[0] for r in conn.execute("SELECT legacy_ref FROM projects WHERE legacy_ref IS NOT NULL")}
    used_numbers = {r[0] for r in conn.execute("SELECT project_no FROM projects")}
    used_invoices = {fold(r[0]) for r in conn.execute("SELECT invoice_no FROM payments WHERE invoice_no IS NOT NULL")}
    used_invoices |= reg.cancelled_invoices(conn)
    same = {(fold(r[0]), fold(r[1]), r[2]) for r in conn.execute(
        "SELECT p.title, c.name, p.start_date FROM projects p JOIN clients c ON c.id = p.client_id")}
    last_seq = {(r[0], r[1]): r[2] for r in conn.execute("SELECT * FROM id_counters")}
    used_orders = {(fold(r[0]), fold(r[1])) for r in conn.execute(
        "SELECT c.name, o.number FROM purchase_orders o JOIN clients c ON c.id = o.client_id")}
    removed = {r[0]: r[1] for r in conn.execute("SELECT entity_ref, old_value FROM audit_log"
                                                " WHERE entity = 'project' AND action = 'removed' ORDER BY id")}

    plan, seen, context = [], {}, (areas, people, used_numbers, known_refs, same, last_seq, used_orders, removed,
                                   default_area)
    for src in projects:
        row = _plan_row(conn, user, src, context)
        ref = row["legacy_ref"]
        if ref and ref in seen:
            row["state"], row["messages"] = "error", [f"Same project number as row {seen[ref]}."]
        elif ref in known_refs:
            row["known"], changes = _differences(conn, ref, row)
            row["known"] = row["known"]["project_no"]
            row["state"], row["messages"] = "skip", [f"Already imported as {row['known']}."] + (
                [f"This list has another {', '.join(changes)}. Please change it in the register by hand."] if changes else [])
        if ref:
            seen.setdefault(ref, f"{src['row']} in {src['sheet']}")
        plan.append(row)

    by_ref = {r["legacy_ref"]: r for r in plan if r["legacy_ref"]}
    problems = []
    for src in payments:
        ref, amount = _text(src["legacy_ref"]), _money(src["amount"])
        try:
            owner = by_ref.get(ref) if ref else None
            if not owner:
                raise reg.RuleError(f"There is no project {ref or 'without a number'} in this file.")
            fields = {k: _date(v) if k.endswith("_date") else v for k, v in src.items()}
            item = reg.clean_payment({**fields, "amount": amount, "invoice_no": _text(src["invoice_no"])}, 30)
            if owner["state"] == "skip":
                if item["invoice_no"] and fold(item["invoice_no"]) in used_invoices:
                    continue  # this payment came in with the earlier import
                if conn.execute("SELECT 1 FROM payments y JOIN projects p ON p.id = y.project_id WHERE p.legacy_ref = ?"
                                " AND fold(y.description) = fold(?) AND y.amount_cents = ? AND y.invoice_no IS ?",
                                (ref, item["description"], item["amount_cents"], item["invoice_no"])).fetchone():
                    continue
                raise reg.RuleError(f"New payment for {owner['known']}. Please add it in the register by hand.")
            if owner["state"] == "error":
                raise reg.RuleError("Its project cannot be imported.")
            if item["invoice_no"] and fold(item["invoice_no"]) in used_invoices:
                raise reg.RuleError(f"Invoice number {item['invoice_no']} is already used.")
            if item["invoice_no"]:
                used_invoices.add(fold(item["invoice_no"]))
            owner["payments"].append(item)
        except reg.RuleError as exc:
            problems.append({"row": src["row"], "sheet": src["sheet"], "ref": ref, "cents": parse_money(amount) or 0,
                             "message": "\n".join(exc.errors.values())})
    good = [r for r in plan if r["state"] in ("ok", "warning")]
    totals = {"file": sum(parse_money(_money(p["contract"])) or 0 for p in projects),
              "import": sum(r["data"]["contract_cents"] for r in good),
              "payments_file": sum(parse_money(_money(p["amount"])) or 0 for p in payments),
              "payments_import": sum(y["amount_cents"] for r in good for y in r["payments"])}
    return {"rows": plan, "payment_errors": problems, "notes": notes, "sheets": sheets, "totals": totals}


def _plan_row(conn, user, src, context) -> dict:
    """Check one project row. Everything that is guessed gets a note the admin can read."""
    areas, people, used_numbers, known_refs, same, last_seq, used_orders, removed, default_area = context
    errors, notes, extra = [], [], []
    ref = _text(src["legacy_ref"])
    row = {"row": src["row"], "sheet": src["sheet"], "legacy_ref": ref, "project_no": None, "payments": [], "budgets": []}
    area = areas.get(_key(src["area"])) or areas.get(_key(src["area"]).zfill(2))
    if not area and default_area and not _text(src["area"]):
        area = default_area
    start, end = parse_date(_date(src["start_date"])), parse_date(_date(src["end_date"]))
    if m := reg.PROJECT_NO.fullmatch(ref):  # already in the new format: keep the number
        if m[2] not in areas.values():
            errors.append(f"Practice area {m[2]} does not exist.")
        elif ref in used_numbers and ref not in known_refs:
            errors.append(f"Project number {ref} is already used.")
        else:
            row["project_no"], area = ref, m[2]
            if start and start[2:4] != m[1]:
                notes.append(f"The number {ref} does not match the start year {start[:4]}.")
            if ref in removed and fold(removed[ref]) != fold(_text(src["title"])):
                errors.append(f"The number {ref} belonged to “{removed[ref]}” until that import was undone. It is not given"
                              " to another project.")
            if int(m[3]) > last_seq.get((2000 + int(m[1]), m[2]), 0) + 100:
                errors.append(f"The number {ref} is far above the numbers in use. "
                              f"It would leave only {999 - int(m[3])} numbers for this year and area.")
    elif not ref and start and (fold(_text(src["title"])), fold(_text(src["client"])), start) in same:
        errors.append("A project with this title, client and start date is already in the register.")
    elif not ref:
        same.add((fold(_text(src["title"])), fold(_text(src["client"])), start))
    if not area:
        errors.append(f"Practice area “{_text(src['area']) or 'empty'}” is unknown.")

    pm_id = _find_pm(people, src["pm"])
    if not pm_id:
        pm_id, old = user["id"], _text(src["pm"])
        notes.append(f"Project manager “{old or 'empty'}” is not an active user. {user['full_name']} is entered instead.")
        if old:
            extra.append(f"Project manager in the old list: {old}")
    status = STATUS_WORDS.get(_key(src["status"]))
    if not status:
        status = "active" if end and end >= reg.today() else "completed"
        old = _text(src["status"])
        notes.append(f"Status “{old or 'empty'}” is unknown. Set to {reg.STATUSES[status]} because of the end date.")
        if old:
            extra.append(f"Status in the old list: {old}")
    terms = re.search(r"\d{1,3}", _text(src["payment_days"]))
    form = {"title": _text(src["title"]), "client": _text(src["client"]), "start_date": start, "end_date": end,
            "contract": _money(src["contract"]), "status": status, "pm_id": pm_id, "area_code": area or "",
            "po_number": _text(src["po_number"]), "payment_days": terms[0] if terms else "",
            "notes": "\n".join(filter(None, [str(src["notes"] or "").strip(), *extra]))}
    for key, label, limit in (("po_number", "PO number", 100), ("notes", "Notes", 5000)):
        if len(form[key]) > limit:
            notes.append(f"{label} is longer than {limit} characters and will be cut.")
    if isinstance(src["contract"], str) and _money(src["contract"]) != src["contract"].strip():
        notes.append(f"Contract value “{src['contract'].strip()}” is read as {fmt_eur(parse_money(form['contract']))}.")
    try:
        row["data"] = reg.clean_project(conn, user, form)
    except reg.RuleError as exc:
        errors += [m for k, m in exc.errors.items() if k != "area_code"]
        row["data"] = {"title": form["title"], "client": form["client"]}

    budgets = {}
    for kind, year, value in src["years"]:
        cents = parse_money(_money(value))
        if cents is None:
            errors.append(f"Budget {year}: “{_text(value)}” is not an amount.")
        else:
            budgets.setdefault(year, {"planned": 0, "actual": 0})[kind] = cents
    row["budgets"] = [(y, b["planned"], b["actual"]) for y, b in sorted(budgets.items())]
    planned = sum(b[1] for b in row["budgets"])
    if planned and row["data"].get("contract_cents") and planned != row["data"]["contract_cents"]:
        notes.append("The yearly budgets do not add up to the contract value.")
    if not errors:
        own = []
        for number in split_numbers(row["data"]["po_number"]):
            if (fold(form["client"]), fold(number)) in used_orders:  # an order belongs to one project only
                notes.append(f"Order number {number} already belongs to another project of this client. "
                             "It is written to the notes.")
                row["data"]["notes"] = f"{row['data']['notes']}\nOrder number in the old list: {number}".strip()
            else:
                own.append(number)
                used_orders.add((fold(form["client"]), fold(number)))
        row["data"]["po_number"] = ", ".join(own)
    row["state"], row["messages"] = "error" if errors else "warning" if notes else "ok", errors + notes
    return row


def _rows_to_save(record) -> list[dict]:
    return [r for r in json.loads(record["plan_json"])["rows"] if r["state"] in ("ok", "warning")]


def commit_import(conn, user, import_id) -> int:
    """Save all rows marked ok or warning, in one transaction: all of them or none."""
    record = conn.execute("SELECT * FROM imports WHERE id = ?", (import_id,)).fetchone()
    if not record:
        raise reg.Conflict
    if record["status"] != "preview":
        raise reg.RuleError("This list was already imported.")
    rows = _rows_to_save(record)
    changed = reg.RuleError("The register has changed since this check. Please upload the file again.")
    pms = {r[0] for r in conn.execute("SELECT id FROM users WHERE active = 1")}
    areas = {r[0] for r in conn.execute("SELECT code FROM practice_areas WHERE active = 1")}
    try:
        # Numbers taken over from the old list are reserved before new ones are handed out.
        for row in sorted(rows, key=lambda r: r["project_no"] is None):
            if row["data"]["pm_id"] not in pms or row["data"]["area_code"] not in areas:
                raise changed
            project = reg.create_project(conn, user, row["data"], source="import", project_no=row["project_no"],
                                         legacy_ref=row["legacy_ref"] or None)
            orders.add_from_project(conn, user, project, row["data"], source="import")
            conn.execute("UPDATE projects SET import_id = ? WHERE id = ?", (import_id, project["id"]))
            if row["budgets"]:
                reg.save_budgets(conn, user, project, row["budgets"], source="import")
            for item in row["payments"]:
                reg.save_payment(conn, user, project, item, source="import")
    except sqlite3.IntegrityError as exc:  # a number from the list was taken after the check
        raise changed from exc
    # From now on the record says who imported the list and when, no longer who uploaded it for the check.
    conn.execute("UPDATE imports SET status = 'done', created_by = ?, created_at = ? WHERE id = ?",
                 (user["id"], now(), import_id))
    reg.log(conn, user, "import", record["filename"], "finished", new=f"{len(rows)} projects", source="import")
    return len(rows)


def undo_import(conn, user, import_id) -> int:
    """Remove the projects of an import again: all of them, or none if somebody has worked on one since.

    The counters stay as they are, so the removed project numbers are not given out again.
    """
    record = conn.execute("SELECT * FROM imports WHERE id = ?", (import_id,)).fetchone()
    projects = conn.execute("SELECT * FROM projects WHERE import_id = ? ORDER BY project_no", (import_id,)).fetchall()
    if not projects:
        raise reg.RuleError("This import cannot be undone. Either this was already done, or it was made before"
                            " the register could undo imports.")
    # Every change leaves an entry in the change log: to the project, its budget, its payments or a purchase order.
    changed = [r[0] for r in conn.execute(
        "SELECT p.project_no FROM projects p WHERE p.import_id = ? AND EXISTS (SELECT 1 FROM audit_log a"
        " WHERE a.project_id = p.id AND a.source <> 'import') ORDER BY p.project_no", (import_id,))]
    if changed:
        more = f" and {len(changed) - 10} more" if len(changed) > 10 else ""
        raise reg.RuleError(f"This import cannot be undone, because these projects were changed since:"
                            f" {', '.join(changed[:10])}{more}. Nothing was removed. Please correct the projects"
                            " by hand, or set them to Cancelled.")
    for project in projects:
        for table in ("purchase_orders", "payments", "budgets"):
            conn.execute(f"DELETE FROM {table} WHERE project_id = ?", (project["id"],))
        conn.execute("DELETE FROM projects WHERE id = ?", (project["id"],))
        reg.log(conn, user, "project", project["project_no"], "removed", old=project["title"],
                project_id=project["id"], source="import")
    # A client without any project or order is shown nowhere. Left behind, it would keep a misspelled name alive.
    conn.execute("DELETE FROM clients WHERE id NOT IN (SELECT client_id FROM projects)"
                 " AND id NOT IN (SELECT client_id FROM purchase_orders)")
    conn.execute("UPDATE imports SET undone_at = ? WHERE id = ?", (now(), import_id))
    reg.log(conn, user, "import", record["filename"], "undone", old=f"{len(projects)} projects", source="import")
    return len(projects)


def last_imports(conn) -> list[dict]:
    """The last ten finished imports. 'saved' is what was imported, 'present' is what can still be undone."""
    rows = conn.execute("SELECT i.*, u.full_name, (SELECT count(*) FROM projects WHERE import_id = i.id) AS present"
                        " FROM imports i JOIN users u ON u.id = i.created_by WHERE i.status = 'done'"
                        " ORDER BY i.created_at DESC, i.id DESC LIMIT 10")
    return [dict(r) | {"saved": len(_rows_to_save(r))} for r in rows]


def store_preview(conn, user, filename, plan) -> int:
    return conn.execute("INSERT INTO imports (filename, plan_json, created_by, created_at) VALUES (?,?,?,?)",
                        (filename, json.dumps(plan, ensure_ascii=False), user["id"], now())).lastrowid


# --- export -------------------------------------------------------------------

HEAD_FILL = PatternFill("solid", fgColor="17424D")
OVERDUE_FILL = PatternFill("solid", fgColor="FBE3DC")
TOTAL_FILL = PatternFill("solid", fgColor="E8EFF1")
LINE = Border(bottom=Side(style="thin", color="D5DEE1"))
EUR, DAY = '#,##0.00 "€"', "dd.mm.yyyy"


def _sheet(book, lang, title, columns, rows, subtitle, highlight=None):
    """columns = [(heading, width, kind)], kind is text, eur, date or int. subtitle has two lines.

    Returns the totals of the amount columns, in the order of the columns.
    """
    title, subtitle = translate(title, lang), [translate(line, lang) for line in subtitle]
    columns = [(translate(heading, lang), width, kind) for heading, width, kind in columns]
    ws = book.create_sheet(title)
    ws.sheet_view.showGridLines = False
    ws["A1"], ws["A2"], ws["A3"] = title, *subtitle
    ws["A1"].font = Font(name="Calibri", size=15, bold=True, color="17424D")
    ws["A2"].font = ws["A3"].font = Font(name="Calibri", size=9, color="5E6F75")
    head, first, last = 4, 5, 4 + len(rows)
    wrap, top = Alignment(wrap_text=True, vertical="top"), Alignment(vertical="top")
    for c, (name, width, kind) in enumerate(columns, 1):
        cell = ws.cell(head, c, name)
        cell.font, cell.fill = Font(name="Calibri", bold=True, color="FFFFFF"), HEAD_FILL
        cell.alignment = Alignment(horizontal="left" if kind == "text" else "right", vertical="center")
        ws.column_dimensions[get_column_letter(c)].width = max(width, len(name) + 4)  # room for the filter button
    ws.row_dimensions[head].height = 22
    totals = []
    styles = {}  # building a style is slow, so cells that look the same share one (three times faster)
    for r, row in enumerate(rows, first):
        marked = bool(highlight and highlight(row))
        for c, (value, (_, _, kind)) in enumerate(zip(row, columns), 1):
            if kind == "date" and value:
                value = date.fromisoformat(value)
            elif kind == "eur" and value is not None:
                value = value / 100
            if kind == "text" and value:
                value = clean_text(value)
            cell = ws.cell(r, c, value if value != "" else None)
            if kind == "text" and isinstance(value, str):
                cell.data_type = "s"  # a title starting with "=" stays text and never runs as a formula
            if (kind, marked) in styles:
                cell._style = styles[kind, marked]
                continue
            if kind == "text":
                cell.alignment = wrap
            else:
                cell.alignment = top
                cell.number_format = {"eur": EUR, "date": DAY}.get(kind, "General")
            cell.border = LINE
            if marked:
                cell.fill = OVERDUE_FILL
            styles[kind, marked] = cell._style
    if rows:
        ws.auto_filter.ref = f"A{head}:{get_column_letter(len(columns))}{last}"
        for c, (_, _, kind) in enumerate(columns, 1):
            cell = ws.cell(last + 1, c, translate("Total of visible rows", lang) if c == 1 else None)
            if kind == "eur":
                letter = get_column_letter(c)
                cell.value, cell.number_format = f"=SUBTOTAL(109,{letter}{first}:{letter}{last})", EUR
                totals.append(sum(row[c - 1] or 0 for row in rows) / 100)
            cell.font, cell.fill = Font(name="Calibri", bold=True), TOTAL_FILL
    ws.freeze_panes = ws.cell(first, 3)
    ws.page_setup.orientation, ws.page_setup.paperSize = "landscape", ws.PAPERSIZE_A4
    # About 200 characters side by side stay readable on one page. A wider sheet is printed on several pages side
    # by side, each with the first two columns.
    total_width = sum(d.width for d in ws.column_dimensions.values())
    ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = ceil(total_width / 200), 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_margins.left = ws.page_margins.right = 0.4
    ws.print_title_rows, ws.print_title_cols = f"{head}:{head}", "A:B"
    ws.oddFooter.left.text, ws.oddFooter.right.text = title, translate("Page &P of &N", lang)
    return totals


def _store_totals(data, totals) -> bytes:
    """Write the result next to each total formula.

    Excel works out a formula only when the file is open for editing. A preview and the protected
    view show the stored result, and openpyxl stores none.
    """
    out = BytesIO()
    with ZipFile(BytesIO(data)) as old, ZipFile(out, "w", ZIP_DEFLATED) as new:
        for item in old.infolist():
            content = old.read(item)
            if sheet := re.fullmatch(r"xl/worksheets/sheet(\d+)\.xml", item.filename):
                values = iter(totals[int(sheet[1]) - 1])
                content = re.sub(rb"(<f>SUBTOTAL[^<]*</f>)<v\s*(?:/>|></v>)",
                                 lambda f, values=values: f[1] + b"<v>%.2f</v>" % next(values), content)
            new.writestr(item, content)
    return out.getvalue()


def export_workbook(conn, user, where="1=1", args=(), filters="", lang="en") -> bytes:
    """Everything this user may see, or the part that a filter leaves (where, args, and the filter in words).

    A project manager gets only their own projects. The rights are applied here, whatever the filter says.
    """
    scope, own = reg.scope(user)
    projects = conn.execute(reg.PROJECT_SQL + f" WHERE {scope} AND {where} ORDER BY p.project_no",
                            [*own, *args]).fetchall()
    ids = {p["id"] for p in projects}
    payments = [y for y in reg.list_payments(conn, user) if y["project_id"] in ids]
    all_orders, numbers = [o for o in orders.list_orders(conn, user) if o["project_id"] in ids], {}
    for o in all_orders:
        numbers.setdefault(o["project_id"], []).append(o["number"])
    budgets = {}
    for b in conn.execute("SELECT * FROM budgets ORDER BY year"):
        if b["project_id"] in ids:
            budgets.setdefault(b["project_id"], {})[b["year"]] = b
    years = sorted({y for b in budgets.values() for y in b})
    status = {key: translate(name, lang) for key, name in reg.STATUSES.items()}
    payment_status = {key: translate(name, lang) for key, name in reg.PAYMENT_STATUSES.items()}
    stamp = [f"Exported {fmt_date(now())} {now()[11:16]} by {user['full_name']}."
             + (f" Only projects with {clean_text(filters)}." if filters else "") + " Amounts in euros, net.",
             "To leave out cancelled projects, filter by status; the totals follow the filter."
             " Planned payments of cancelled projects are not listed."]

    sums = {}
    for y in payments:
        s = sums.setdefault(y["project_id"], {"invoiced": 0, "paid": 0, "overdue": 0})
        if y["invoice_date"]:
            s["invoiced"] += y["amount_cents"]
        s["paid"] += y["received_cents"]
        if y["state"] == "overdue":
            s["overdue"] += y["outstanding_cents"]
    none = {"invoiced": 0, "paid": 0, "overdue": 0}

    book = Workbook()
    book.properties.creator, book.properties.title = user["full_name"], translate("Project register", lang)
    book.remove(book.active)
    totals = []  # of each sheet, in this order
    totals.append(_sheet(book, lang, "Projects", [
        ("Project no.", 13, "text"), ("Title", 42, "text"), ("Client", 32, "text"), ("Practice area", 25, "text"),
        ("Project manager", 20, "text"), ("Status", 12, "text"), ("Start", 12, "date"), ("End", 12, "date"),
        ("Contract value", 17, "eur"), ("Invoiced", 17, "eur"), ("Paid", 17, "eur"), ("Overdue", 17, "eur"),
        ("Not yet invoiced", 17, "eur"),
        ("PO number", 20, "text"), ("Old number", 14, "text"), ("Notes", 40, "text")],
        [[p["project_no"], p["title"], p["client"], f"{p['area_code']} {p['area_name']}", p["pm_name"],
          status[p["status"]], p["start_date"], p["end_date"], p["contract_cents"],
          *(sums.get(p["id"], none)[k] for k in ("invoiced", "paid", "overdue")),
          p["contract_cents"] - sums.get(p["id"], none)["invoiced"],
          ", ".join(numbers.get(p["id"], [])), p["legacy_ref"], p["notes"]] for p in projects], stamp, lambda r: r[11]))
    totals.append(_sheet(book, lang, "Budget by year",
           [("Project no.", 13, "text"), ("Title", 42, "text"), ("Status", 12, "text"),
            *[(f"{k} {y}", 17, "eur") for y in [*years, "total"] for k in ("Planned", "Actual")]],
           [[p["project_no"], p["title"], status[p["status"]],
             *[budgets[p["id"]][y][k] if y in budgets[p["id"]] else None
               for y in years for k in ("planned_cents", "actual_cents")],
             *[sum(b[k] for b in budgets[p["id"]].values()) for k in ("planned_cents", "actual_cents")]]
            for p in projects if p["id"] in budgets], stamp))
    totals.append(_sheet(book, lang, "Payments", [
        ("Project no.", 13, "text"), ("Description", 36, "text"), ("Client", 32, "text"), ("Amount", 17, "eur"),
        ("Received", 17, "eur"), ("Outstanding", 17, "eur"), ("Project manager", 20, "text"), ("Project status", 14, "text"), ("Planned for", 13, "date"), ("Invoice no.", 16, "text"), ("Invoice date", 13, "date"), ("Due", 13, "date"),
        ("Paid on", 13, "date"), ("Status", 16, "text"), ("Days overdue", 13, "int")],
        [[y["project_no"], y["description"], y["client"], y["amount_cents"], y["received_cents"],
          y["outstanding_cents"] if y["invoice_no"] else None, y["pm_name"],
          status[y["project_status"]], y["planned_date"], y["invoice_no"],
          y["invoice_date"], y["due_date"], y["paid_date"], payment_status[y["state"]],
          y["days_overdue"] or None] for y in payments], stamp, lambda r: r[14]))
    totals.append(_sheet(book, lang, "Orders", [
        ("Project no.", 13, "text"), ("PO number", 24, "text"), ("Title", 42, "text"), ("Client", 32, "text"),
        ("Order date", 13, "date"), ("Net value", 17, "eur"), ("PDF", 30, "text")],
        [[o["project_no"], o["number"], o["title"], o["client"], o["order_date"], o["net_cents"], o["filename"]]
         for o in all_orders], stamp))
    out = BytesIO()
    book.save(out)
    return _store_totals(out.getvalue(), totals)
