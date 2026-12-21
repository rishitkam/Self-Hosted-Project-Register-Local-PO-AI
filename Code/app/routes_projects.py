"""Dashboard, projects, budgets, payments, invoices and the Excel export."""
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, Request
from fastapi.responses import Response

from . import orders
from . import register as reg
from .db import fold, tx
from .excel_io import export_workbook
from .formats import fmt_date, parse_money
from .web import (PAGE_SIZE, NotFound, admin_user, area_choices, client_names, current_user, db, flash, form_data, go,
                  language, paging, pm_choices, project_for, render)

router = APIRouter()


@router.get("/")
def dashboard(request: Request, conn=Depends(db), user=Depends(current_user)):
    where, args = reg.scope(user)
    payments = reg.list_payments(conn, user, unpaid=True)
    by_state = {s: [p for p in payments if p["state"] == s] for s in reg.PAYMENT_STATUSES}
    by_state["overdue"].sort(key=lambda p: -p["days_overdue"])
    active, volume = conn.execute(
        f"SELECT count(*), coalesce(sum(contract_cents), 0) FROM projects p WHERE status = 'active' AND {where}",
        args).fetchone()
    years = conn.execute(
        "SELECT b.year, sum(b.planned_cents) planned, sum(b.actual_cents) actual FROM budgets b"
        f" JOIN projects p ON p.id = b.project_id WHERE p.status <> 'cancelled' AND {where}"
        " GROUP BY b.year ORDER BY b.year", args).fetchall()
    drafts = conn.execute("SELECT count(*) FROM po_drafts WHERE status = 'pending' AND reading_with = ''"
                          " AND (created_by = ? OR ?)",
                          (user["id"], user["role"] == "admin")).fetchone()[0]
    return render(request, "dashboard.html", conn, user, by_state=by_state, active=active, volume=volume,
                  years=years, peak=max([max(y["planned"], y["actual"]) for y in years] or [0]) or 1, drafts=drafts,
                  total={s: sum(p["outstanding_cents"] for p in rows) for s, rows in by_state.items()})


def project_filter(request, user):
    """The filters in the address and the SQL condition for them. The list and its Excel export share this."""
    f = {k: request.query_params.get(k, "").strip() for k in ("q", "status", "area", "year", "pm")}
    if user["role"] != "admin":
        f["pm"] = ""  # only admins have this filter; a project manager sees own projects anyway
    where, args = reg.scope(user)
    if f["q"]:
        like = "%" + fold(f["q"]).replace("\\", "\\\\").replace("%", r"\%").replace("_", r"\_") + "%"
        where += (r" AND (p.project_no LIKE ? ESCAPE '\' OR fold(p.title) LIKE ? ESCAPE '\' OR fold(c.name) LIKE ? ESCAPE '\'"
                  r" OR fold(p.legacy_ref) LIKE ? ESCAPE '\' OR EXISTS (SELECT 1 FROM purchase_orders o"
                  r" WHERE o.project_id = p.id AND fold(o.number) LIKE ? ESCAPE '\'))")
        args += [like] * 5
    for key, condition in (("status", "p.status = ?"), ("area", "p.area_code = ?"), ("pm", "p.pm_id = ?"),
                           ("year", "? BETWEEN substr(p.start_date, 1, 4) AND substr(p.end_date, 1, 4)")):
        if f[key]:
            where, args = f"{where} AND {condition}", [*args, f[key]]
    return f, where, args


def filter_text(conn, f) -> str:
    """The filters in words, for the first lines of the Excel file."""
    def name(sql, value):
        row = conn.execute(sql, (value,)).fetchone()
        return row[0] if row else value
    words = {"search text": f["q"], "status": reg.STATUSES.get(f["status"], f["status"]),
             "practice area": name("SELECT code || ' ' || name FROM practice_areas WHERE code = ?", f["area"]),
             "running in": f["year"], "project manager": name("SELECT full_name FROM users WHERE id = ?", f["pm"])}
    return ", ".join(f"{label} “{value}”" for label, value in words.items() if value)


