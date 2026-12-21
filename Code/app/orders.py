"""Purchase orders of a project: the first order, call-offs and amendments.

Each order is one row, so it can be seen how the contract value came about. An order is
identified by its client and its number. Two clients may use the same number.
"""
from . import register as reg
from .db import now
from .formats import clean_text, fmt_eur, parse_date, parse_money, split_numbers


def one_line(value) -> str:
    return " ".join(clean_text(value).split())


def list_orders(conn, user, project_id=None):
    """Orders this user may see, of all projects or of one."""
    where, args = reg.scope(user)
    if project_id is not None:
        where, args = where + " AND p.id = ?", [*args, project_id]
    return conn.execute(
        "SELECT o.*, p.project_no, p.title, c.name AS client, d.filename FROM purchase_orders o"
        " JOIN projects p ON p.id = o.project_id JOIN clients c ON c.id = o.client_id"
        f" LEFT JOIN po_drafts d ON d.id = o.draft_id WHERE {where} ORDER BY p.project_no, o.order_date, o.id",
        args).fetchall()


def project_with_pdf(conn, sha256):
    """Number of the project that already holds an order from exactly this PDF, or None."""
    row = conn.execute("SELECT p.project_no FROM purchase_orders o JOIN projects p ON p.id = o.project_id"
                       " JOIN po_drafts d ON d.id = o.draft_id WHERE d.sha256 = ?", (sha256,)).fetchone()
    return row and row[0]


def number_problem(conn, client, number, project=None):
    """Why this order number cannot be saved, in words for the user, or None if it is fine.

    The message names the project even if it belongs to another project manager. Otherwise the two could not
    clear up who has the order. The number says only year and practice area, and the project itself stays closed.
    """
    if not number:
        return "Enter the order number. If the order has none, write for example “Letter of 14.01.2027”."
    if len(number) > 100:
        return "The order number may have at most 100 characters."
    found = conn.execute(
        "SELECT p.project_no FROM purchase_orders o JOIN projects p ON p.id = o.project_id"
        " WHERE (o.client_id = (SELECT id FROM clients WHERE fold(name) = fold(?)) OR o.project_id = ?)"
        " AND fold(o.number) = fold(?)", (client, project and project["id"], number)).fetchone()
    return found and (f"This order is already in the register as {found[0]}. "
                      f"An amendment needs a number of its own, for example “{number} / 1”.")


def clean_order(conn, project, form) -> dict:
    """Check an order that was entered by hand. Returns clean values, or raises RuleError."""
    errors = {}
    data = {"number": one_line(form.get("po_number")), "order_date": parse_date(form.get("po_date")),
            "net_cents": parse_money(form.get("value"))}
    if problem := number_problem(conn, project["client"], data["number"], project):
        errors["po_number"] = problem
    elif len(split_numbers(data["number"])) > 1:  # as one row, a later 'A-1' would not be found as a duplicate
        errors["po_number"] = "Enter one order number only. Add the other orders one by one."
    if form.get("po_date") and not (data["order_date"] and "2000" <= data["order_date"][:4] <= "2099"):
        errors["po_date"] = "Order date is not a valid date."
    if data["net_cents"] is None:
        errors["value"] = "Net value is missing or not an amount, for example 12.000,00."
    if errors:
        raise reg.RuleError(errors)
    return data


def add_order(conn, user, project, data, *, client=None, draft_id=None, add_value=False, source="web"):
    """Add one order. With add_value its net value is added to the contract value, and both are logged."""
    client = client or project["client"]
    if problem := number_problem(conn, client, data["number"], project):
        raise reg.RuleError({"po_number": problem})
    conn.execute("INSERT INTO purchase_orders (project_id, client_id, number, order_date, net_cents, draft_id, created_at)"
                 " VALUES (?,?,?,?,?,?,?)", (project["id"], reg.client_id(conn, client), data["number"],
                                             data["order_date"], data["net_cents"], draft_id, now()))
    kw = {"project_id": project["id"], "source": source}
    reg.log(conn, user, "purchase order", data["number"], "added", new=fmt_eur(data["net_cents"]) or "value not known", **kw)
    if add_value:
        total = conn.execute("UPDATE projects SET contract_cents = contract_cents + ?, version = version + 1"
                             " WHERE id = ? RETURNING contract_cents", (data["net_cents"], project["id"])).fetchone()[0]
        reg.log(conn, user, "project", project["project_no"], "changed", field=reg.PROJECT_FIELDS["contract_cents"][0],
                old=fmt_eur(total - data["net_cents"]), new=fmt_eur(total), **kw)


def add_from_project(conn, user, project, data, *, source="web"):
    """Orders given together with a new project, in the form or in an Excel list ('A-1, A-2').

    A single order is the whole contract. With several, the value of each one is not known.
    """
    numbers = split_numbers(data["po_number"])
    for number in numbers:
        add_order(conn, user, project, {"number": number, "order_date": data["po_date"],
                                        "net_cents": data["contract_cents"] if len(numbers) == 1 else None}, source=source)


def remove_order(conn, user, project, order_id):
    """Remove an order that was entered by mistake. The contract value is not changed."""
    order = conn.execute("SELECT * FROM purchase_orders WHERE id = ?", (order_id,)).fetchone()
    if not order:
        raise reg.Conflict
    if order["draft_id"] and user["role"] != "admin":
        raise reg.RuleError("This order comes from a confirmed PDF. Only an admin can remove it.")
    conn.execute("DELETE FROM purchase_orders WHERE id = ?", (order_id,))
    reg.log(conn, user, "purchase order", order["number"], "removed", old=fmt_eur(order["net_cents"]),
            project_id=project["id"])
