"""Admin only: Excel import, reader settings, prompt versions, users, practice areas, change log."""
import json
import re
import sqlite3
import time

from fastapi import APIRouter, Depends, Request

from . import register as reg
from .db import fold, get_settings, like_pattern, now, tx
from .excel_io import commit_import, last_imports, plan_import, store_preview, undo_import
from .extraction.engines import (ENGINES, EngineError, build_engine, check_local, check_model, installed_models,
                                 is_remote, ollama_list)
from .extraction.prompt import DEFAULT_SYSTEM, DEFAULT_USER, PLACEHOLDER
from .formats import parse_money
from .i18n import LANGUAGES, translate
from .security import MIN_PASSWORD, hash_password
from .web import (NotFound, admin_user, area_choices, db, flash, form_data, go, language, paging, read_upload,
                  render)

router = APIRouter()


# --- import -------------------------------------------------------------------

def import_start(request, conn, user, errors=None, status=200):
    return render(request, "import.html", conn, user, status, errors=errors or {}, areas=area_choices(conn),
                  imports=last_imports(conn))


@router.get("/import")
def import_page(request: Request, conn=Depends(db), user=Depends(admin_user)):
    return import_start(request, conn, user)


@router.post("/import")
def import_upload(request: Request, form=Depends(form_data), conn=Depends(db), user=Depends(admin_user)):
    try:
        filename, data = read_upload(form)
        plan = plan_import(conn, user, data, filename, str(form.get("default_area") or ""))
    except reg.RuleError as exc:
        return import_start(request, conn, user, {"file": str(exc)}, 422)
    with tx(conn):
        import_id = store_preview(conn, user, filename, plan)
    return go(f"/import/{import_id}")


@router.get("/import/{import_id}")
def import_preview(request: Request, import_id: int, conn=Depends(db), user=Depends(admin_user)):
    record = conn.execute("SELECT * FROM imports WHERE id = ?", (import_id,)).fetchone()
    if not record:
        raise NotFound
    plan = json.loads(record["plan_json"])
    counts = {s: sum(r["state"] == s for r in plan["rows"]) for s in ("ok", "warning", "skip", "error")}
    return render(request, "import_preview.html", conn, user, record=record, plan=plan, counts=counts,
                  names={r[0]: r[1] for r in conn.execute("SELECT id, full_name FROM users")},
                  payment_count=sum(len(r["payments"]) for r in plan["rows"]))


@router.post("/import/{import_id}/commit")
def import_commit(request: Request, import_id: int, form=Depends(form_data), conn=Depends(db),
                  user=Depends(admin_user)):
    try:
        with tx(conn):
            count = commit_import(conn, user, import_id)
    except reg.RuleError as exc:
        flash(request, str(exc), "error")
        return go("/import")
    flash(request, f"{count} project imported." if count == 1 else f"{count} projects imported.")
    return go("/projects")


@router.post("/import/{import_id}/undo")
def import_undo(request: Request, import_id: int, form=Depends(form_data), conn=Depends(db),
                user=Depends(admin_user)):
    try:
        with tx(conn):
            count = undo_import(conn, user, import_id)
        flash(request, f"Import undone. {count} projects were removed. Their project numbers are not given out again.")
    except reg.RuleError as exc:
        flash(request, str(exc), "error")
    return go("/import")


# --- reader settings and practice areas ---------------------------------------

def settings_page(request, conn, user, values=None, errors=None, status=200):
    saved = get_settings(conn)
    return render(request, "settings.html", conn, user, status, s=values or saved, errors=errors or {},
                  models=installed_models(saved), openai_models=installed_models(saved, "openai"),
                  areas=conn.execute("SELECT a.*, (SELECT count(*) FROM projects WHERE area_code = a.code) AS used"
                                     " FROM practice_areas a ORDER BY code").fetchall())


@router.get("/settings")
def settings_get(request: Request, conn=Depends(db), user=Depends(admin_user)):
    return settings_page(request, conn, user)