@router.get("/projects")
def project_list(request: Request, conn=Depends(db), user=Depends(current_user)):
    f, where, args = project_filter(request, user)
    total = conn.execute(f"SELECT count(*) FROM ({reg.PROJECT_SQL} WHERE {where})", args).fetchone()[0]
    shown = paging(request, total)
    rows = conn.execute(reg.PROJECT_SQL + f" WHERE {where} ORDER BY p.project_no DESC LIMIT ? OFFSET ?",
                        [*args, PAGE_SIZE, shown["first"]]).fetchall()
    span = conn.execute("SELECT min(substr(start_date,1,4)), max(substr(end_date,1,4)) FROM projects").fetchone()
    return render(request, "projects.html", conn, user, rows=rows, f=f, paging=shown,
                  overdue=reg.overdue_projects(conn), areas=area_choices(conn),
                  people=pm_choices(conn), years=range(int(span[1]), int(span[0]) - 1, -1) if span[0] else [])


def project_form(request, conn, user, values, errors=None, project=None, status=200):
    return render(request, "project_form.html", conn, user, status, values=values, errors=errors or {},
                  project=project, areas=area_choices(conn), people=pm_choices(conn), clients=client_names(conn, user))


@router.get("/projects/new")
def project_new(request: Request, conn=Depends(db), user=Depends(current_user)):
    return project_form(request, conn, user, {"status": "planned", "payment_days": 30, "pm_id": user["id"]})


@router.post("/projects/new")
def project_create(request: Request, form=Depends(form_data), conn=Depends(db), user=Depends(current_user)):
    try:
        with tx(conn):
            data = reg.clean_project(conn, user, form)
            project = reg.create_project(conn, user, data)
            orders.add_from_project(conn, user, project, data)
            if form.get("split"):
                split = reg.split_by_months(data["contract_cents"], data["start_date"], data["end_date"])
                reg.save_budgets(conn, user, project, [(y, c, 0) for y, c in split.items()])
    except reg.RuleError as exc:
        return project_form(request, conn, user, form, exc.errors, status=422)
    flash(request, f"Project {project['project_no']} created.")
    return go(f"/projects/{project['project_no']}")


def detail(request, conn, user, project, status=200, **extra):
    payments = reg.list_payments(conn, user, project_id=project["id"])
    budgets = conn.execute("SELECT * FROM budgets WHERE project_id = ? ORDER BY year", (project["id"],)).fetchall()
    log = conn.execute("SELECT * FROM audit_log WHERE project_id = ? ORDER BY id DESC LIMIT 100",
                       (project["id"],)).fetchall()
    order_rows = orders.list_orders(conn, user, project["id"])
    return render(request, "project_detail.html", conn, user, status, p=project, payments=payments, budgets=budgets,
                  log=log, orders=order_rows, orders_total=sum(o["net_cents"] or 0 for o in order_rows),
                  unknown=[o["number"] for o in order_rows if o["net_cents"] is None],
                  planned_total=sum(b["planned_cents"] for b in budgets),
                  actual_total=sum(b["actual_cents"] for b in budgets),
                  schedule_total=sum(y["amount_cents"] for y in payments), **extra)


@router.get("/projects/{project_no}")
def project_page(request: Request, project_no: str, conn=Depends(db), user=Depends(current_user)):
    return detail(request, conn, user, project_for(conn, user, project_no))


@router.get("/projects/{project_no}/edit")
def project_edit(request: Request, project_no: str, conn=Depends(db), user=Depends(current_user)):
    project = project_for(conn, user, project_no)
    return project_form(request, conn, user, dict(project), project=project)


@router.post("/projects/{project_no}/edit")
def project_save(request: Request, project_no: str, form=Depends(form_data), conn=Depends(db),
                 user=Depends(current_user)):
    project = project_for(conn, user, project_no)
    try:
        with tx(conn):
            after = reg.update_project(conn, user, project_no, form)
    except reg.RuleError as exc:
        return project_form(request, conn, user, form, exc.errors, project, 422)
    flash(request, "Project saved.")
    return go(f"/projects/{project_no}" if reg.can_access(user, after) else "/projects")


def order_form(request, conn, user, project, values, errors=None, status=200):
    return render(request, "order_form.html", conn, user, status, p=project, values=values, errors=errors or {})


@router.get("/projects/{project_no}/orders/new")
def order_new(request: Request, project_no: str, conn=Depends(db), user=Depends(current_user)):
    return order_form(request, conn, user, project_for(conn, user, project_no), {})


