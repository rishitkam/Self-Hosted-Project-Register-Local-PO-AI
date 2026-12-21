"""Start and look after the register.

    python manage.py serve [--host 0.0.0.0] [--port 8000]
    python manage.py create-admin      first admin for a real installation
    python manage.py demo              fill an empty register with synthetic data
    python manage.py cleanup [--days 90]  delete rejected orders and old import previews
    python manage.py backup [folder]   safe copy while the app is running
"""
import argparse
import getpass
import os
import shutil
import logging
import sqlite3
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent
os.umask(0o077)  # new files can be read only by the account that runs the app
DATA = Path(os.environ.get("REGISTER_DATA", ROOT / "data"))

from app import orders  # noqa: E402
from app import register as reg  # noqa: E402
from app.db import connect, init_db, tx  # noqa: E402
from app.security import MIN_PASSWORD, hash_password  # noqa: E402

DEMO_USERS = [("admin", "Anna Beispiel", "admin", "Demo-Admin-2026"),
              ("ben", "Ben Muster", "pm", "Demo-Ben-2026"),
              ("clara", "Clara Probe", "pm", "Demo-Clara-2026"),
              ("david", "David Beispiel", "pm", "Demo-David-2026")]


def add_user(conn, name, full, role, password):
    conn.execute("INSERT INTO users (username, full_name, role, password_hash) VALUES (?,?,?,?)",
                 (name, full, role, hash_password(password)))
    reg.log(conn, reg.SYSTEM_USER, "user", name, "created", new=role)


def open_db():
    DATA.mkdir(parents=True, exist_ok=True)
    init_db(DATA / "register.db")
    return connect(DATA / "register.db")


def create_admin(_):
    conn = open_db()
    name = input("Username: ").strip()
    full = input("Full name: ").strip()
    password = getpass.getpass(f"Password (at least {MIN_PASSWORD} characters): ")
    if not name or not full or len(password) < MIN_PASSWORD:
        sys.exit("Not created: a value is missing or the password is too short.")
    with tx(conn):
        add_user(conn, name, full, "admin", password)
    print("Admin created.")


def demo(_):
    from app.excel_io import commit_import, plan_import, store_preview
    conn = open_db()
    if conn.execute("SELECT 1 FROM users").fetchone():
        sys.exit(f"{DATA} already contains data. Set REGISTER_DATA to an empty folder for a demo.")
    (DATA / "DEMO").touch()
    with tx(conn):
        for user in DEMO_USERS:
            add_user(conn, *user)
    admin = conn.execute("SELECT * FROM users WHERE username = 'admin'").fetchone()
    plan = plan_import(conn, admin, (ROOT / "samples" / "legacy_projects.xlsx").read_bytes())
    with tx(conn):
        count = commit_import(conn, admin, store_preview(conn, admin, "legacy_projects.xlsx", plan))

    # The first prompt of the project as version 1, so that the demo can show going back.
    from app.extraction.prompt import FIRST_SYSTEM, FIRST_USER
    with tx(conn):
        conn.execute("INSERT INTO prompts (system_text, user_text, note, active, created_by, created_at)"
                     " SELECT system_text, user_text, 'Own company named, no label in the number, no invented payments',"
                     " 0, created_by, created_at FROM prompts WHERE version = 1")
        conn.execute("UPDATE prompts SET system_text = ?, user_text = ?, note = 'First version', active = 0"
                     " WHERE version = 1", (FIRST_SYSTEM, FIRST_USER))
        conn.execute("UPDATE prompts SET active = 1 WHERE version = 2")

    # Two current projects with dates relative to today, so the alerts always have something to show.
    def day(offset):
        return (date.today() + timedelta(days=offset)).isoformat()
    pm = {r["username"]: r for r in conn.execute("SELECT * FROM users")}
    current = [
        ("ben", "Digitales Vertragsarchiv", "Klinikum Musterstadt gGmbH", "02", "96.000,00", -200, 400, [
            ("Konzept abgenommen", "28.000,00", -75, "RE-2001", -70, -40, None),
            ("Pilotbetrieb", "34.000,00", -3, None, None, None, None),
            ("Abnahme", "34.000,00", 380, None, None, None, None)]),
        ("clara", "Wärmekonzept Schulzentrum", "Gemeinde Probedorf", "03", "61.500,00", -120, 240, [
            ("Bestandsanalyse", "21.500,00", -42, "RE-2002", -40, -10, None),
            ("Variantenvergleich", "20.000,00", -12, "RE-2003", -10, 20, "8.000,00"),
            ("Abschlussbericht", "20.000,00", 230, None, None, None, None)])]
    for who, title, client, area, value, start, end, rows in current:
        with tx(conn):
            data = reg.clean_project(conn, pm[who], {
                "title": title, "client": client, "area_code": area, "contract": value, "status": "active",
                "start_date": day(start), "end_date": day(end), "payment_days": "30"})
            project = reg.create_project(conn, pm[who], data)
            split = reg.split_by_months(data["contract_cents"], data["start_date"], data["end_date"])
            # Costs so far: 90 % of the budget for the time that has passed since the start.
            spent = reg.split_by_months(data["contract_cents"] * -start * 9 // ((end - start) * 10),
                                        data["start_date"], day(0))
            reg.save_budgets(conn, pm[who], project, [(y, c, spent.get(y, 0)) for y, c in split.items()])
            for text, amount, planned, number, issued, due, received in rows:
                reg.save_payment(conn, pm[who], project, reg.clean_payment({
                    "description": text, "amount": amount, "planned_date": day(planned), "invoice_no": number,
                    "invoice_date": issued and day(issued), "due_date": due and day(due), "received": received}, 30))
    # A first order and a call-off, so one project shows how its contract value came about.
    archive = reg.get_project(conn, conn.execute(
        "SELECT project_no FROM projects WHERE title = 'Digitales Vertragsarchiv'").fetchone()[0])
    with tx(conn):
        for number, offset, value in (("KM-2026-114", -205, "62.000,00"), ("KM-2026-139", -60, "34.000,00")):
            orders.add_order(conn, pm["ben"], archive, orders.clean_order(conn, archive, {
                "po_number": number, "po_date": day(offset), "value": value}))
    print(f"Demo data ready: {count + len(current)} projects. Sign in as:")
    for name, _, role, password in DEMO_USERS:
        print(f"  {name:8} {password:18} {role}")


