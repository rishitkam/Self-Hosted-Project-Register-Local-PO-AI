"""Three interchangeable ways to read a purchase order. All run inside the company network.

Each engine takes the PDF text and returns (fields, raw_response). Fields are the
strings as printed in the document; checks.py turns them into amounts and dates.
"""
import ipaddress
import json
import re
import socket
import ssl
import time
from functools import lru_cache
from urllib.parse import urlsplit

import httpx

from ..formats import DATE_RE
from .prompt import COMPANY, PLACEHOLDER

FIELDS = ["po_number", "po_date", "client_name", "project_title", "net_amount", "vat_rate",
          "gross_amount", "currency", "start_date", "end_date", "payment_days"]
ENGINES = {"ollama": "Ollama", "openai": "OpenAI-compatible local server", "rules": "Offline rules (no AI)"}
CONTEXT = 8192  # tokens the model may use for prompt and answer
MAX_CHARS = 12_000  # what a small model can read in one go with a context of 8192 tokens


def shorten(text) -> str:
    """Keep the start and the end of a long order. Totals and signatures are usually at the end."""
    return text if len(text) <= MAX_CHARS else text[:7000] + "\n[...]\n" + text[-4900:]


_string = {"type": "string"}
JSON_SCHEMA = {
    "type": "object",
    "properties": {f: _string for f in FIELDS} | {
        "milestones": {"type": "array", "items": {
            "type": "object",
            "properties": {"description": _string, "date": _string, "amount": _string},
            "required": ["description", "date", "amount"], "additionalProperties": False}}},
    "required": [*FIELDS, "milestones"],
    "additionalProperties": False,
}


TOO_LONG = f"This order may be too long for the model. Start the model with a context of at least {CONTEXT} tokens."


class EngineError(Exception):
    """The model could not be used. The message is written for the user."""


