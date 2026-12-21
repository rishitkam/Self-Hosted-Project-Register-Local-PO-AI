"""The readers with a local model: which servers and models are accepted, and what happens to odd answers."""
import json
import re
import socket
import ssl
import threading
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from app.db import DEFAULT_SETTINGS
from app.extraction import engines
from app.extraction.checks import review
from app.extraction.engines import (FIELDS, EngineError, OllamaEngine, OpenAIEngine, ask, check_local, installed_models,
                                    ollama_list)
from app.extraction.pdf import read_pdf
from app.extraction.prompt import DEFAULT_SYSTEM, DEFAULT_USER
from conftest import SAMPLES

PROMPT = {"system_text": DEFAULT_SYSTEM, "user_text": DEFAULT_USER, "version": 1}
ANSWER = json.dumps(dict.fromkeys(FIELDS, "") | {
    "po_number": "TEST-1", "client_name": "Beispiel GmbH", "net_amount": "1.000,00 EUR", "milestones": []})
TAGS = {"models": [{"name": "qwen3:4b"}, {"name": "plain:latest"},
                   {"name": "harmless:latest", "remote_host": "https://ollama.com:443", "remote_model": "big:120b"}]}


class FakeServer(HTTPServer):
    """Stands in for Ollama, LM Studio or llama.cpp. `pages` maps a path to (status, answer)."""

    def __init__(self):
        super().__init__(("127.0.0.1", 0), Handler)
        self.pages, self.seen, self.hosts = {}, [], []
        self.url = f"http://127.0.0.1:{self.server_port}"

    def chat(self, content=ANSWER, finish="stop", prompt_tokens=900):
        self.pages["/v1/chat/completions"] = (200, {
            "choices": [{"message": {"content": content}, "finish_reason": finish}],
            "usage": {"prompt_tokens": prompt_tokens, "total_tokens": prompt_tokens + 300}})

    def paths(self):
        return [path for path, _ in self.seen]


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        self.server.seen.append((self.path, json.loads(body or "null")))
        self.server.hosts.append(self.headers["Host"])
        status, answer = self.server.pages.get(self.path, (404, {"error": "unknown path"}))
        self.send_response(status)
        self.end_headers()
        self.wfile.write(json.dumps(answer).encode())

    do_POST = do_GET

    def log_message(self, *args):
        pass


@pytest.fixture
def server():
    fake = FakeServer()
    threading.Thread(target=fake.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
    engines._read_models.cache_clear()
    yield fake
    fake.shutdown()
    fake.server_close()


@pytest.fixture
def names(monkeypatch):
    """A name server under our control: names['x.intern'] is the list of its answers, one per lookup."""
    table, real = {}, socket.getaddrinfo

    def lookup(host, port, *args, **kwargs):
        if host not in table:
            return real(host, port, *args, **kwargs)
        return [(socket.AF_INET6 if ":" in ip else socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, port))
                for ip in table[host].pop(0)]
    monkeypatch.setattr(socket, "getaddrinfo", lookup)
    return table


# --- only addresses in the private network ------------------------------------

@pytest.mark.parametrize("url", [
    "http://[::ffff:8.8.8.8]:11434", "http://[2002:808:808::1]", "http://169.254.169.254", "http://100.64.0.1",
    "http://127.0.0.1:99999", "http://127.0.0.1:abc", "http://127.0.0.1?x=1", "http://me@127.0.0.1", "http://[::1"])
def test_odd_addresses_are_refused(url):
    with pytest.raises(EngineError):
        check_local(url)


def test_one_public_address_among_several_is_enough_to_refuse(names):
    names["mixed.intern"] = [["127.0.0.1", "8.8.8.8"]]
    with pytest.raises(EngineError, match="outside the company network"):
        check_local("http://mixed.intern:11434")


def test_request_goes_to_the_checked_address_and_not_to_a_second_lookup(server, names):
    server.pages["/api/tags"] = (200, TAGS)
    names["model.intern"] = [["127.0.0.1"], ["8.8.8.8"]]  # the second answer is the attack
    url = f"http://model.intern:{server.server_port}"
    assert ask("GET", url, "/api/tags", 5).status_code == 200
    assert names["model.intern"] == [["8.8.8.8"]]  # the name was looked up once only
    assert server.hosts == [f"model.intern:{server.server_port}"]
    with pytest.raises(EngineError, match="outside the company network"):
        ask("GET", url, "/api/tags", 5)
    assert len(server.seen) == 1