def backup(args):
    if not (DATA / "register.db").exists():
        sys.exit(f"There is no register in {DATA}. Nothing was backed up.")
    folder = Path(args.folder)
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"register-{datetime.now():%Y%m%d-%H%M%S}.db"
    source, copy = connect(DATA / "register.db"), sqlite3.connect(target)
    with copy:
        source.backup(copy)
    state = copy.execute("PRAGMA integrity_check").fetchone()[0]
    copy.close()
    if state != "ok":
        sys.exit(f"{target} is damaged: {state}")
    # The PDFs are named after their content and never change, so only new ones are copied.
    (folder / "uploads").mkdir(exist_ok=True)
    new = [p for p in (DATA / "uploads").glob("*.pdf") if not (folder / "uploads" / p.name).exists()]
    for path in new:
        shutil.copy2(path, folder / "uploads")
    print(f"{target}: {state}. New PDFs copied: {len(new)}.")


def cleanup(args):
    """Delete what nobody needs any more: rejected orders with their PDFs, and old import records.

    An import whose record is gone can no longer be undone."""
    conn = open_db()
    limit = (datetime.now() - timedelta(days=args.days)).isoformat(sep=" ", timespec="seconds")
    with tx(conn):
        drafts = conn.execute("DELETE FROM po_drafts WHERE status = 'rejected' AND decided_at < ?", (limit,)).rowcount
        imports = conn.execute("DELETE FROM imports WHERE created_at < ?", (limit,)).rowcount
        reg.log(conn, reg.SYSTEM_USER, "cleanup", f"older than {args.days} days", "deleted",
                new=f"{drafts} rejected orders, {imports} import records")
    used = {r[0] for r in conn.execute("SELECT sha256 FROM po_drafts")}
    unused = [p for p in (DATA / "uploads").glob("*.pdf") if p.stem not in used]
    for path in unused:
        path.unlink()
    print(f"Deleted: {drafts} rejected orders, {imports} import records, {len(unused)} PDFs.")


def serve(args):
    import uvicorn
    if args.host not in ("127.0.0.1", "localhost") and (DATA / "DEMO").exists() and not args.allow_demo:
        sys.exit("These are demo data with published passwords. Add --allow-demo to open them to the network anyway.")
    DATA.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(filename=DATA / "app.log", level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)

    if args.host not in ("127.0.0.1", "localhost") and os.environ.get("REGISTER_HTTPS") != "1":
        warning = ("Opened to the network without HTTPS: passwords and project data can be read on the way."
                   " Put a reverse proxy with HTTPS in front and set REGISTER_HTTPS=1.")
        print("WARNING:", warning)
        logging.getLogger("register").warning(warning)

    from app.main import create_app
    print(f"Project Register: http://{args.host}:{args.port}   (stop with Ctrl+C, log in {DATA / 'app.log'})")
    uvicorn.run(create_app(DATA), host=args.host, port=args.port, server_header=False, log_config=None)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(required=True)
    p = commands.add_parser("serve")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8000)
    p.add_argument("--allow-demo", action="store_true")
    p.set_defaults(run=serve)
    p = commands.add_parser("cleanup")
    p.add_argument("--days", type=int, default=90)
    p.set_defaults(run=cleanup)
    commands.add_parser("create-admin").set_defaults(run=create_admin)
    commands.add_parser("demo").set_defaults(run=demo)
    p = commands.add_parser("backup")
    p.add_argument("folder", nargs="?", default=str(ROOT / "backups"))
    p.set_defaults(run=backup)
    args = parser.parse_args()
    args.run(args)