@router.post("/settings")
def settings_save(request: Request, form=Depends(form_data), conn=Depends(db), user=Depends(admin_user)):
    old = get_settings(conn)
    new = {k: str(form.get(k, "")).strip() for k in old}
    new["fallback_rules"] = "1" if form.get("fallback_rules") else "0"
    if new["language"] not in LANGUAGES:
        new["language"] = old["language"]
    errors = {}
    if new["engine"] not in ENGINES:
        errors["engine"] = "Choose a reader."
    if not new["company_name"]:
        errors["company_name"] = "Enter the name of your company."
    for key in ("ollama_url", "openai_url"):
        try:
            new[key] = check_local(new[key])
        except EngineError as exc:
            errors[key] = str(exc)
    for name in ("ollama", "openai"):
        if new["engine"] == name or new[f"{name}_model"]:
            try:
                check_model(new[f"{name}_model"], None if f"{name}_url" in errors else ollama_list(new[f"{name}_url"]))
            except EngineError as exc:
                errors[f"{name}_model"] = str(exc)
    if not re.fullmatch(r"\d{1,3}", new["timeout_s"]) or not 5 <= int(new["timeout_s"]) <= 900:
        errors["timeout_s"] = "Enter 5 to 900 seconds."
    if errors:
        return settings_page(request, conn, user, new, errors, 422)
    with tx(conn):
        for key, value in new.items():
            if value != old[key]:
                conn.execute("UPDATE settings SET value = ? WHERE key = ?", (value, key))
                reg.log(conn, user, "settings", "PO reader", "changed", field=key, old=old[key], new=value)
    installed = ollama_list(new["ollama_url"])
    if new["engine"] == "ollama" and installed is not None and is_remote(new["ollama_model"], installed) is None:
        flash(request, f"Settings saved. But the model {new['ollama_model']} is not installed in Ollama.", "error")
    else:
        flash(request, "Settings saved.")
    return go("/settings")


@router.post("/settings/test")
def settings_test(request: Request, form=Depends(form_data), conn=Depends(db), user=Depends(admin_user)):
    sample = ("Bestellnummer: TEST-1\nAuftraggeber: Beispiel GmbH\nProjekt: Verbindungstest\n"
              "Nettosumme: 1.000,00 EUR\nLeistungszeitraum: 01.01.2027 bis 31.01.2027")
    settings = get_settings(conn)
    prompt = conn.execute("SELECT * FROM prompts WHERE active = 1").fetchone()
    try:
        engine, started = build_engine(settings), time.monotonic()
        got, _ = engine.extract(sample, prompt)
        seconds = time.monotonic() - started
        number, client, net = (got[k][:60] or "nothing" for k in ("po_number", "client_name", "net_amount"))
        good = number == "TEST-1" and client == "Beispiel GmbH" and parse_money(net) == 100000
        verdict = ("All three are correct." if good else
                   "Correct would be TEST-1, Beispiel GmbH and 1.000,00 EUR. Try another model or prompt.")
        flash(request, f"{engine.model or 'Offline rules'}: answer after {seconds:.1f} seconds. Read: order number"
              f" {number}, client {client}, net amount {net}. {verdict}", "ok" if good else "error")
    except EngineError as exc:
        flash(request, str(exc), "error")
    return go("/settings")


@router.post("/areas")
def area_save(request: Request, form=Depends(form_data), conn=Depends(db), user=Depends(admin_user)):
    code, name = str(form.get("code", "")).strip(), " ".join(str(form.get("name", "")).split())[:80]
    active = 1 if form.get("active") else 0
    if not re.fullmatch(r"[0-9]{2}", code) or not name:
        return settings_page(request, conn, user, errors={"area": "Enter a two-digit code and a name."}, status=422)
    with tx(conn):
        old = conn.execute("SELECT * FROM practice_areas WHERE code = ?", (code,)).fetchone()
        if old and form.get("new"):
            return settings_page(request, conn, user, errors={"area": f"Code {code} already exists."}, status=422)
        conn.execute("INSERT INTO practice_areas VALUES (?,?,?) ON CONFLICT (code) DO UPDATE"
                     " SET name = excluded.name, active = excluded.active", (code, name, active))
        if old:
            reg.log_changes(conn, user, "practice area", code, old, {"name": name, "active": active},
                            {"name": ("Name", str), "active": ("Active", lambda v: "yes" if v else "no")})
        else:
            reg.log(conn, user, "practice area", code, "created", new=name)
    flash(request, f"Practice area {code} saved.")
    return go("/settings#areas")


