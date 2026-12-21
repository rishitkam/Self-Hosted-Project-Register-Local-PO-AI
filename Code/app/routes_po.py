"""Purchase orders: upload, read, human confirmation, save to the register."""
import hashlib
import json
from datetime import datetime

from fastapi import APIRouter, Depends, Request
from fastapi.responses import Response

from . import orders
from . import register as reg
from .db import fold, get_settings, now, tx
from .extraction.checks import DOCUMENT, LABELS, compare, payment_rows, show_payments
from .extraction.engines import EngineError, installed_models
from .extraction.pdf import PdfError, page_image, read_pdf
from .formats import fmt_eur
from .reading import read_draft
from .web import (PAGE_SIZE, NotFound, area_choices, current_user, db, flash, form_data, go, paging, pm_choices,
                  read_upload, render)

router = APIRouter()


def reader_choices(settings):
    """(value, label) for the reader menu. The admin's default comes first."""
    choices = [(f"ollama:{m}", f"{m} (Ollama)") for m in installed_models(settings)]
    choices += [(f"openai:{m}", f"{m} (OpenAI-compatible)") for m in installed_models(settings, "openai")]
    choices.append(("rules:", "Offline rules (no AI)"))
    default = settings["engine"] + ":" + settings.get(settings["engine"] + "_model", "")
    if default not in dict(choices):
        choices.append((default, f"{default.partition(':')[2] or 'No model set'} (not available now)"))
    return sorted(choices, key=lambda c: c[0] != default)


def chosen_reader(form, settings):
    """Only readers from the menu are accepted, so nobody can point the app at another model."""
    choice = str(form.get("reader") or "")
    if choice not in dict(reader_choices(settings)):
        raise EngineError("This reader is not available. Choose one from the list.")
    engine, _, model = choice.partition(":")
    return engine, model or None


# The state adds two cases to the stored status: the order is being read, or no reading has worked so far.
DRAFT_SQL = """
SELECT d.*, u.full_name AS uploader, p.project_no,
       CASE WHEN d.reading_with <> '' THEN 'reading'
            WHEN d.status = 'pending' AND d.result_json = '' THEN 'failed' ELSE d.status END AS state
FROM po_drafts d JOIN users u ON u.id = d.created_by LEFT JOIN projects p ON p.id = d.project_id
"""
STATES = {"reading": "Reading", "failed": "Not read", "pending": "To check", "confirmed": "Confirmed",
          "rejected": "Rejected"}


def draft_for(conn, user, draft_id):
    draft = conn.execute(DRAFT_SQL + " WHERE d.id = ?", (draft_id,)).fetchone()
    if not draft:
        raise NotFound
    # After confirmation the order belongs to the project. Before that, to the person who uploaded it.
    if draft["project_no"]:
        allowed = reg.can_access(user, reg.get_project(conn, draft["project_no"]))
    else:
        allowed = user["role"] == "admin" or draft["created_by"] == user["id"]
    if not allowed:
        raise reg.Forbidden
    return draft


def stored_pdf(request, draft) -> bytes:
    path = request.app.state.uploads / f"{draft['sha256']}.pdf"
    if not path.exists():
        raise NotFound
    return path.read_bytes()


def pending_for(conn, user, draft_id, states=("pending",)):
    draft = draft_for(conn, user, draft_id)
    if draft["state"] not in states:
        raise reg.Conflict
    return draft


def po_page(request, conn, user, status=200, errors=None):
    mine = (user["role"] == "admin", user["id"])
    shown = paging(request, conn.execute("SELECT count(*) FROM po_drafts WHERE ? OR created_by = ?", mine).fetchone()[0])
    rows = conn.execute(DRAFT_SQL + " WHERE ? OR d.created_by = ? ORDER BY d.id DESC LIMIT ? OFFSET ?",
                        (*mine, PAGE_SIZE, shown["first"])).fetchall()
    return render(request, "po_list.html", conn, user, status, rows=rows, errors=errors or {}, paging=shown, STATES=STATES,
                  readers=reader_choices(get_settings(conn)))


