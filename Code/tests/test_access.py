"""Login, roles and form protection, tested through the real web app."""
import re

import pytest

from conftest import PASSWORD, SAMPLES, project_data

ADMIN_PAGES = ["/import", "/settings", "/prompt", "/users", "/log"]


def number_of(reply):
    assert reply.status_code == 303, re.findall(r'class="error"[^>]*>([^<]+)', reply.text)
    return reply.headers["location"].split("/")[-1]


@pytest.mark.parametrize("url", ["/", "/projects", "/invoices", "/po", "/export.xlsx", *ADMIN_PAGES])
def test_every_page_needs_a_login(site, url):
    reply = site().get(url)
    assert (reply.status_code, reply.headers["location"]) == (303, "/login")


@pytest.mark.parametrize("url", ADMIN_PAGES)
def test_admin_pages_are_closed_to_project_managers(site, url):
    assert site("ben").get(url).status_code == 403
    assert site("admin").get(url).status_code == 200


def test_admin_actions_are_closed_to_project_managers(site):
    ben = site("ben")
    for url in ("/settings", "/prompt", "/users", "/users/1", "/areas", "/import", "/import/1/commit"):
        assert ben.post(url, role="admin").status_code == 403, url


def test_project_manager_sees_and_changes_only_own_projects(site):
    ben, clara = site("ben"), site("clara")
    no = number_of(ben.post("/projects/new", **project_data()))
    ben.post(f"/projects/{no}/payments/new", description="Rate", amount="100", planned_date="2027-04-01")
    assert ben.get(f"/projects/{no}").status_code == 200
    for url in (f"/projects/{no}", f"/projects/{no}/edit", "/payments/1"):
        assert clara.get(url).status_code == 403, url
    for url in (f"/projects/{no}/edit", f"/projects/{no}/budgets", f"/projects/{no}/payments/new", "/payments/1",
                "/payments/1/paid", "/payments/1/delete"):
        assert clara.post(url, **project_data()).status_code == 403, url
    assert no not in clara.get("/projects").text
    assert no in site("admin").get("/projects").text


def test_project_manager_cannot_hand_a_project_to_someone_else(site):
    no = number_of(site("ben").post("/projects/new", **project_data(pm_id="3")))
    assert site.conn.execute("SELECT u.username FROM projects p JOIN users u ON u.id = p.pm_id"
                             " WHERE project_no = ?", (no,)).fetchone()[0] == "ben"


def test_form_without_token_is_refused(site):
    ben = site("ben")
    ben.token = "wrong"
    assert ben.post("/projects/new", **project_data()).status_code == 400
    assert site.conn.execute("SELECT count(*) FROM projects").fetchone()[0] == 0


def test_login_is_blocked_after_five_wrong_passwords(site):
    visitor = site()
    codes = [visitor.post("/login", username="ben", password="wrong").status_code for _ in range(6)]
    assert codes == [401] * 5 + [429]
    assert visitor.post("/login", username="ben", password=PASSWORD).status_code == 429


def test_deactivated_user_is_signed_out_at_once(site):
    ben, admin = site("ben"), site("admin")
    assert ben.get("/").status_code == 200
    assert admin.post("/users/2", role="pm").status_code == 303
    assert ben.get("/").status_code == 303


def test_last_admin_cannot_be_removed(site):
    assert "At least one active admin" in site("admin").post("/users/1", role="pm", active="1").text


def test_titles_are_escaped(site):
    ben = site("ben")
    no = number_of(ben.post("/projects/new", **project_data(title="<script>alert(1)</script>")))
    page = ben.get(f"/projects/{no}").text
    assert "<script>alert(1)" not in page and "&lt;script&gt;alert(1)" in page


def test_all_pages_open_with_data(site):
    admin = site("admin")
    no = number_of(admin.post("/projects/new", **project_data(pm_id="2", split="1")))
    admin.post(f"/projects/{no}/payments/new", description="Rate", amount="100", planned_date="2020-01-01",
               invoice_no="R1", invoice_date="2020-01-01")
    for url in ["/", "/projects?q=Test&year=2027&status=active", f"/projects/{no}", f"/projects/{no}/edit",
                "/projects/new", "/invoices", "/invoices?state=overdue", "/payments/1", "/password", "/po",
                "/log?q=Test", "/healthz", *ADMIN_PAGES]:
        assert admin.get(url).status_code == 200, url
    assert "1<span class=\"visually-hidden\"> overdue" in admin.get("/").text
    assert admin.get("/projects/99.99.999").status_code == 404
    assert admin.post("/payments/1/paid").status_code == 303
    assert "Nothing here" in admin.get("/invoices?state=overdue").text


def test_accounts_are_guarded(site):
    admin, ben = site("admin"), site("ben")
    assert ben.post("/password", old="wrong", new="new-password-1").status_code == 422
    assert admin.post("/users", username="x1", full_name="X", role="pm", password="short").status_code == 422
    admin.post("/users/3", role="pm")  # Clara is no longer active
    visitor = site()
    assert visitor.post("/login", username="clara", password=PASSWORD).status_code == 401
    assert ben.get("/").status_code == 200
    admin.post("/users/2", role="pm", active="1")  # any change of the account ends its sessions
    assert ben.get("/").status_code == 303


def test_lists_and_totals_do_not_leak_to_other_project_managers(site):
    ben, clara = site("ben"), site("clara")
    number_of(ben.post("/projects/new", **project_data(client="Geheim AG", contract="77.777,00")))
    pdf = (SAMPLES / "purchase_orders" / "PO1_DE_table.pdf").read_bytes()
    ben.post("/po", files={"file": ("geheim.pdf", pdf)}, reader="rules:")
    assert "77.777" in ben.get("/").text and "Geheim AG" in ben.get("/projects/new").text
    for url in ("/", "/projects", "/projects/new", "/invoices", "/po"):
        page = clara.get(url).text
        assert "77.777" not in page and "Geheim" not in page and "geheim.pdf" not in page, url


def test_inactive_manager_or_area_cannot_be_chosen(site):
    admin = site("admin")
    admin.post("/users/3", role="pm")
    admin.post("/areas", code="05", name="Alt")
    assert "Choose a project manager" in admin.post("/projects/new", **project_data(pm_id="3")).text
    assert "Choose a practice area" in admin.post("/projects/new", **project_data(pm_id="2", area_code="05")).text
    assert "0 to 365 days" in admin.post("/projects/new", **project_data(pm_id="2", payment_days="999")).text
