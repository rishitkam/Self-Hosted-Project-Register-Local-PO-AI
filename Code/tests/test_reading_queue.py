"""Reading purchase orders in the background, one after the other, and lists with pages."""
import re
import subprocess
import sys
import threading

import pytest

from app import reading
from app.db import tx
from app.extraction.engines import EngineError
from app.extraction.service import read_order
from app.main import create_app
from conftest import ROOT, Browser, project_data
from test_purchase_orders import FOLDER, PO1, PO6, count, form_of, upload

MODEL = "ollama:qwen3:4b"


def send(browser, name=PO1, reader=MODEL):
    return browser.post("/po", files={"file": (name, (FOLDER / name).read_bytes())}, reader=reader)


def draft(conn, url):
    return conn.execute("SELECT * FROM po_drafts WHERE id = ?", (url.split("/")[-1],)).fetchone()


@pytest.fixture
def model(site, monkeypatch):
    """A stand-in for the model. It answers when the test calls model.answer.set(), with what the rules read."""
    class Model:
        answer, started, error, calls = threading.Event(), threading.Event(), None, []

        def wait(self):
            self.answer.set()
            site.app.state.reading.wait()

    fake = Model()

    def slow(text, pages, settings, prompt, engine, name):
        if engine == "rules":
            return read_order(text, pages, settings, prompt, engine, name)
        fake.calls.append(name)
        fake.started.set()
        assert fake.answer.wait(10)
        if fake.error:
            raise fake.error
        return read_order(text, pages, settings, prompt, "rules") | {"engine": engine, "model": name}
    monkeypatch.setattr(reading, "read_order", slow)
    site.conn.execute("UPDATE settings SET value = 'ollama' WHERE key = 'engine'")
    yield fake
    fake.wait()  # nothing may still be reading when the next test starts


# --- background reading -------------------------------------------------------

def test_upload_answers_before_the_model_does(site, model):
    ben = site("ben")
    url = send(ben).headers["location"]
    assert model.started.wait(5)
    page = ben.get(url)
    assert re.search(r"Reading with qwen3:4b, started \d+ seconds? ago", page.text)
    assert page.headers["refresh"] == "5"
    assert ">Reading</span>" in ben.get("/po").text
    assert "waiting to be checked" not in ben.get("/").text  # there is nothing to check yet

    model.wait()
    page = ben.get(url)
    assert "refresh" not in page.headers and "Check purchase order" in page.text and "qwen3:4b" in page.text
    assert "waiting to be checked" in ben.get("/").text
    assert ben.post(url + "/confirm", **form_of(site.conn, url), checked="1").status_code == 303


def test_nobody_can_decide_while_the_order_is_read(site, model):
    ben = site("ben")
    url = send(ben).headers["location"]
    for step in ("/confirm", "/reject", "/reread"):
        assert ben.post(url + step, reader=MODEL, checked="1").status_code == 409
    assert count(site.conn) == 0 and draft(site.conn, url)["status"] == "pending"


def test_orders_are_read_one_after_the_other(site, model):
    ben = site("ben")
    first, second, third = (send(ben, name).headers["location"] for name in (PO1, PO6, PO1))
    assert model.started.wait(5)
    assert "1 other order is read before this one" in ben.get(second).text
    assert "2 other orders are read before this one" in ben.get(third).text
    assert len(model.calls) == 1
    model.wait()
    assert len(model.calls) == 3 and all("Check purchase order" in ben.get(u).text for u in (first, second, third))


def test_cancelled_reading_is_thrown_away(site, model):
    ben, clara = site("ben"), site("clara")
    url = send(ben).headers["location"]
    assert model.started.wait(5)
    assert clara.post(url + "/cancel").status_code == 403
    assert ben.post(url + "/cancel").status_code == 303
    assert "Reading was cancelled" in ben.get(url).text
    model.wait()
    assert draft(site.conn, url)["result_json"] == ""
    ben.post(url + "/reread", reader="rules:")  # the offline rules answer at once
    assert "Check purchase order" in ben.get(url).text
    assert ben.post(url + "/cancel").status_code == 409


def test_answer_of_a_cancelled_reading_is_not_taken_for_the_next_one(site, model):
    ben = site("ben")
    url = send(ben).headers["location"]
    assert model.started.wait(5)
    ben.post(url + "/cancel")
    ben.post(url + "/reread", reader=MODEL)  # the model is still working on the cancelled reading
    model.wait()
    read = site.conn.execute("SELECT count(*) FROM audit_log WHERE action = 'read'").fetchone()[0]
    assert len(model.calls) == 2 and read == 1
    assert "Check purchase order" in ben.get(url).text


def test_order_that_could_not_be_read(site, model):
    ben = site("ben")
    model.error = EngineError("The model server at http://127.0.0.1:11434 is not reachable.")
    url = send(ben).headers["location"]
    model.wait()
    page = ben.get(url)
    assert page.status_code == 200 and "is not reachable" in page.text and "Read again" in page.text
    assert "refresh" not in page.headers and ">Not read</span>" in ben.get("/po").text
    assert ben.post(url + "/confirm", checked="1").status_code == 409
    assert ben.post(url + "/reject").status_code == 303
    assert ben.get(url).status_code == 200