@router.get("/po")
def po_list(request: Request, conn=Depends(db), user=Depends(current_user)):
    return po_page(request, conn, user)


def read_now_or_later(request, draft_id, engine):
    """The offline rules are done in a moment. A model takes much longer, so it works in the background."""
    if engine == "rules":
        read_draft(request.app.state.db_path, request.app.state.uploads, draft_id)
    else:
        request.app.state.reading.add(draft_id)
    return go(f"/po/{draft_id}")


@router.post("/po")
def po_upload(request: Request, form=Depends(form_data), conn=Depends(db), user=Depends(current_user)):
    try:
        filename, data = read_upload(form)
        read_pdf(data)  # quick; tells the person now if this is a scan, damaged or no PDF at all
        engine, model = chosen_reader(form, get_settings(conn))
    except (reg.RuleError, PdfError, EngineError) as exc:
        return po_page(request, conn, user, 422, {"file": str(exc)})
    digest = hashlib.sha256(data).hexdigest()
    (request.app.state.uploads / f"{digest}.pdf").write_bytes(data)
    with tx(conn):
        draft_id = conn.execute(
            "INSERT INTO po_drafts (filename, sha256, engine, model, result_json, reading_with, created_by, created_at)"
            " VALUES (?,?,?,?,'',?,?,?)",
            (filename, digest, engine, model or "", f"{engine}:{model or ''}", user["id"], now())).lastrowid
        reg.log(conn, user, "purchase order", filename, "uploaded", new=model or "offline rules", source="po")
    return read_now_or_later(request, draft_id, engine)


@router.post("/po/{draft_id}/reread")
def po_reread(request: Request, draft_id: int, form=Depends(form_data), conn=Depends(db), user=Depends(current_user)):
    pending_for(conn, user, draft_id, ("pending", "failed"))
    try:
        engine, model = chosen_reader(form, get_settings(conn))
    except EngineError as exc:
        flash(request, str(exc), "error")
        return go(f"/po/{draft_id}")
    with tx(conn):
        draft = pending_for(conn, user, draft_id, ("pending", "failed"))
        conn.execute("UPDATE po_drafts SET reading_with = ? WHERE id = ?", (f"{engine}:{model or ''}", draft_id))
        reg.log(conn, user, "purchase order", draft["filename"], "read again", old=draft["model"] or "offline rules",
                new=model or "offline rules", source="po")
    return read_now_or_later(request, draft_id, engine)


@router.post("/po/{draft_id}/cancel")
def po_cancel(request: Request, draft_id: int, form=Depends(form_data), conn=Depends(db), user=Depends(current_user)):
    """Stop waiting. The model may still finish its answer, but the answer is then thrown away."""
    with tx(conn):
        draft = pending_for(conn, user, draft_id, ("reading",))
        conn.execute("UPDATE po_drafts SET reading_with = '', reading_since = NULL, notice = ? WHERE id = ?",
                     (draft["notice"] if draft["result_json"] else "Reading was cancelled.", draft_id))
        reg.log(conn, user, "purchase order", draft["filename"], "reading cancelled", source="po")
    return go(f"/po/{draft_id}")


def reading_page(request, conn, user, draft):
    """Shown while an order waits or is read, and when it could not be read."""
    reading, since = draft["state"] == "reading", draft["reading_since"]
    page = render(request, "po_reading.html", conn, user, d=draft, STATES=STATES, reader=draft["reading_with"].partition(":")[2],
                  seconds=int((datetime.now() - datetime.fromisoformat(since)).total_seconds()) if since else None,
                  before=request.app.state.reading.before(draft["id"]),
                  readers=[] if reading else reader_choices(get_settings(conn)))
    if reading:
        page.headers["Refresh"] = "5"  # the browser loads the page again after 5 seconds, without any script
    return page


