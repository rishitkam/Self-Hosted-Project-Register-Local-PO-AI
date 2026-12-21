"""The German interface: no text may be forgotten, and what people typed must stay as it is."""
import ast
import re
from io import BytesIO
from pathlib import Path

import pytest
from jinja2 import nodes
from openpyxl import load_workbook

from app import i18n
from app import register as reg
from app.db import DEFAULT_SETTINGS, get_settings, tx
from app.excel_io import commit_import, export_workbook, plan_import, store_preview
from app.extraction.checks import LABELS
from app.extraction.engines import ENGINES
from app.i18n import DE, translate
from app.routes_po import STATES
from app.web import templates
from conftest import PASSWORD, SAMPLES, Browser, project_data

APP = Path(i18n.__file__).parent
LEGACY = (SAMPLES / "legacy_projects.xlsx").read_bytes()


def german(text):
    return translate(text, "de")


def without_entry(texts):
    """Texts that are added to the end of another message have an entry that begins with {}."""
    return sorted(t for t in texts if t not in DE and "{} " + t not in DE)


# --- nothing is forgotten -----------------------------------------------------

# Arguments of the macros that are shown as text: position and name.
MACRO_TEXTS = {"field": [(2, "label"), (6, "hint")], "chip": [(1, "label")], "check": [(1, "label")],
               "pages": [(3, "back"), (4, "on")]}


def template_texts(node):
    """The texts that an expression in a template can give. A changing part becomes {}."""
    if isinstance(node, nodes.Const):
        return [node.value] if isinstance(node.value, str) else []
    if isinstance(node, nodes.Concat):
        return ["".join(n.value if isinstance(n, nodes.Const) else "{}" for n in node.nodes)]
    if isinstance(node, nodes.Filter) and node.name == "format":
        return [re.sub("%[ds]", "{}", node.node.value)]
    if isinstance(node, nodes.CondExpr):
        return template_texts(node.expr1) + template_texts(node.expr2)
    if isinstance(node, nodes.Getitem) and isinstance(node.node, nodes.Dict):
        return [pair.value.value for pair in node.node.items]
    return []


def test_every_text_in_the_templates_has_a_german_entry():
    found = set()
    for path in (APP / "templates").glob("*.html"):
        tree = templates.env.parse(path.read_text(encoding="utf-8"))
        for call in tree.find_all(nodes.Call):
            name = getattr(call.node, "name", None) or getattr(call.node, "attr", None)
            named = {k.key: k.value for k in call.kwargs}
            for place, key in [(0, "")] if name == "_" else MACRO_TEXTS.get(name, []):
                node = call.args[place] if len(call.args) > place else named.get(key)
                found |= set(template_texts(node)) - {""}
    assert len(found) > 250 and {"Projects", "Offered: {}", "{} ready", "day"} <= found
    assert without_entry(found) == []


def test_no_text_in_the_templates_is_fixed():
    """Words that stand between two tags, or in an attribute that people see, without _('...')."""
    for path in (APP / "templates").glob("*.html"):
        source = re.sub(r"\{#.*?#\}|\{\{.*?\}\}|\{%.*?%\}", "|", path.read_text(encoding="utf-8"), flags=re.DOTALL)
        shown = re.findall(r">([^<>]*)<", source) + re.findall(
            r'(?:aria-label|placeholder|title|alt|data-confirm|data-busy)="([^"]*)"', source)
        assert [t for t in shown if re.search("[A-Za-z]{2}", t) and "YY.PP.NNN" not in t] == [], path.name


EXCEPTIONS = {
    "{} comes from a trial version. Please use an empty data folder.",  # printed on the server at the start
    # parts of one line in the Excel file, which is translated as a whole (see the last test)
    "Exported {} {} by {}.", "Only projects with {}.", "Amounts in euros, net.",
}
SQL = re.compile(r"(SELECT|UPDATE|DELETE|INSERT|WHERE|AND) |.* = \?$|\(\\d")


def code_texts():
    """Every text in the Python code that looks like a sentence, and every word that goes into the change log.

    f"Project {number} created." becomes "Project {} created.".
    """
    def text_of(node):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            return node.value
        if isinstance(node, ast.JoinedStr):
            return "".join(v.value if isinstance(v, ast.Constant) else "{}" for v in node.values)
        return ""

    sentences, words = set(), set()
    for path in APP.rglob("*.py"):
        if path.name in ("i18n.py", "prompt.py"):  # the prompt is for the model
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        skip = {id(n.value) for n in ast.walk(tree) if isinstance(n, ast.Expr)}  # descriptions of functions
        skip |= {id(v) for n in ast.walk(tree) if isinstance(n, ast.JoinedStr) for v in ast.walk(n) if v is not n}
        for node in ast.walk(tree):
            text = text_of(node).strip()
            if id(node) not in skip and re.search(r"[A-Za-z“{].* .*[.?]$", text) and not SQL.match(text):
                sentences.add(text)
            # log(conn, user, entity, ref, action, field=...)
            if isinstance(node, ast.Call) and getattr(node.func, "attr", getattr(node.func, "id", "")) in ("log", "log_changes"):
                words |= {text_of(a) for a in [*node.args[2:3], *node.args[4:5],
                                               *[k.value for k in node.keywords if k.arg == "field"]]}
    return sentences - EXCEPTIONS, words - {""}


