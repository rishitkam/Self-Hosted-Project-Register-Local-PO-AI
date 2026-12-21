"""Application factory, security headers, error pages and login."""
import logging
import os
import re
from pathlib import Path

from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException
from starlette.middleware.sessions import SessionMiddleware

from . import register as reg
from . import routes_admin, routes_po, routes_projects
from .db import init_db, tx
from .i18n import LANGUAGES, translate
from .reading import ReadingQueue
from .security import DUMMY_HASH, MIN_PASSWORD, LoginThrottle, check_password, hash_password, load_secret
from .web import (HERE, MAX_UPLOAD, BadToken, NeedLogin, NeedPassword, NotFound, current_user, db, flash, form_data, go,
                  new_session, render)

log = logging.getLogger("register")

HEADERS = {
    "Content-Security-Policy": "default-src 'self'; object-src 'none'; base-uri 'none'; form-action 'self';"
                               " frame-ancestors 'none'",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "same-origin",
}


def create_app(data_dir=None) -> FastAPI:
    data = Path(data_dir or os.environ.get("REGISTER_DATA", HERE.parent / "data"))
    (data / "uploads").mkdir(parents=True, exist_ok=True)
    app = FastAPI(title="Project Register", docs_url=None, redoc_url=None, openapi_url=None)
    app.state.db_path = data / "register.db"
    app.state.uploads = data / "uploads"
    app.state.demo = (data / "DEMO").exists()
    app.state.throttle = LoginThrottle()
    init_db(app.state.db_path)
    app.state.reading = ReadingQueue(app.state.db_path, app.state.uploads)

    app.add_middleware(SessionMiddleware, secret_key=load_secret(data), session_cookie="register", max_age=10 * 3600,
                       same_site="strict", https_only=os.environ.get("REGISTER_HTTPS") == "1")

    @app.middleware("http")
    async def guard(request: Request, call_next):
        if request.method == "POST":
            length = request.headers.get("content-length", "")
            if not length.isdigit():
                return PlainTextResponse("Length required", 411)
            if int(length) > MAX_UPLOAD + 100_000:
                # The language of the visitor is not known yet at this point, so the answer is in both.
                text = "The file is larger than 10 MB."
                return PlainTextResponse(f"{text}\n{translate(text, 'de')}", 413)
        response = await call_next(request)
        for name, value in HEADERS.items():
            response.headers[name] = value
        # Pages with data are never kept by the browser. Style and script are, but it asks each time whether they changed.
        static = request.url.path.startswith("/static")
        response.headers.setdefault("Cache-Control", "no-cache" if static else "no-store")
        return response

    def problem(code, title, message):
        async def handler(request, exc):
            return render(request, "error.html", status=code, title=title, message=message)
        return handler

    @app.exception_handler(NeedLogin)
    async def to_login(request, exc):
        return go("/login")

    @app.exception_handler(NeedPassword)
    async def to_password(request, exc):
        flash(request, "Your password was set by an admin. Please choose your own one first.", "error")
        return go("/password")

    app.add_exception_handler(reg.Forbidden, problem(
        403, "No access", "This page or project belongs to someone else. Ask an admin if you need access."))
    app.add_exception_handler(NotFound, problem(404, "Not found", "This entry does not exist."))
    app.add_exception_handler(BadToken, problem(
        400, "Form expired", "Your session has changed since this form was opened. Go back, reload the page and try again."))
    app.add_exception_handler(reg.Conflict, problem(
        409, "Changed by someone else",
        "Another person saved this entry after you opened it. Nothing was overwritten. Reload it and enter your change again."))

    @app.exception_handler(HTTPException)
    async def http_error(request, exc):
        return render(request, "error.html", status=exc.status_code, title="Not found" if exc.status_code == 404
                      else "Request not possible", message="This page does not exist or cannot be opened this way.")

    @app.exception_handler(RequestValidationError)
    async def bad_address(request, exc):
        return render(request, "error.html", status=404, title="Not found", message="This entry does not exist.")

    @app.exception_handler(OverflowError)
    async def number_too_large(request, exc):
        return render(request, "error.html", status=404, title="Not found", message="This entry does not exist.")

    @app.exception_handler(Exception)
    async def unexpected(request, exc):  # the traceback goes to the log file, not to the user
        lang = request.scope.get("session", {}).get("lang", "en")
        error, title, message, link = (translate(text, lang) for text in (
            "Error", "Something went wrong", "Your last change was not saved. The error is in the log file of the server.",
            "Go to the overview"))
        return HTMLResponse(f"<!doctype html><html lang={lang}><title>{error}</title><link rel=stylesheet "
                            f"href=/static/app.css><main><h1>{title}</h1><p>{message}</p><p><a href='/'>{link}</a></p></main>", 500)

    app.mount("/static", StaticFiles(directory=HERE / "static"), name="static")
    for module in (routes_projects, routes_po, routes_admin):
        app.include_router(module.router)

    @app.get("/healthz")
    def health(conn=Depends(db)):
        conn.execute("SELECT 1 FROM users").fetchone()
        return {"status": "ok"}

    @app.post("/language")
    def switch_language(request: Request, form=Depends(form_data)):
        if form.get("lang") in LANGUAGES:
            request.session["lang"] = form["lang"]
        # Back to the same page. Only an address on this server is accepted: one slash, then no second one,
        # because //example.org would lead to another website.
        here = str(form.get("back", ""))
        return go(here if re.fullmatch(r"/(?!/)[\w.~*%/?&=+-]*", here, re.ASCII) else "/")

    @app.get("/login")
    def login_page(request: Request, conn=Depends(db)):
        return render(request, "login.html", empty=not conn.execute("SELECT 1 FROM users").fetchone())

    @app.post("/login")
    def login(request: Request, form=Depends(form_data), conn=Depends(db)):
        name, throttle = str(form.get("username", "")).strip()[:100], app.state.throttle
        computer = request.client.host if request.client else ""
        if not throttle.allow(name, computer):
            log.warning("Login blocked for %r from %s", name, computer)
            return render(request, "login.html", status=429, username=name,
                          errors={"form": "Too many failed attempts. Try again in five minutes."})
        user = conn.execute("SELECT * FROM users WHERE username = ?", (name,)).fetchone()
        correct = check_password(str(form.get("password", "")), user["password_hash"] if user else DUMMY_HASH)
        if not (user and correct and user["active"]):
            log.warning("Login failed for %r from %s", name, computer)
            return render(request, "login.html", status=401, username=name,
                          errors={"form": "Username or password is wrong."})
        throttle.clear(name, computer)
        new_session(request, uid=user["id"], sv=user["session_version"])
        return go("/")

    @app.post("/logout")
    def logout(request: Request, form=Depends(form_data), conn=Depends(db), user=Depends(current_user)):
        # Raising the version ends all sessions of this user, so a copied cookie is worthless too.
        with tx(conn):
            conn.execute("UPDATE users SET session_version = session_version + 1 WHERE id = ?", (user["id"],))
        new_session(request)
        return go("/login")

    @app.get("/password")
    def password_page(request: Request, conn=Depends(db), user=Depends(current_user)):
        return render(request, "password.html", conn, user, min_length=MIN_PASSWORD)

    @app.post("/password")
    def password_change(request: Request, form=Depends(form_data), conn=Depends(db), user=Depends(current_user)):
        new, errors = str(form.get("new", "")), {}
        if not app.state.throttle.allow("password:" + user["username"], ""):
            errors["old"] = "Too many attempts. Try again in five minutes."
        elif not check_password(str(form.get("old", "")), user["password_hash"]):
            errors["old"] = "The current password is wrong."
        if len(new) < MIN_PASSWORD:
            errors["new"] = f"Use at least {MIN_PASSWORD} characters."
        elif new == form.get("old"):
            errors["new"] = "Choose a password that differs from the current one."
        if errors:
            return render(request, "password.html", conn, user, 422, errors=errors, min_length=MIN_PASSWORD)
        with tx(conn):
            conn.execute("UPDATE users SET password_hash = ?, session_version = session_version + 1, must_change = 0"
                         " WHERE id = ?", (hash_password(new), user["id"]))
            reg.log(conn, user, "user", user["username"], "changed", field="Password", new="(not shown)")
        request.session["sv"] = user["session_version"] + 1
        flash(request, "Password changed. Other devices were signed out.")
        return go("/")

    return app