# --- prompt versions ----------------------------------------------------------

def prompt_page(request, conn, user, values=None, errors=None, status=200):
    versions = conn.execute("SELECT * FROM prompts ORDER BY version DESC").fetchall()
    shown = request.query_params.get("version", "")
    current = next((v for v in versions if str(v["version"]) == shown), None) or next(v for v in versions if v["active"])
    return render(request, "prompt.html", conn, user, status, versions=versions, current=current,
                  values=values or current, errors=errors or {}, placeholder=PLACEHOLDER,
                  default={"system_text": DEFAULT_SYSTEM, "user_text": DEFAULT_USER})


@router.get("/prompt")
def prompt_get(request: Request, conn=Depends(db), user=Depends(admin_user)):
    return prompt_page(request, conn, user)


def activate(conn, version):
    conn.execute("UPDATE prompts SET active = (version = ?)", (version,))


@router.post("/prompt")
def prompt_save(request: Request, form=Depends(form_data), conn=Depends(db), user=Depends(admin_user)):
    system, text = (str(form.get(k, "")).replace("\r\n", "\n").strip() for k in ("system_text", "user_text"))
    note, errors = str(form.get("note", "")).strip()[:200], {}
    if not system or len(system) > 8000:
        errors["system_text"] = "Enter instructions with at most 8000 characters."
    if text.count(PLACEHOLDER) != 1 or len(text) > 8000:
        errors["user_text"] = f"The text must contain {PLACEHOLDER} exactly once and have at most 8000 characters."
    if errors:
        return prompt_page(request, conn, user, form, errors, 422)
    with tx(conn):
        old = conn.execute("SELECT version FROM prompts WHERE active = 1").fetchone()[0]
        version = conn.execute(
            "INSERT INTO prompts (system_text, user_text, note, created_by, created_at) VALUES (?,?,?,?,?)",
            (system, text, note, user["full_name"], now())).lastrowid
        activate(conn, version)
        reg.log(conn, user, "prompt", "PO reader", "new version", field="Active version", old=old, new=version)
    flash(request, f"Prompt version {version} saved and in use.")
    return go("/prompt")


@router.post("/prompt/{version}/activate")
def prompt_activate(request: Request, version: int, form=Depends(form_data), conn=Depends(db),
                    user=Depends(admin_user)):
    if not conn.execute("SELECT 1 FROM prompts WHERE version = ?", (version,)).fetchone():
        raise NotFound
    with tx(conn):
        old = conn.execute("SELECT version FROM prompts WHERE active = 1").fetchone()[0]
        activate(conn, version)
        reg.log(conn, user, "prompt", "PO reader", "changed", field="Active version", old=old, new=version)
    flash(request, f"Prompt version {version} is in use.")
    return go("/prompt")


# --- users --------------------------------------------------------------------

def users_page(request, conn, user, errors=None, values=None, status=200):
    rows = conn.execute("SELECT u.*, (SELECT count(*) FROM projects WHERE pm_id = u.id) AS projects"
                        " FROM users u ORDER BY u.active DESC, u.full_name").fetchall()
    return render(request, "users.html", conn, user, status, rows=rows, errors=errors or {}, values=values or {},
                  min_length=MIN_PASSWORD)


@router.get("/users")
def users_get(request: Request, conn=Depends(db), user=Depends(admin_user)):
    return users_page(request, conn, user)