def test_second_address_is_tried_when_the_first_does_not_answer(server, names):
    server.pages["/api/tags"] = (200, TAGS)
    names["two.intern"] = [["::1", "127.0.0.1"]]
    assert ask("GET", f"http://two.intern:{server.server_port}", "/api/tags", 5).status_code == 200


def test_https_still_checks_the_certificate_against_the_name(server, names, tmp_path, monkeypatch):
    x509 = pytest.importorskip("cryptography.x509")  # installed together with pdfplumber
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    key = ec.generate_private_key(ec.SECP256R1())
    who = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, "model.intern")])
    today = datetime.now()
    cert = (x509.CertificateBuilder().subject_name(who).issuer_name(who).public_key(key.public_key()).serial_number(1)
            .not_valid_before(today - timedelta(2)).not_valid_after(today + timedelta(2))
            .add_extension(x509.SubjectAlternativeName([x509.DNSName("model.intern")]), False).sign(key, hashes.SHA256()))
    pem = cert.public_bytes(serialization.Encoding.PEM)
    (tmp_path / "ca.pem").write_bytes(pem)
    (tmp_path / "server.pem").write_bytes(pem + key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(tmp_path / "server.pem")
    server.socket = context.wrap_socket(server.socket, server_side=True)
    server.pages["/api/tags"] = (200, TAGS)
    names |= {"model.intern": [["127.0.0.1"]] * 2, "other.intern": [["127.0.0.1"]]}
    with pytest.raises(EngineError, match="not reachable"):  # nobody trusts this certificate yet
        ask("GET", f"https://model.intern:{server.server_port}", "/api/tags", 5)
    monkeypatch.setenv("SSL_CERT_FILE", str(tmp_path / "ca.pem"))
    assert ask("GET", f"https://model.intern:{server.server_port}", "/api/tags", 5).status_code == 200
    with pytest.raises(EngineError, match="not reachable"):  # trusted, but made for another name
        ask("GET", f"https://other.intern:{server.server_port}", "/api/tags", 5)


# --- only models that run here ------------------------------------------------

@pytest.mark.parametrize("engine", [OllamaEngine, OpenAIEngine])
@pytest.mark.parametrize("name", ["harmless", "harmless:latest", "Harmless"])
def test_model_that_ollama_passes_on_is_refused_before_any_text_is_sent(server, engine, name):
    server.pages["/api/tags"] = (200, TAGS)
    with pytest.raises(EngineError, match="runs in the cloud"):
        engine(server.url, name).extract("SECRET", PROMPT)
    assert server.paths() == ["/api/tags"]


def test_ollama_must_have_the_model_installed(server):
    with pytest.raises(EngineError, match="No Ollama server"):  # no list, so nothing is known about the model
        OllamaEngine(server.url, "plain").extract("SECRET", PROMPT)
    server.pages["/api/tags"] = (200, TAGS)
    with pytest.raises(EngineError, match="not installed"):
        OllamaEngine(server.url, "big:120b").extract("SECRET", PROMPT)
    assert set(server.paths()) == {"/api/tags"}


def test_settings_refuse_a_model_that_ollama_marks_as_remote(server, site):
    server.pages["/api/tags"] = (200, TAGS)
    form = DEFAULT_SETTINGS | {"ollama_url": server.url, "openai_url": server.url}
    admin = site("admin")
    assert "harmless runs in the cloud" in admin.post("/settings", **form | {"ollama_model": "harmless"}).text
    assert "harmless runs in the cloud" in admin.post("/settings", **form | {"openai_model": "harmless"}).text
    assert admin.post("/settings", **form | {"ollama_model": "plain"}).status_code == 303


# --- the OpenAI-compatible interface ------------------------------------------

def test_reasoning_before_the_answer_is_skipped(server):
    server.chat('<think>The schema is {"po_number": ...}, so {</think>\n```json\n' + ANSWER + "\n```")
    assert OpenAIEngine(server.url, "any").extract("text", PROMPT)[0]["po_number"] == "TEST-1"


def test_only_qwen3_is_told_to_skip_its_reasoning(server):
    server.chat()
    for model in ("qwen/qwen3-4b", "granite3.3:2b"):
        OpenAIEngine(server.url, model).extract("text", PROMPT)
    qwen, granite = (body for path, body in server.seen if path == "/v1/chat/completions")
    assert qwen["reasoning_effort"] == "none" and "reasoning_effort" not in granite


@pytest.mark.parametrize("finish, prompt_tokens", [("length", 900), ("stop", 4096), ("stop", 4042), ("stop", 8192)])
def test_order_that_was_cut_is_reported(server, finish, prompt_tokens):
    """4096 and 4042 were seen with Ollama: the order was cut while reading it, or while writing the answer."""
    server.chat(finish=finish, prompt_tokens=prompt_tokens)
    with pytest.raises(EngineError, match="too long for the model"):
        OpenAIEngine(server.url, "any").extract("text", PROMPT)


def test_server_that_refuses_a_long_order_is_understood(server):
    server.pages["/v1/chat/completions"] = (400, {"error": {"message": "the request exceeds the available context size"}})
    with pytest.raises(EngineError, match="too long for the model"):
        OpenAIEngine(server.url, "any").extract("text", PROMPT)


# --- reader menu and test button ----------------------------------------------

def test_menu_offers_local_models_of_both_servers(server, site):
    server.pages |= {"/api/tags": (200, TAGS), "/v1/models": (200, {"data": [
        {"id": "granite"}, {"id": "harmless"}, {"id": "x-cloud"}, {"id": "text-embedding-nomic"}]})}
    site.conn.execute("UPDATE settings SET value = ? WHERE key IN ('ollama_url', 'openai_url')", (server.url,))
    options = re.findall(r'<option value="([^"]*)"', site("ben").get("/po").text)
    assert options == ["rules:", "ollama:plain:latest", "ollama:qwen3:4b", "openai:granite"]


def test_model_list_is_kept_for_30_seconds(server, monkeypatch):
    server.pages["/api/tags"] = (200, TAGS)
    settings, clock = {"ollama_url": server.url}, [3000.0]
    monkeypatch.setattr(engines.time, "monotonic", lambda: clock[0])
    for _ in range(3):
        assert installed_models(settings) == ["plain:latest", "qwen3:4b"]
    assert len(server.seen) == 1
    clock[0] += 30
    installed_models(settings)
    assert len(server.seen) == 2


def test_test_button_tells_what_was_read(server, site):
    server.chat()
    site.conn.execute("UPDATE settings SET value = ? WHERE key = 'openai_url'", (server.url,))
    site.conn.execute("UPDATE settings SET value = 'openai' WHERE key = 'engine'")
    site.conn.execute("UPDATE settings SET value = 'granite' WHERE key = 'openai_model'")
    admin = site("admin")
    admin.post("/settings/test")
    page = admin.get("/settings").text
    assert re.search(r"granite: answer after \d+\.\d seconds\. Read: order number TEST-1, client Beispiel GmbH, "
                     r"net amount 1\.000,00 EUR\. All three are correct\.", page)
    server.chat("{}")
    admin.post("/settings/test")
    assert "order number nothing" in admin.get("/settings").text


# --- the real thing -----------------------------------------------------------

@pytest.mark.model
def test_real_server_with_the_openai_interface_reads_an_order():
    """Ollama also serves the OpenAI interface, so this runs the second path against a real program."""
    url = DEFAULT_SETTINGS["ollama_url"]
    if "granite3.3:2b" not in (ollama_list(url) or {}):
        pytest.skip("Ollama with granite3.3:2b is not running")
    text, pages = read_pdf((SAMPLES / "purchase_orders" / "PO1_DE_table.pdf").read_bytes())
    fields, _ = OpenAIEngine(url, "granite3.3:2b").extract(text, PROMPT)
    values = review(fields, text, pages)["values"]
    assert (values["po_number"], values["contract"]) == ("SWB-2027-00418", "85.100,00")
    assert (values["start_date"], values["end_date"]) == ("2027-02-01", "2028-07-31")