def review_page(request, conn, user, draft, values=None, milestones=None, errors=None, status=200):
    result = json.loads(draft["result_json"])
    where, args = reg.scope(user)
    own = conn.execute(reg.PROJECT_SQL + f" WHERE p.status IN ('planned','active','on_hold') AND {where}"
                       " ORDER BY p.project_no DESC", args).fetchall()
    changes = compare(result, json.loads(draft["confirmed_json"])) if draft["confirmed_json"] else []
    return render(request, "po_review.html", conn, user, status, d=draft, r=result, projects=own,
                  twin=orders.project_with_pdf(conn, draft["sha256"]),
                  values=values or result["values"] | {"pm_id": user["id"]}, errors=errors or {}, changes=changes,
                  milestones=result["milestones"] if milestones is None else milestones, LABELS=LABELS, DOCUMENT=DOCUMENT,
                  areas=area_choices(conn), people=pm_choices(conn), readers=reader_choices(get_settings(conn)))


@router.get("/po/{draft_id}")
def po_review(request: Request, draft_id: int, conn=Depends(db), user=Depends(current_user)):
    draft = draft_for(conn, user, draft_id)
    if draft["state"] == "reading" or not draft["result_json"]:
        return reading_page(request, conn, user, draft)
    return review_page(request, conn, user, draft)


@router.get("/po/{draft_id}/page/{number}.png")
def po_image(request: Request, draft_id: int, number: int, conn=Depends(db), user=Depends(current_user)):
    draft = draft_for(conn, user, draft_id)
    try:
        image = page_image(stored_pdf(request, draft), number)
    except PdfError as exc:
        raise NotFound from exc
    return Response(image, media_type="image/png")


@router.get("/po/{draft_id}/file.pdf")
def po_file(request: Request, draft_id: int, conn=Depends(db), user=Depends(current_user)):
    draft = draft_for(conn, user, draft_id)
    return Response(stored_pdf(request, draft), media_type="application/pdf",
                    headers={"Content-Disposition": "attachment; filename=purchase-order.pdf"})


def check_confirmation(conn, user, draft, form):
    """Check everything on the form. Returns what to save, or raises RuleError with all problems."""
    result, rows, errors = json.loads(draft["result_json"]), payment_rows(form), {}
    changes = compare(result, form)
    if show_payments(rows) != show_payments(result["milestones"]):
        changes.append(("Payment schedule", show_payments(result["milestones"]), show_payments(rows)))
    changed = {label for label, _, _ in changes}

    accepted = {}  # every tick goes into the change log with its message
    for key, message in result["warnings"].items():
        if {**LABELS, "milestones": "Payment schedule"}.get(key) in changed:
            continue
        if form.get(f"ack_{key}"):
            accepted[key] = message
        else:
            errors[f"ack_{key}"] = "Correct this, or tick the box to say that you checked it."
    if not form.get("checked"):
        errors["checked"] = "Please confirm that you compared the values with the PDF."

    po_number, client = (orders.one_line(form.get(k)) for k in ("po_number", "client"))
    target, existing, data = str(form.get("target") or ""), None, None
    if target:
        existing = reg.get_project(conn, target)
        if not existing:
            raise NotFound
        if not reg.can_access(user, existing):
            raise reg.Forbidden
        if fold(existing["client"]) != fold(client):
            message = f"This project belongs to {existing['client']}, not to {client}."
            if form.get("ack_target"):
                accepted["target"] = message
            else:
                errors["target"] = message
    try:
        data = reg.clean_project(conn, user, {"area_code": existing and existing["area_code"], **form, "status": "active"},
                                 existing=existing)
    except reg.RuleError as exc:
        errors |= exc.errors
    if twin := orders.project_with_pdf(conn, draft["sha256"]):
        errors["po_number"] = f"This order is already in the register as {twin}. It is the same PDF."
    elif problem := orders.number_problem(conn, client, po_number, existing):
        errors["po_number"] = problem

    payments, problems = [], []
    for i, row in enumerate(rows, 1):
        try:
            payments.append(reg.clean_payment(row, data["payment_days"] if data else 30))
        except reg.RuleError as exc:
            problems += [f"Payment {i}: {text}" for text in exc.errors.values()]
    if problems:
        errors["milestones"] = "\n".join(problems)
    total = sum(p["amount_cents"] for p in payments)
    if data and payments and total != data["contract_cents"]:
        message = f"The payments add up to {fmt_eur(total)}, the order value is {fmt_eur(data['contract_cents'])}."
        if form.get("ack_milestones"):
            accepted.setdefault("milestones", message)
        else:
            errors["ack_milestones"] = f"{message} Correct this, or tick the box."
    if errors:
        raise reg.RuleError(errors)
    return {"existing": existing, "data": data, "payments": payments, "changes": changes,
            "accepted": accepted.values()}