@router.post("/users")
def user_create(request: Request, form=Depends(form_data), conn=Depends(db), user=Depends(admin_user)):
    name, full = str(form.get("username", "")).strip(), " ".join(str(form.get("full_name", "")).split())[:100]
    role, password, errors = form.get("role"), str(form.get("password", "")), {}
    if not re.fullmatch(r"[A-Za-z0-9._-]{2,40}", name):
        errors["username"] = "Use 2 to 40 letters, digits, dots or dashes."
    if not full:
        errors["full_name"] = "Full name is required."
    if role not in ("admin", "pm"):
        errors["role"] = "Choose a role."
    if len(password) < MIN_PASSWORD:
        errors["password"] = f"Use at least {MIN_PASSWORD} characters."
    if not errors:
        try:
            with tx(conn):
                conn.execute("INSERT INTO users (username, full_name, role, password_hash, must_change) VALUES (?,?,?,?,1)",
                             (name, full, role, hash_password(password)))
                reg.log(conn, user, "user", name, "created", new=role)
        except sqlite3.IntegrityError:
            errors["username"] = "This username is already used."
    if errors:
        return users_page(request, conn, user, errors, form, 422)
    flash(request, f"User {name} created.")
    return go("/users")


@router.post("/users/{user_id}")
def user_save(request: Request, user_id: int, form=Depends(form_data), conn=Depends(db), user=Depends(admin_user)):
    role, active = form.get("role"), 1 if form.get("active") else 0
    password = str(form.get("password", ""))
    if role not in ("admin", "pm") or (password and len(password) < MIN_PASSWORD):
        return users_page(request, conn, user, {"list": f"A new password needs at least {MIN_PASSWORD} characters."},
                          status=422)
    with tx(conn):
        old = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        if not old:
            raise NotFound
        others = conn.execute("SELECT count(*) FROM users WHERE role='admin' AND active=1 AND id<>?",
                              (user_id,)).fetchone()[0]
        if not others and (role != "admin" or not active):
            return users_page(request, conn, user, {"list": "At least one active admin must remain."}, status=422)
        # A new session_version signs the person out everywhere, so a lost right ends at once.
        conn.execute("UPDATE users SET role=?, active=?, session_version=session_version+1 WHERE id=?",
                     (role, active, user_id))
        if password:  # somebody else's new password has to be changed at the next sign-in, my own one not
            conn.execute("UPDATE users SET password_hash=?, must_change=? WHERE id=?",
                         (hash_password(password), user_id != user["id"], user_id))
        reg.log_changes(conn, user, "user", old["username"], old, {"role": role, "active": active},
                        {"role": ("Role", str), "active": ("Active", lambda v: "yes" if v else "no")})
        if password:
            reg.log(conn, user, "user", old["username"], "changed", field="Password", new="(not shown)")
    if user_id == user["id"]:
        request.session["sv"] = old["session_version"] + 1
    flash(request, f"User {old['username']} saved.")
    return go("/users")


# --- change log ---------------------------------------------------------------

@router.get("/log")
def change_log(request: Request, conn=Depends(db), user=Depends(admin_user)):
    f = {k: request.query_params.get(k, "").strip() for k in ("q", "who", "entity")}
    where, args = "1=1", []
    if f["q"]:
        # Field names are stored in English, but people search for the name that they see.
        fields = [r[0] for r in conn.execute("SELECT DISTINCT field FROM audit_log")
                  if fold(f["q"]) in fold(translate(r[0], language(request)))]
        where += (r" AND (fold(entity_ref) LIKE ? ESCAPE '\' OR fold(old_value) LIKE ? ESCAPE '\'"
                  r" OR fold(new_value) LIKE ? ESCAPE '\'"
                  f" OR field IN ({', '.join('?' * len(fields))}))")
        args += [like_pattern(f["q"])] * 3 + fields
    if f["who"]:
        where, args = where + " AND username = ?", [*args, f["who"]]
    if f["entity"]:
        where, args = where + " AND entity = ?", [*args, f["entity"]]
    total = conn.execute(f"SELECT count(*) FROM audit_log WHERE {where}", args).fetchone()[0]
    shown = paging(request, total, 100)
    rows = conn.execute(f"SELECT * FROM audit_log WHERE {where} ORDER BY id DESC LIMIT 100 OFFSET ?",
                        [*args, shown["first"]]).fetchall()
    return render(request, "log.html", conn, user, rows=rows, f=f, paging=shown,
                  names=[r[0] for r in conn.execute("SELECT DISTINCT username FROM audit_log ORDER BY 1")],
                  entities=[r[0] for r in conn.execute("SELECT DISTINCT entity FROM audit_log ORDER BY 1")])