def test_every_message_in_the_code_has_a_german_entry():
    sentences, words = code_texts()
    assert len(sentences) > 180 and {"Project {} created.", "{} is required.", "Not found in the PDF."} <= sentences
    assert {"project", "practice area", "changed", "Password"} <= words
    labels = {label for fields in (reg.PROJECT_FIELDS, reg.PAYMENT_FIELDS) for label, _ in fields.values()}
    labels |= {*LABELS.values(), *reg.STATUSES.values(), *reg.PAYMENT_STATUSES.values(), *STATES.values(), *ENGINES.values()}
    assert without_entry(sentences | words | labels | set(DEFAULT_SETTINGS) | {"Planned {}", "Actual {}"}) == []


def test_every_entry_is_used_for_its_own_text():
    """No entry hides a later one, and no changing part gets lost in the German text."""
    for english, text in DE.items():
        parts = [str(n) * 2 for n in range(1, english.count("{}") + 1)]
        assert german(english.format(*parts)) == text.format(*parts), english
        assert all(part in text.format(*parts) for part in parts), english
    keys = [k.value for node in ast.walk(ast.parse(Path(i18n.__file__).read_text(encoding="utf-8")))
            if isinstance(node, ast.Dict) for k in node.keys]
    assert len(keys) == len(set(keys))


# --- translating --------------------------------------------------------------

def test_messages_with_amounts_and_names():
    assert german("The payments add up to 500,00 €, the net amount is 600,00 €.") == (
        "Die Zahlungen ergeben zusammen 500,00 €, der Nettobetrag ist 600,00 €.")
    assert german("Status “offen?” is unknown. Set to Active because of the end date.") == (
        "Der Status „offen?“ ist unbekannt. Wegen des Enddatums wird „Aktiv“ gesetzt.")
    assert german("The model server answered with error 500. The offline rules were used instead.") == (
        "Der Modellserver hat mit dem Fehler 500 geantwortet. Stattdessen wurden die Offline-Regeln verwendet.")
    assert german("Payment 1: Planned date is required.\nPayment 1: Description is required.") == (
        "Zahlung 1: Das Plandatum fehlt.\nZahlung 1: Die Beschreibung fehlt.")
    assert german("This list has another end (31.01.2027 instead of 31.12.2026), status (Active instead of Planned)."
                  " Please change it in the register by hand.") == (
        "In dieser Liste steht etwas anderes: Ende (31.01.2027 statt 31.12.2026), Status (Aktiv statt Geplant)."
        " Bitte ändern Sie es von Hand im Register.")
    assert german("30 % of the net amount. Amount not found in the PDF. Last day of “3. Quartal 2027”") == (
        "30 % des Nettobetrags. Betrag nicht im PDF gefunden. Letzter Tag von „3. Quartal 2027“")
    assert german("A text nobody has translated") == "A text nobody has translated"
    assert translate("Project saved.", "en") == "Project saved." and german("") == "" and german(None) is None


# --- switching ----------------------------------------------------------------

def switch(browser, lang="de", back="/"):
    return browser.post("/language", lang=lang, back=back)


def test_language_stays_through_sign_in_and_sign_out(site):
    ben = Browser(site.app)
    assert '<html lang="en">' in ben.get("/login").text and ">Deutsch</button>" in ben.get("/login").text
    assert switch(ben, back="/login").headers["location"] == "/login"
    page = ben.get("/login").text
    assert '<html lang="de">' in page and "Anmelden" in page and ">English</button>" in page
    assert "Benutzername oder Passwort ist falsch." in ben.post("/login", username="ben", password="wrong").text
    ben.post("/login", username="ben", password=PASSWORD)
    ben.token = ben._token("/password")
    assert "Meine Projekte" in ben.get("/").text
    ben.post("/logout")
    assert "Anmelden" in ben.get("/login").text
    ben.token = ben._token("/login")
    switch(ben, "en")
    assert "Sign in" in ben.get("/login").text