def save_confirmation(conn, user, draft, form, plan):
    """Write project, budgets, payments and log entries. Runs inside one transaction."""
    existing, data = plan["existing"], plan["data"]
    project = existing or reg.create_project(conn, user, data, source="po")
    if not existing and form.get("split"):
        split = reg.split_by_months(data["contract_cents"], data["start_date"], data["end_date"])
        reg.save_budgets(conn, user, project, [(y, c, 0) for y, c in split.items()], source="po")
    # The contract value of a new project is this order. An existing project can get the value added.
    orders.add_order(conn, user, project, {
        "number": data["po_number"], "order_date": data["po_date"], "net_cents": data["contract_cents"]},
        client=data["client"], draft_id=draft["id"], add_value=existing and form.get("add_value"), source="po")
    for item in plan["payments"]:
        reg.save_payment(conn, user, project, item, source="po")

    def note(action, **kw):
        reg.log(conn, user, "purchase order", draft["filename"], action, project_id=project["id"], source="po", **kw)
    for label, read, confirmed in plan["changes"]:
        note("corrected by hand", field=label, old=read, new=confirmed)
    for message in plan["accepted"]:
        note("warning accepted", field="Warning accepted", new=message)
    note("confirmed", new=project["project_no"])
    conn.execute("UPDATE po_drafts SET status='confirmed', project_id=?, confirmed_json=?, decided_by=?,"
                 " decided_at=? WHERE id=?",
                 (project["id"], json.dumps({k: form.get(k, "") for k in LABELS}, ensure_ascii=False),
                  user["id"], now(), draft["id"]))
    return project


@router.post("/po/{draft_id}/confirm")
def po_confirm(request: Request, draft_id: int, form=Depends(form_data), conn=Depends(db), user=Depends(current_user)):
    """The only way from a PDF into the register. It needs a person, and it needs every warning handled."""
    try:
        with tx(conn):  # the draft is read under the write lock, so nobody can decide on it at the same time
            draft = pending_for(conn, user, draft_id)
            project = save_confirmation(conn, user, draft, form, check_confirmation(conn, user, draft, form))
    except reg.RuleError as exc:
        return review_page(request, conn, user, draft, form, payment_rows(form), exc.errors, 422)
    flash(request, f"Purchase order saved to project {project['project_no']}.")
    return go(f"/projects/{project['project_no']}")


@router.post("/po/{draft_id}/reject")
def po_reject(request: Request, draft_id: int, form=Depends(form_data), conn=Depends(db), user=Depends(current_user)):
    with tx(conn):
        draft = pending_for(conn, user, draft_id, ("pending", "failed"))
        conn.execute("UPDATE po_drafts SET status='rejected', decided_by=?, decided_at=? WHERE id=?",
                     (user["id"], now(), draft_id))
        reg.log(conn, user, "purchase order", draft["filename"], "rejected", source="po")
    flash(request, "Purchase order rejected. Nothing was saved to the register.")
    return go("/po")