@router.post("/projects/{project_no}/orders/new")
def order_create(request: Request, project_no: str, form=Depends(form_data), conn=Depends(db),
                 user=Depends(current_user)):
    project = project_for(conn, user, project_no)
    try:
        with tx(conn):
            orders.add_order(conn, user, project, orders.clean_order(conn, project, form), add_value=form.get("add_value"))
    except reg.RuleError as exc:
        return order_form(request, conn, user, project, form, exc.errors, 422)
    flash(request, "Order added.")
    return go(f"/projects/{project_no}#orders")


@router.post("/orders/{order_id}/delete")
def order_delete(request: Request, order_id: int, form=Depends(form_data), conn=Depends(db),
                 user=Depends(current_user)):
    row = conn.execute("SELECT p.project_no FROM purchase_orders o JOIN projects p ON p.id = o.project_id"
                       " WHERE o.id = ?", (order_id,)).fetchone()
    if not row:
        raise NotFound
    project = project_for(conn, user, row["project_no"])
    try:
        with tx(conn):
            orders.remove_order(conn, user, project, order_id)
        flash(request, "Order removed. Contract value and payments stay as they are.")
    except reg.RuleError as exc:
        flash(request, str(exc), "error")
    return go(f"/projects/{project['project_no']}#orders")


@router.post("/projects/{project_no}/budgets")
def budgets_save(request: Request, project_no: str, form=Depends(form_data), conn=Depends(db),
                 user=Depends(current_user)):
    project = project_for(conn, user, project_no)
    entered = list(zip(form.getlist("year"), form.getlist("planned"), form.getlist("actual")))
    try:
        rows = []
        for year, planned, actual in entered:
            if not (year.strip() or parse_money(planned) or parse_money(actual)):
                continue
            if not year.strip():
                raise reg.RuleError("A budget row has an amount but no year. Enter the year, or clear the amounts.")
            cents = parse_money(planned), parse_money(actual or "0")
            if not (year.isascii() and year.strip().isdigit()) or None in cents:
                raise reg.RuleError(f"Budget row {year}: enter a year and amounts such as 48.500,00.")
            rows.append((int(year), *cents))
        with tx(conn):
            reg.save_budgets(conn, user, project, rows, version=form.get("budget_version", ""))
    except reg.RuleError as exc:
        return detail(request, conn, user, project, 422, budget_error=str(exc), entered=entered)
    flash(request, "Budget saved.")
    return go(f"/projects/{project_no}#budget")


def payment_form(request, conn, user, project, values, payment=None, errors=None, status=200):
    return render(request, "payment_form.html", conn, user, status, p=project, values=values, payment=payment,
                  errors=errors or {})


def payment_for(conn, user, payment_id):
    payment = conn.execute("SELECT y.*, p.project_no FROM payments y JOIN projects p ON p.id = y.project_id"
                           " WHERE y.id = ?", (payment_id,)).fetchone()
    if not payment:
        raise NotFound
    return payment, project_for(conn, user, payment["project_no"])


@router.get("/projects/{project_no}/payments/new")
def payment_new(request: Request, project_no: str, conn=Depends(db), user=Depends(current_user)):
    return payment_form(request, conn, user, project_for(conn, user, project_no), {})


@router.post("/projects/{project_no}/payments/new")
def payment_create(request: Request, project_no: str, form=Depends(form_data), conn=Depends(db),
                   user=Depends(current_user)):
    project = project_for(conn, user, project_no)
    try:
        with tx(conn):
            reg.save_payment(conn, user, project, reg.clean_payment(form, project["payment_days"]))
    except reg.RuleError as exc:
        return payment_form(request, conn, user, project, form, errors=exc.errors, status=422)
    flash(request, "Payment added.")
    return go(f"/projects/{project_no}#payments")


@router.get("/payments/{payment_id}")
def payment_edit(request: Request, payment_id: int, conn=Depends(db), user=Depends(current_user)):
    payment, project = payment_for(conn, user, payment_id)
    return payment_form(request, conn, user, project, dict(payment), payment)