def test_switching_opens_the_same_page_again(site):
    ben = site("ben")
    page = ben.get("/projects?q=a%26b&status=active").text
    here = re.search(r'name="back" value="([^"]+)"', page)[1].replace("&amp;", "&")
    assert here == "/projects?q=a%26b&status=active" == switch(ben, back=here).headers["location"]
    assert 'value="a&amp;b"' in ben.get(here).text


@pytest.mark.parametrize("back", ["https://example.org", "//example.org", "/\\example.org", "/\t/example.org", "example.org",
                                  "javascript:alert(1)", "/projects\nSet-Cookie: a=b", ""])
def test_switching_never_leads_to_another_website(site, back):
    assert switch(site("ben"), back=back).headers["location"] == "/"


def test_unknown_language_and_missing_token_are_refused(site):
    ben = site("ben")
    switch(ben, "fr")
    assert '<html lang="en">' in ben.get("/").text
    assert ben.http.post("/language", data={"lang": "de", "back": "/"}).status_code == 400
    assert '<html lang="en">' in ben.get("/").text


def test_form_with_errors_has_no_switch_because_the_entries_would_be_lost(site):
    ben = site("ben")
    assert 'action="/language"' in ben.get("/projects/new").text
    assert 'action="/language"' not in ben.post("/projects/new", title="Kept").text


def test_default_language_is_a_setting_for_new_sessions(site):
    admin = site("admin")
    assert admin.post("/settings", **DEFAULT_SETTINGS | {"engine": "rules", "language": "de"}).status_code == 303
    assert get_settings(site.conn)["language"] == "de"
    assert '<html lang="de">' in Browser(site.app).get("/login").text
    assert '<html lang="en">' in admin.get("/settings").text  # a running session keeps its language
    switch(admin)
    assert "Standardsprache" in admin.get("/settings").text and "Sprache</td>" in admin.get("/log").text
    admin.post("/settings", **DEFAULT_SETTINGS | {"engine": "rules", "language": "xx"})
    assert get_settings(site.conn)["language"] == "de"


def test_error_pages_follow_the_language(site, monkeypatch):
    ben = site("ben")
    switch(ben)
    assert "Nicht gefunden" in ben.get("/nothing").text and "Nicht gefunden" in ben.get("/projects/99.99.999").text
    assert "Kein Zugriff" in ben.get("/users").text
    assert "Formular abgelaufen" in ben.http.post("/logout", data={}).text
    monkeypatch.setattr(reg, "list_payments", lambda *a, **k: 1 / 0)
    ben.http = type(ben.http)(site.app, follow_redirects=False, raise_server_exceptions=False, cookies=ben.http.cookies)
    page = ben.get("/")
    assert page.status_code == 500 and "Etwas ist schiefgegangen" in page.text and "<html lang=de>" in page.text
    big = ben.http.post("/po", headers={"content-length": "99999999"}).text
    assert "The file is larger than 10 MB." in big and "Die Datei ist größer als 10 MB." in big


# --- pages --------------------------------------------------------------------

def test_every_page_works_in_german(site):
    admin = site("admin")
    with tx(site.conn):
        user = site.conn.execute("SELECT * FROM users WHERE username = 'admin'").fetchone()
        plan = plan_import(site.conn, user, LEGACY)
        commit_import(site.conn, user, store_preview(site.conn, user, "old.xlsx", plan))
    switch(admin)
    number = site.conn.execute("SELECT project_no FROM projects").fetchone()[0]
    for url, text in {"/": "Überfällige Rechnungen", "/projects": "Projektleitung", "/projects/new": "Projekt anlegen",
                      f"/projects/{number}": "Änderungen an diesem Projekt", f"/projects/{number}/edit": "Projekt speichern",
                      f"/projects/{number}/orders/new": "Bestellung speichern", f"/projects/{number}/payments/new": "Plandatum",
                      "/payments/1": "Rechnungsnummer", "/invoices": "Offener Betrag", "/po": "PDF vom Kunden",
                      "/import": "Letzte Importe", "/import/1": "Abgeschlossener Import", "/log": "Projekt angelegt",
                      "/prompt": "Anweisungen", "/settings": "Lesemethode", "/users": "Benutzer hinzufügen",
                      "/password": "Neues Passwort"}.items():
        page = admin.get(url)
        assert page.status_code == 200 and '<html lang="de">' in page.text
        assert text in page.text or url.endswith("payments/new") and "Geplant am" in page.text, url


