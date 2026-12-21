"""Shared web parts: database per request, login check, form tokens, page rendering."""
import secrets
from pathlib import Path

from fastapi import Depends, Request
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates

from . import register as reg
from .db import connect, get_settings
from .extraction.engines import ENGINES
from .formats import fmt_amount, fmt_date, fmt_eur
from .i18n import LANGUAGES, translate

HERE = Path(__file__).parent
MAX_UPLOAD = 10 * 1024 * 1024
PAGE_SIZE = 50  # rows per page in long lists

templates = Jinja2Templates(directory=HERE / "templates")
templates.env.filters |= {"eur": fmt_eur, "amount": fmt_amount, "day": fmt_date}
templates.env.globals |= {"STATUSES": reg.STATUSES, "PAYMENT_STATUSES": reg.PAYMENT_STATUSES, "ENGINES": ENGINES,
                          "LANGUAGES": LANGUAGES}


class NeedLogin(Exception):
    pass


class NeedPassword(Exception):
    pass


class BadToken(Exception):
    pass


class NotFound(Exception):
    pass


def db(request: Request):
    conn = connect(request.app.state.db_path)
    try:
        yield conn
    finally:
        conn.close()


def current_user(request: Request, conn=Depends(db)):
    user = conn.execute("SELECT * FROM users WHERE id = ? AND active = 1", (request.session.get("uid"),)).fetchone()
    if not user or user["session_version"] != request.session.get("sv"):
        raise NeedLogin
    # Two people know a password that an admin has set. Nothing else opens until the user has chosen an own one.
    if user["must_change"] and request.url.path not in ("/password", "/logout"):
        raise NeedPassword
    return user


def admin_user(user=Depends(current_user)):
    if user["role"] != "admin":
        raise reg.Forbidden
    return user


def language(request) -> str:
    """The language of this visitor. The first page of a new session takes the default from the settings."""
    if request.session.get("lang") not in LANGUAGES:
        conn = connect(request.app.state.db_path)
        request.session["lang"] = get_settings(conn)["language"]
        conn.close()
    return request.session["lang"]


def new_session(request, **values):
    """Forget the old session at sign-in and sign-out. Only the language stays."""
    lang = language(request)
    request.session.clear()
    request.session.update(values, lang=lang)


def csrf_token(request: Request) -> str:
    return request.session.setdefault("csrf", secrets.token_urlsafe(24))


async def form_data(request: Request):
    """The submitted form. Refused unless it carries the token from one of our own pages."""
    form = await request.form()
    sent, known = str(form.get("csrf", "")), request.session.get("csrf", "")
    if not known or not secrets.compare_digest(sent.encode(), known.encode()):
        raise BadToken
    return form


def flash(request, message, kind="ok"):
    request.session["flash"] = [kind, message]


def go(url):
    return RedirectResponse(url, status_code=303)


def render(request, name, conn=None, user=None, status=200, **context):
    """Build a page. In the templates, _('Projects') gives the text in the language of the visitor."""
    lang = language(request)
    if user is not None:
        context["overdue_count"] = reg.overdue_count(conn, user)
    context |= {"user": user, "csrf": csrf_token(request), "flash": request.session.pop("flash", None),
                "demo": request.app.state.demo, "path": request.url.path, "today": reg.today(),
                "lang": lang, "_": lambda text: translate(text, lang),
                "here": request.url.path + ("?" + request.url.query if request.url.query else "")}
    context.setdefault("errors", {})
    return templates.TemplateResponse(request, name, context, status_code=status)


def paging(request, total, size=PAGE_SIZE):
    """Which part of a long list to show. A wrong page number becomes the nearest page that exists."""
    pages = max(1, -(-total // size))  # rounded up
    asked = request.query_params.get("page", "")[:9]
    page = min(max(int(asked) if asked.isdecimal() else 1, 1), pages)
    return {"page": page, "pages": pages, "total": total, "first": (page - 1) * size, "last": page * size}


def project_for(conn, user, project_no):
    """Load a project and check that this user may see it."""
    project = reg.get_project(conn, project_no)
    if not project:
        raise NotFound
    if not reg.can_access(user, project):
        raise reg.Forbidden
    return project


def read_upload(form, name="file"):
    upload = form.get(name)
    if not getattr(upload, "filename", None):
        raise reg.RuleError("Choose a file first.")
    data = upload.file.read(MAX_UPLOAD + 1)
    if len(data) > MAX_UPLOAD:
        raise reg.RuleError("The file is larger than 10 MB.")
    return Path(upload.filename.replace("\\", "/")).name[:150], data


def pm_choices(conn):
    return conn.execute("SELECT id, full_name, role FROM users WHERE active = 1 ORDER BY full_name").fetchall()


def area_choices(conn):
    return conn.execute("SELECT * FROM practice_areas WHERE active = 1 ORDER BY code").fetchall()


def client_names(conn, user):
    where, args = reg.scope(user)
    return [r[0] for r in conn.execute("SELECT DISTINCT c.name FROM clients c JOIN projects p ON p.client_id = c.id"
                                       f" WHERE {where} ORDER BY c.name", args)]