def test_failed_second_reading_keeps_the_first_result(site, model):
    ben = site("ben")
    url = upload(ben, PO1)
    before = draft(site.conn, url)["result_json"]
    model.error = EngineError("The model did not return usable data.")
    ben.post(url + "/reread", reader=MODEL)
    model.wait()
    page = ben.get(url).text
    assert "did not return usable data. The values below are from the earlier reading." in page
    assert "Check purchase order" in page and draft(site.conn, url)["result_json"] == before


def test_unexpected_error_does_not_stop_the_reader(site, model, caplog):
    ben = site("ben")
    model.error = RuntimeError("surprise")
    broken = send(ben).headers["location"]
    model.wait()
    assert "unexpected error" in ben.get(broken).text and "surprise" in caplog.text
    model.error = None
    good = send(ben).headers["location"]
    model.wait()
    assert "Check purchase order" in ben.get(good).text


def test_file_that_cannot_be_read_is_refused_at_once(site, model):
    ben = site("ben")
    assert "probably a scan" in send(ben, "PO8_DE_scan.pdf").text
    assert "not a PDF" in ben.post("/po", files={"file": ("a.pdf", b"hello")}, reader=MODEL).text
    assert count(site.conn, "po_drafts") == 0


def test_restart_continues_with_the_waiting_orders(site, model):
    ben = site("ben")
    url = upload(ben, PO1)
    with tx(site.conn):  # as if the app had been stopped while the model was working
        site.conn.execute("UPDATE po_drafts SET result_json = '', reading_with = ?, reading_since = '2026-01-01 08:00:00'", (MODEL,))
    model.answer.set()
    again = create_app(site.app.state.db_path.parent)
    again.state.reading.wait()
    assert "Check purchase order" in Browser(again, "ben").get(url).text


def test_every_reading_is_logged_with_the_reader_that_was_used(site, model):
    ben = site("ben")
    send(ben)
    model.wait()
    rows = site.conn.execute("SELECT username, action, new_value FROM audit_log WHERE entity = 'purchase order'")
    assert [tuple(r) for r in rows] == [("ben", "uploaded", "qwen3:4b"), ("system", "read", "qwen3:4b")]


def test_two_pages_at_the_same_time_do_not_crash_the_server():
    """A browser asks for all pages of an order at once. In its own process, because a crash would end the tests."""
    code = """if True:
        import sys, threading
        from app.extraction.pdf import page_image
        data = open(sys.argv[1], "rb").read()
        threads = [threading.Thread(target=lambda n=n: [page_image(data, n) for _ in range(25)]) for n in (1, 2)]
        [t.start() for t in threads], [t.join() for t in threads]"""
    done = subprocess.run([sys.executable, "-c", code, FOLDER / "PO9_DE_two_pages.pdf"], cwd=ROOT)
    assert done.returncode == 0


# --- pages of long lists ------------------------------------------------------

def shown(page):
    return len(re.findall(r"<tr><th scope=\"row\"><a", page.text))


def test_projects_are_shown_in_pages_and_keep_the_filter(site):
    ben, clara = site("ben"), site("clara")
    for i in range(52):
        ben.post("/projects/new", **project_data(title=f"Project {i}", status="active" if i else "planned"))
    first = ben.get("/projects?status=active")
    assert shown(first) == 50 and "51 projects" in first.text and "Page 1 of 2" in first.text
    link = re.search(r'href="(/projects\?[^"]*page=2)"', first.text)[1].replace("&amp;", "&")
    assert "status=active" in link
    second = ben.get(link)
    assert shown(second) == 1 and "Previous" in second.text and ">Next<" not in second.text
    for odd in ("0", "-1", "x", "9" * 40):
        assert ben.get(f"/projects?page={odd}").status_code == 200
    assert "0 projects" in clara.get("/projects?page=2").text


def test_invoice_total_counts_all_pages(site):
    ben = site("ben")
    no = ben.post("/projects/new", **project_data()).headers["location"].split("/")[-1]
    for i in range(60):
        ben.post(f"/projects/{no}/payments/new", description=f"Rate {i}", amount="100,00", planned_date="2026-01-01",
                 invoice_no=f"R{i}", invoice_date="2026-01-01")
    for page, rows in ((1, 50), (2, 10)):
        text = ben.get(f"/invoices?state=overdue&page={page}")
        assert shown(text) == rows and "6.000,00 €" in text.text and "Total of all 60 payments" in text.text
    pid = site.conn.execute("SELECT max(id) FROM payments").fetchone()[0]
    reply = ben.post(f"/payments/{pid}/paid", back="invoices", state="overdue", page="2")
    assert reply.headers["location"] == "/invoices?state=overdue&page=2"


def test_purchase_orders_are_shown_in_pages(site):
    ben, clara = site("ben"), site("clara")
    upload(ben, PO1)
    with tx(site.conn):
        site.conn.executemany("INSERT INTO po_drafts (filename, sha256, engine, result_json, created_by, created_at)"
                              " VALUES (?, 'x', 'rules', '', 2, '2026-01-01 08:00:00')", [(f"{i}.pdf",) for i in range(50)])
    assert "51 purchase orders" in ben.get("/po").text and "Older" in ben.get("/po").text
    assert PO1 in ben.get("/po?page=2").text and "Newer" in ben.get("/po?page=2").text
    assert "0 purchase orders" in clara.get("/po?page=2").text