def test_stored_warnings_appear_in_the_language_of_the_reader(site):
    ben = site("ben")
    pdf = (SAMPLES / "purchase_orders" / "PO6_EN_wrong_total.pdf").read_bytes()
    url = ben.post("/po", files={"file": ("order.pdf", pdf)}, reader="rules:").headers["location"]
    assert "but the gross amount read is" in ben.get(url).text
    switch(ben)
    page = ben.get(url).text
    assert "als Bruttobetrag wurde aber" in page and "Prüfen: Netto plus 19 % MwSt. ergibt" in page and "gross amount" not in page
    ticks = dict.fromkeys(re.findall(r'name="(ack_\w+|checked)"', page), "1")
    values = project_data(client="Beispiel GmbH") | {"po_number": "B-1", "po_date": "", "target": "", "split": "1"} | ticks
    assert ben.post(url + "/confirm", **values).status_code == 303
    stored = site.conn.execute("SELECT count(*) FROM audit_log WHERE new_value LIKE 'Net plus%'").fetchone()[0]
    switch(ben)
    number = site.conn.execute("SELECT project_no FROM projects").fetchone()[0]
    page = ben.get(f"/projects/{number}").text
    assert "Bestellung bestätigt" in page and "Von Hand" not in page
    assert stored == page.count("Netto plus 19 % MwSt. ergibt")  # stored in English, shown in German


def test_names_stay_as_typed_and_are_escaped_once(site):
    """A client called <b>Open</b> & Co must not become markup, and a project called Open is not translated."""
    ben = site("ben")
    switch(ben)
    name = "<b>Open</b> & Co"
    reply = ben.post("/projects/new", **project_data(title="Open", client=name))
    page = ben.get(reply.headers["location"]).text
    assert "<h1>Open</h1>" in page and "<td>Open</td>" in page and "48.500,00 €" in page
    assert "&lt;b&gt;Open&lt;/b&gt; &amp; Co" in page and "<b>" not in page and "&amp;amp;" not in page
    ben.post(f"{reply.headers['location']}/budgets", budget_version="1", year="<i>", planned="1", actual="")
    page = ben.post(f"{reply.headers['location']}/budgets", budget_version="1", year="<i>", planned="1", actual="").text
    assert "Budgetzeile &lt;i&gt;: Geben Sie ein Jahr" in page and "<i>" not in page


def test_change_log_is_searched_by_the_field_names_that_the_reader_sees(site):
    admin = site("admin")
    url = admin.post("/projects/new", **project_data(pm_id="2")).headers["location"]
    admin.post(url + "/edit", **project_data(pm_id="2", contract="50.000,00", version="1"))
    assert "Contract value (net)" in admin.get("/log?q=contract+value").text
    switch(admin)
    page = admin.get("/log?q=auftragswert").text
    assert "Auftragswert (netto)" in page and "1 Einträge" in page and "<option value=\"project\">Projekt</option>" in page
    assert "Projekt angelegt" in admin.get("/log?entity=project").text
    assert "Keine Einträge." in admin.get("/log?q=gibt-es-nicht").text


# --- Excel --------------------------------------------------------------------

def test_german_export_can_be_imported_again(conn, users, tmp_path):
    with tx(conn):
        commit_import(conn, users["admin"], store_preview(conn, users["admin"], "a", plan_import(conn, users["admin"], LEGACY)))
    data = export_workbook(conn, users["admin"], filters="status “Active”, running in “2027”", lang="de")
    book = load_workbook(BytesIO(data))
    assert book.sheetnames == ["Projekte", "Budget nach Jahren", "Zahlungen", "Bestellungen"]
    english = load_workbook(BytesIO(export_workbook(conn, users["admin"])))
    for mine, other in zip(book, english):  # the numbers are the same, only the words differ
        for row, same in zip(mine.iter_rows(min_row=5, values_only=True), other.iter_rows(min_row=5, values_only=True)):
            assert [c for c in row if not isinstance(c, str)] == [c for c in same if not isinstance(c, str)]
    sheet = book["Projekte"]
    assert "Nur Projekte mit: Status „Aktiv“, Laufzeit in „2027“. Beträge in Euro, netto." in sheet["A2"].value
    assert {c.value for c in sheet["F"][4:-1]} <= {"Geplant", "Aktiv", "Pausiert", "Abgeschlossen", "Abgebrochen"}
    assert [german(c.value) for c in english["Projects"][4]] == [c.value for c in sheet[4]]

    for table in ("purchase_orders", "payments", "budgets", "projects"):  # an empty register reads its own German file
        conn.execute(f"DELETE FROM {table}")
    plan = plan_import(conn, users["admin"], data)
    assert len(plan["rows"]) == 37 and all(r["state"] in ("ok", "warning") for r in plan["rows"]), plan["rows"]
    assert plan["totals"]["import"] == plan["totals"]["file"] and not plan["payment_errors"]
    assert sum(len(r["payments"]) for r in plan["rows"]) == len(list(book["Zahlungen"].iter_rows(min_row=5))) - 1
    assert {r["data"]["status"] for r in plan["rows"]} >= {"active", "completed"}