# This computer and the address ranges that are reserved for private networks.
LOCAL_NETWORKS = [ipaddress.ip_network(n) for n in (
    "127.0.0.0/8", "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "::1/128", "fc00::/7")]


def local_addresses(url: str) -> list[str]:
    """Look the server up and return its IP addresses. Each of them must be inside the private network."""
    url = url.strip()
    if not re.fullmatch(r"https?://([a-z0-9._-]+|\[[0-9a-f:.]+\])(:\d+)?/?", url, re.IGNORECASE):
        raise EngineError("The model address must look like http://127.0.0.1:11434.")
    parts = urlsplit(url)
    try:
        found = socket.getaddrinfo(parts.hostname, parts.port or 80, type=socket.SOCK_STREAM)
    except (OSError, ValueError) as exc:
        raise EngineError(f"The model server {parts.hostname} was not found in the network.") from exc
    addresses = list(dict.fromkeys(info[4][0] for info in found))
    if not all(any(ipaddress.ip_address(a) in network for network in LOCAL_NETWORKS) for a in addresses):
        raise EngineError(f"{parts.hostname} is outside the company network. Only local model servers are allowed.")
    return addresses


def check_local(url: str) -> str:
    """Accept only addresses on this machine or in a private network."""
    local_addresses(url)
    return url.strip().rstrip("/")


def ask(method, url, path, timeout, body=None):
    """Send one request to the model server, directly to the IP address that was just checked.

    With the name in the request, it would be looked up a second time, and a manipulated name server
    could then answer with an address on the internet (DNS rebinding). The name is still sent in the
    Host header, and with https the certificate is still checked against the name. The computer's own
    certificate store is used, because an internal server usually has a certificate from the company.
    """
    name = urlsplit(url)
    for address in local_addresses(url):
        # trust_env=False: ignore proxy variables, so no text leaves through a proxy.
        with httpx.Client(timeout=httpx.Timeout(timeout, connect=min(timeout, 5)),
                          verify=ssl.create_default_context(), trust_env=False, follow_redirects=False) as client:
            try:
                return client.request(method, httpx.URL(url + path).copy_with(host=address), json=body,
                                      headers={"Host": name.netloc}, extensions={"sni_hostname": name.hostname})
            except (httpx.ConnectError, httpx.ConnectTimeout):
                continue  # "localhost" can mean ::1 and 127.0.0.1, and the server may use only one of them
    raise EngineError(f"The model server at {url} is not reachable.")


BAD_LIST = (EngineError, httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError)


def ollama_list(url, timeout=5):
    """{model name: True if Ollama only passes it on to another computer}. None if no Ollama answers."""
    try:
        return {m["name"]: bool(m.get("remote_host") or m.get("remote_model"))
                for m in ask("GET", url, "/api/tags", timeout).json()["models"]}
    except BAD_LIST:
        return None


def is_remote(name, installed):
    """True if the model runs on another computer, False if it runs here, None if it is not in Ollama's list."""
    if re.search(r"[:-]cloud$", name, re.IGNORECASE):
        return True
    for listed, remote in (installed or {}).items():
        if listed.lower() in (name.lower(), name.lower() + ":latest"):  # Ollama reads "abc" as "abc:latest"
            return remote
    return None


def check_model(name: str, installed=None) -> str:
    """Ollama can pass some models on to a remote service. Those are refused, by name and by Ollama's own list."""
    if not name:
        raise EngineError("No model is set. An admin can choose one under Settings.")
    if is_remote(name, installed):
        raise EngineError(f"{name} runs in the cloud, not on this network. Choose a local model.")
    return name


def _parse(raw):
    raw = raw.rpartition("</think>")[2]  # some servers send the model's reasoning first
    start, end = raw.find("{"), raw.rfind("}")
    try:
        data = json.loads(raw[start:end + 1])
    except json.JSONDecodeError as exc:
        raise EngineError("The model did not return usable data.") from exc
    def clean(v):
        return " ".join(str(v).split())[:300] if isinstance(v, (str, int, float)) and not isinstance(v, bool) else ""
    fields = {f: clean(data.get(f)) for f in FIELDS}
    entries = data.get("milestones")
    fields["milestones"] = [
        {k: clean(m.get(k)) for k in ("description", "date", "amount")}
        for m in (entries if isinstance(entries, list) else [])[:40]
        if isinstance(m, dict) and (clean(m.get("date")) or clean(m.get("amount")))]  # skip empty entries
    return fields


class ChatEngine:
    def __init__(self, url, model, timeout=180, company=""):
        self.url, self.model, self.timeout = check_local(url), check_model(model), timeout
        self.company = company or "the supplier named in the document"

    def messages(self, text, prompt):
        system, user = (prompt[k].replace(COMPANY, self.company) for k in ("system_text", "user_text"))
        return [{"role": "system", "content": system},
                {"role": "user", "content": user.replace(PLACEHOLDER, shorten(text))}]

    def post(self, path, body):
        try:
            reply = ask("POST", self.url, path, self.timeout, body)
        except httpx.TimeoutException as exc:
            raise EngineError(f"{self.model} gave no answer within {self.timeout} seconds.") from exc
        except httpx.HTTPError as exc:
            raise EngineError(f"The model server at {self.url} is not reachable.") from exc
        if reply.status_code == 404:
            raise EngineError(f"The model {self.model} is not installed on the model server.")
        if reply.status_code == 400 and "context" in reply.text:  # llama.cpp refuses a long order like this
            raise EngineError(TOO_LONG)
        if reply.status_code != 200:
            raise EngineError(f"The model server answered with error {reply.status_code}.")
        return reply


class OllamaEngine(ChatEngine):
    def extract(self, text, prompt):
        installed = ollama_list(self.url)
        if installed is None:
            raise EngineError(f"No Ollama server answers at {self.url}.")
        check_model(self.model, installed)
        if is_remote(self.model, installed) is None:  # Ollama also passes on cloud models that are not installed
            raise EngineError(f"The model {self.model} is not installed on the model server.")
        body = {"model": self.model, "messages": self.messages(text, prompt), "stream": False, "keep_alive": "30m",
                "format": JSON_SCHEMA, "options": {"temperature": 0, "seed": 1, "num_ctx": CONTEXT}}
        if self.model.startswith("qwen3"):
            body["think"] = False  # copying values needs no reasoning step; this is much faster
        try:
            answer = self.post("/api/chat", body).json()
            raw = answer["message"]["content"]
        except (ValueError, KeyError, TypeError) as exc:
            raise EngineError("The model server sent an unexpected answer.") from exc
        if answer.get("prompt_eval_count", 0) > CONTEXT - 1000 or answer.get("done_reason") == "length":
            raise EngineError("This order is too long for the model.")
        return _parse(raw), raw


class OpenAIEngine(ChatEngine):
    """LM Studio, llama.cpp, vLLM and others offer this interface."""

    def extract(self, text, prompt):
        check_model(self.model, ollama_list(self.url))  # Ollama offers this interface too
        body = {"model": self.model, "messages": self.messages(text, prompt), "temperature": 0, "seed": 1,
                "response_format": {"type": "json_schema",
                                    "json_schema": {"name": "purchase_order", "strict": True, "schema": JSON_SCHEMA}}}
        if "qwen3" in self.model.lower():  # no reasoning step, as above: with it, Ollama needed over 5 minutes
            # Ollama reads the first switch. llama.cpp and vLLM document the second one.
            body |= {"reasoning_effort": "none", "chat_template_kwargs": {"enable_thinking": False}}
        try:
            answer = self.post("/v1/chat/completions", body).json()
            choice, usage = answer["choices"][0], answer.get("usage") or {}
            raw = choice["message"]["content"] or ""
            sent, total = int(usage.get("prompt_tokens") or 0), int(usage.get("total_tokens") or 0)
        except (ValueError, KeyError, IndexError, TypeError, AttributeError) as exc:
            raise EngineError("The model server sent an unexpected answer.") from exc
        # Ollama silently drops a part of the order when prompt and answer need more tokens than the model was
        # started with. The answer does not give that limit, so reaching one of the two usual limits counts as cut.
        if choice.get("finish_reason") == "length" or any(sent <= limit <= total for limit in (4096, 8192)):
            raise EngineError(TOO_LONG)
        return _parse(raw), raw


class RulesEngine:
    """Searches for typical labels. Needs no model: the fallback, and the baseline to beat."""
    model = ""
    D = DATE_RE.pattern
    AMOUNT = r"((?:EUR|€)?\s*\d[\d.,']*\d(?:\s*(?:EUR|€))?)"
    PATTERNS = {
        "po_number": r"(?:Bestellnummer|Bestell-Nr\.?|Bestellung Nr\.?|Auftragsnummer|Purchase Order No\.?"
                     r"|PO (?:Number|No\.?)|Order No\.?)\s*:?\s*((?=\S*\d)[A-Z0-9][\w/.\-]*\w)",
        "po_date": rf"(?:Bestelldatum|Order date|PO date|Datum|Date)\s*:?\s*({D})",
        "client_name": r"(?:Auftraggeber(?:in)?|Besteller|Client|Buyer|Ordered by)\s*:\s*(.+)",
        "project_title": r"(?:Projekt(?:titel)?|Betreff|Project(?: title)?|Subject)\s*:\s*(.+)",
        "net_amount": rf"(?:Netto(?:summe|betrag)?|Gesamt netto|Summe netto|Net total|Net amount|Subtotal)"
                      rf"(?:\s*\(?net(?:to)?\)?)?\s*:?\s*{AMOUNT}",
        "vat_rate": r"(?:MwSt\.?|USt\.?|Umsatzsteuer|VAT)\D{0,12}(\d{1,2}(?:[.,]\d)?\s*%)"
                    r"|(?P<b>\d{1,2}(?:[.,]\d)?\s*%)\s*(?:MwSt|USt|Umsatzsteuer|VAT)",
        "gross_amount": rf"(?:Brutto(?:summe|betrag)?|Gesamt brutto|Gesamtbetrag|Grand total|Gross (?:total|amount)"
                        rf"|Total incl\. VAT)\s*:?\s*{AMOUNT}",
        "payment_days": r"(?:Zahlungsziel|Zahlbar|Payment terms?|Payable)\D{0,30}(\d{1,3})\s*(?:Tage|days)",
    }
    PERIOD = re.compile(rf"(?:Leistungszeitraum|Laufzeit|Projektzeitraum|Service period|Period|Duration)\s*:?\s*"
                        rf"(?:vom|von|from)?\s*({D})\s*(?:bis|to|until|[-–])\s*(?:zum\s*)?({D})", re.IGNORECASE)
    MILESTONE = re.compile(rf"^(?:\d{{1,2}}[.)]?\s+)?(.{{3,80}}?)\s+({D})\s+"
                           r"((?:EUR|€)?\s*\d[\d.,']*\d(?:\s*(?:EUR|€))?|\d{1,3}\s*%)\s*$", re.IGNORECASE)

    def extract(self, text, prompt=None):
        text = re.sub(r"[ \t]+", " ", text)  # long runs of spaces would make the patterns very slow
        fields = dict.fromkeys(FIELDS, "")
        for key, pattern in self.PATTERNS.items():
            if m := re.search(pattern, text, re.IGNORECASE):
                fields[key] = next(g for g in m.groups() if g).strip()
        if m := self.PERIOD.search(text):
            fields["start_date"], fields["end_date"] = m[1], m[2]
        if re.search(r"EUR|€", text):
            fields["currency"] = "EUR"
        elif m := re.search(r"\b(USD|CHF|GBP)\b", text):
            fields["currency"] = m[1]
        fields["milestones"] = [
            {"description": m[1].strip(), "date": m[2], "amount": m[3].strip()}
            for line in text.splitlines() if (m := self.MILESTONE.match(line.strip()))]
        return fields, ""


def build_engine(settings, name=None, model=None):
    name = name or settings["engine"]
    if name in ("ollama", "openai"):
        kind = OllamaEngine if name == "ollama" else OpenAIEngine
        return kind(settings[f"{name}_url"], model or settings[f"{name}_model"], int(settings["timeout_s"]),
                    settings["company_name"])
    if name == "rules":
        return RulesEngine()
    raise EngineError("Unknown reader.")


@lru_cache(maxsize=8)
def _read_models(engine, url, period):
    if engine == "openai":
        try:
            names = [m["id"] for m in ask("GET", url, "/v1/models", timeout=2).json()["data"]]
        except BAD_LIST:
            return []
    installed = ollama_list(url, timeout=2) or {}
    if engine == "ollama":
        names = installed
    return sorted(n for n in names if not is_remote(n, installed) and "embed" not in n)


def installed_models(settings, engine="ollama") -> list[str]:
    """Local models that the server offers. Empty if it is not running.

    The list is kept for up to 30 seconds (then the third argument changes), so that a server
    that does not answer delays one page and not every page.
    """
    return list(_read_models(engine, settings[f"{engine}_url"], int(time.monotonic() // 30)))