@router.post("/payments/{payment_id}")
def payment_save(request: Request, payment_id: int, form=Depends(form_data), conn=Depends(db),
                 user=Depends(current_user)):
    payment, project = payment_for(conn, user, payment_id)
    try:
        with tx(conn):
            reg.save_payment(conn, user, project, reg.clean_payment(form, project["payment_days"]), payment_id,
                             version=form.get("version"))
    except reg.RuleError as exc:
        return payment_form(request, conn, user, project, form, payment, exc.errors, 422)
    flash(request, "Payment saved.")
    return go(f"/projects/{project['project_no']}#payments")


def back_to(form, project):
    """Where the button was pressed: the same tab and page of the invoice list, or the project."""
    if form.get("back") == "invoices":
        return "/invoices?" + urlencode({k: form.get(k, "") for k in ("state", "page")})
    return f"/projects/{project['project_no']}#payments"


@router.post("/payments/{payment_id}/paid")
def payment_paid(request: Request, payment_id: int, form=Depends(form_data), conn=Depends(db),
                 user=Depends(current_user)):
    payment, project = payment_for(conn, user, payment_id)
    page = back_to(form, project)
    try:
        with tx(conn):
            day = reg.mark_paid(conn, user, project, payment, form.get("paid_date") or reg.today())
    except reg.RuleError as exc:
        flash(request, f"Not marked as paid. {exc}", "error")
        return go(page)
    flash(request, f"Invoice {payment['invoice_no']} marked as paid on {fmt_date(day)}.")
    return go(page)


@router.post("/payments/{payment_id}/unpaid")
def payment_unpaid(request: Request, payment_id: int, form=Depends(form_data), conn=Depends(db),
                   user=Depends(admin_user)):
    payment, project = payment_for(conn, user, payment_id)
    if payment["paid_date"]:
        with tx(conn):
            reg.undo_paid(conn, user, project, payment)
        flash(request, f"Invoice {payment['invoice_no']} is no longer marked as paid, and nothing is recorded as "
                       "received. If a part has arrived, enter it in the payment.")
    return go(back_to(form, project))


@router.post("/payments/{payment_id}/cancel-invoice")
def invoice_cancel(request: Request, payment_id: int, form=Depends(form_data), conn=Depends(db),
                   user=Depends(admin_user)):
    payment, project = payment_for(conn, user, payment_id)
    try:
        with tx(conn):
            reg.cancel_invoice(conn, user, project, payment, form.get("reason"))
        flash(request, f"Invoice {payment['invoice_no']} cancelled. The payment can be invoiced again.")
    except reg.RuleError as exc:
        flash(request, str(exc), "error")
    return go(f"/projects/{project['project_no']}")


@router.post("/payments/{payment_id}/delete")
def payment_delete(request: Request, payment_id: int, form=Depends(form_data), conn=Depends(db),
                   user=Depends(current_user)):
    payment, project = payment_for(conn, user, payment_id)
    try:
        with tx(conn):
            reg.delete_payment(conn, user, project, payment_id)
        flash(request, "Payment removed.")
    except reg.RuleError as exc:
        flash(request, str(exc), "error")
    return go(f"/projects/{project['project_no']}#payments")


@router.get("/invoices")
def invoices(request: Request, state: str = "", conn=Depends(db), user=Depends(current_user)):
    rows = reg.list_payments(conn, user)
    counts = {s: sum(r["state"] == s for r in rows) for s in reg.PAYMENT_STATUSES}
    if state in counts:
        rows = [r for r in rows if r["state"] == state]
    order = list(reg.PAYMENT_STATUSES)
    rows.sort(key=lambda r: (order.index(r["state"]), r["due_date"] or r["planned_date"]))
    shown = paging(request, len(rows))
    return render(request, "invoices.html", conn, user, rows=rows[shown["first"]:shown["last"]], counts=counts,
                  state=state, paging=shown,
                  total=sum(r["amount_cents"] for r in rows),
                  outstanding=sum(r["outstanding_cents"] for r in rows if r["invoice_no"]))


@router.get("/export.xlsx")
def export(request: Request, conn=Depends(db), user=Depends(current_user)):
    f, where, args = project_filter(request, user)
    filters = filter_text(conn, f)
    data = export_workbook(conn, user, where, args, filters, language(request))
    with tx(conn):
        reg.log(conn, user, "export", "Excel", "exported", new=filters)
    return Response(data, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="project-register-{reg.today()}.xlsx"'})
