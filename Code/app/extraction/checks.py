"""Turn the copied strings into values and check them against the PDF.

A language model can invent a value that looks right, or copy a value that belongs to
something else. So each value must be found in the PDF text, net plus VAT must give a printed
total, and the words in front of a date or number must fit. Each failed check gives a warning at
its own field, and the person has to deal with each warning before saving.
"""
import re
from collections import Counter

from ..formats import DATE_RE, fmt_amount, fmt_date, fmt_eur, parse_money
from .document import MIN_TOTAL, PERIOD_RE, SLASH_RE, Document, amounts_in, read_money, squash
from .engines import MAX_CHARS, RulesEngine
from .pdf import locate
from .words import (AT_ONCE, BEFORE_DAYS, BUYER, CHANGED, CLIENT_LABEL, COMPANY, DAYS, DISCOUNT, EURO, GROSS, NET, NO_VAT, OPTIONAL,
                    OTHER, OTHER_CURRENCY, PAYING, PLAN, SKONTO_AFTER, SKONTO_BEFORE, TITLE_LABEL, UNFINISHED)

LABELS = {"po_number": "PO number", "po_date": "PO date", "client": "Client", "title": "Project title",
          "contract": "Contract value (net)", "start_date": "Start", "end_date": "End",
          "payment_days": "Payment terms (days)"}
SOURCE = {"client": "client_name", "title": "project_title", "contract": "net_amount"}
DATES = ("po_date", "start_date", "end_date")
REQUIRED = {"client", "title", "contract", "start_date", "end_date"}
VAT_RATES = {19, 7}  # Germany; the rate that the reader returned is tried as well


def parse_percent(raw):
    found = re.findall(r"(\d{1,3}(?:[.,]\d{1,2})?)\s*%", raw or "") or re.findall(r"^\s*(\d{1,2}(?:[.,]\d+)?)\s*$", raw or "")
    return float(found[0].replace(",", ".")) if len(found) == 1 else None


# --- one function per field: the value, and how it is printed in the PDF ("" if it is not) -------

def read_number(doc, raw, warn):
    whole = doc.whole(raw)
    if whole != raw:
        warn("po_number", f"The PDF breaks this number over two lines. “{raw}” was completed.")
    elif 0 < len(raw) < 3:
        warn("po_number", f"“{raw}” is very short for an order number.")
    return whole, whole if doc.contains(whole, number=True) else ""


def read_date(doc, key, raw, warn):
    value = doc.day(doc.whole(raw), end=key == "end_date") or ""
    if key == "po_date" and value in doc.starts and value not in doc.dates:
        warn(key, f"The PDF gives only “{doc.starts[value]}”. Please enter the day.")
        return "", ""
    if value in doc.unclear:
        example = SLASH_RE.search(doc.text)[0]
        warn(key, f"“{example}” can mean day/month or month/day. This date was read as {fmt_date(value)}.")
        return value, raw
    return value, doc.dates.get(value) or {"start_date": doc.starts, "end_date": doc.ends}.get(key, {}).get(value, "")


def read_client(doc, raw, company, warn):
    name = raw if doc.contains(raw) else raw.split(",")[0]  # some models add the address
    if not name or (company and squash(company) in squash(name)):
        top = COMPANY.match(doc.text)  # a letter starts with its sender
        if top and squash(top[0]) not in squash(company):
            why = f"{company} is our own company" if name else "The reader did not name a client"
            warn("client", f"{why}, so the name at the top of the PDF was entered. Is this the client?")
            return top[0], top[0]
        if name:
            warn("client", f"{company} is our own company. The client is the one who sent the order.")
    return name, name if name and doc.contains(name) else ""


def read_title(doc, raw, warn):
    label = TITLE_LABEL.match(raw)
    title = (raw[label.end():] if label else raw).strip(" „“”\"‚‘’'»«") or raw
    for block in doc.columns:
        for line, below in zip(block, block[1:]):
            ends_here = squash(line).endswith(squash(title)) or (len(line) > 5 and squash(title).endswith(squash(line)))
            if title and ends_here and (below[0].islower() or UNFINISHED.search(title)):
                warn("title", f"The title may go on in the next line of the PDF: “{below[:60]}”. Please complete it.")
    return title, title if title and doc.contains(title) else ""


def read_days(doc, raw, warn):
    # "14 Tage 2 % Skonto, 30 Tage netto" means 30 days
    m = re.search(r"(\d{1,3})\s*(?:Tagen?|days)?\s*(?:rein\s*)?(?:netto|net\b|ohne Abzug)", raw, re.IGNORECASE)
    m = m or re.fullmatch(r"\D*(\d{1,3})(?![\d.,]*\d)\D*", raw)
    at_once = AT_ONCE.search(doc.text)
    if at_once and (not m or m[1] == "0"):
        if not raw:
            warn("payment_days", f"The PDF says “{' '.join(at_once[0].split())}”. This was read as 0 days.")
        return "0", at_once[0]
    if not m:
        return "", ""
    spots = list(re.finditer(rf"(?<![\d.,]){m[1]}{DAYS}|{BEFORE_DAYS}{m[1]}\b(?![.,]?\d)", doc.text, re.IGNORECASE))
    if cash_discount(doc, spots):
        warn("payment_days", f"In the PDF, {m[1]} days is the limit for a cash discount. Please enter the normal payment term.")
    elif spots and not any(PAYING.search(doc.text, max(s.start() - 150, 0), s.end() + 60) for s in spots):
        warn("payment_days", f"“{spots[0][0]}” does not stand near a word about payment. Is it the payment term?")
    return m[1], spots[0][0] if spots else ""


def cash_discount(doc, spots):
    """'14 Tage 2 % Skonto' and 'Skonto bei Zahlung in 14 Tagen' are not the payment term."""
    return bool(spots) and all(SKONTO_AFTER.match(doc.text, s.end()) or
                               SKONTO_BEFORE.search(doc.text, max(s.start() - 60, 0), s.start()) for s in spots)


# --- checks that look at more than one value ---------------------------------------------------

def check_amount(doc, fields, warn):
    """The net amount in cents. Net plus VAT must give a total that is printed in the PDF."""
    raw = fields.get("net_amount", "")
    net, gross, vat = read_money(raw), read_money(fields.get("gross_amount")), parse_percent(fields.get("vat_rate"))
    totals = doc.totals(VAT_RATES | ({vat} if vat and 5 <= vat <= 27 else set()))
    fitting = [n for n, total in totals.items() if gross and abs(total - gross) <= 2]
    no_vat = NO_VAT.search(doc.text)
    other = OTHER_CURRENCY.search(fields.get("currency", "")) or (not re.search(EURO, doc.text) and OTHER_CURRENCY.search(doc.text))
    if other:
        warn("contract", f"The order is in {other[0]}. The register works in euros only.")

    read = f"The reader returned “{raw}”." if raw else "The reader returned no net amount."
    planned = sum(read_money(m["amount"]) or 0 for m in fields.get("milestones", []))
    if planned in totals and planned > (net if net in totals else 0):
        warn("contract", f"{read} But the payments add up to {fmt_eur(planned)}, and the PDF shows a total for this amount,"
                         " so it was entered.")
        return planned
    if len(fitting) == 1 and fitting[0] != net:
        warn("contract", f"{read} But only {fmt_eur(fitting[0])} plus VAT gives the total of {fmt_eur(gross)} in the PDF,"
                         " so that amount was entered.")
        return fitting[0]
    if net is None and gross and no_vat:
        warn("contract", f"The order says “{no_vat[0]}”, so the total of {fmt_eur(gross)} was entered as the net amount.")
        return gross
    if gross and not no_vat and net in (None, gross) and gross in doc.marked(GROSS):
        warn("contract", f"The PDF gives only an amount with VAT ({fmt_eur(gross)}). Please enter the net amount.")
        return None
    if net is None:
        warn("contract", f"{read} This is not a valid value." if raw else missing("contract", doc))
    elif net not in doc.amounts:
        warn("contract", "This value does not appear in the PDF. The reader may have made it up.")
    elif net in totals:
        if max(totals) > net:
            warn("contract", f"The PDF shows several totals, also {fmt_eur(max(totals))} net. Which one was ordered?")
    elif not (two_vat_rates(doc, net, gross) or (no_vat and net == gross) or only_net_amount(doc, net)):
        if gross and vat is not None and gross != net:
            warn("contract", f"Net plus {vat:g} % VAT is {fmt_eur(round(net * (100 + vat) / 100))}, "
                             f"but the gross amount read is {fmt_eur(gross)}. Please check the PDF.")
        warn("contract", "The PDF shows no matching total with VAT. Please check that this is the net amount of the whole order.")
    return net


def only_net_amount(doc, net):
    """No total with VAT is printed, but this is the only amount marked as net, and no amount in euros is larger."""
    return doc.marked(NET) == {net} and net >= max(doc.marked(EURO), default=0)


def two_vat_rates(doc, net, gross):
    """19 % on one printed part and 7 % on the rest."""
    return bool(gross) and any(net - part in doc.amounts and abs(round(part * 1.19 + (net - part) * 1.07) - gross) <= 2
                               for part in doc.amounts if 0 < part < net)


def check_discount_and_options(doc, net, warn):
    discounts = list(DISCOUNT.finditer(doc.text))
    if net and discounts and net not in amounts_in(doc.text[discounts[-1].start():]):
        warn("contract", f"The order gives a discount: “{discounts[-1][0].strip()[:80]}”. Is this the amount after the discount?")
    for line in OPTIONAL.findall(doc.text):
        if max(amounts_in(line), default=0) >= MIN_TOTAL:
            warn("contract", f"The order lists optional items: “{line.strip()[:80]}”. Is this the amount without them?")


def check_client(doc, client, company, warn):
    """Several companies in one order: who is the client? Returns the name to enter."""
    named = [(m[0] + m[1], COMPANY.search(m[1])[0]) for m in CLIENT_LABEL.finditer(doc.text) if COMPANY.search(m[1])]
    named = [(quote, name) for quote, name in named if squash(name) not in squash(company)]
    if any(squash(client) in squash(name) for _, name in named):
        return client
    for quote, name in named[:1]:
        label = " ".join(quote.split(name)[0].split())
        warn("client", f"The reader returned “{client}”. But the PDF says “{label} {name}”, so that name was entered.")
        return name
    if any(BUYER.search(label) for label in doc.labels(client)):
        return client
    others = {" ".join(o.split()) for o in COMPANY.findall(doc.text)}
    others = {o for o in others if not any(n and (squash(n) in squash(o) or squash(o) in squash(n)) for n in (company, client))}
    if others and squash(client) not in squash("".join(doc.text.splitlines()[:3])):  # not in the letterhead
        warn("client", f"The order names other companies too: {', '.join(sorted(others)[:3])}. Is this the client?")
    return client


def check_period(doc, values, warn):
    """The whole project counts, not its first phase."""
    ranges = {days: text for days, (text, label) in doc.ranges.items()
              if all(days) and not OTHER["end_date"].search(label)}
    if len(ranges) == 1 and not values["start_date"] and not values["end_date"]:
        [((values["start_date"], values["end_date"]), text)] = ranges.items()
        for key in ("start_date", "end_date"):
            warn(key, f"The reader returned no valid date. The only period in the PDF is “{text}”, so it was entered.", True)
    for (start, end), text in ranges.items():
        if values["start_date"] and start < values["start_date"]:
            warn("start_date", f"The PDF also gives the period “{text}”, which starts earlier.")
        if values["end_date"] and end > values["end_date"]:
            warn("end_date", f"The PDF also gives the period “{text}”, which ends later.")
    if values["start_date"] and values["end_date"] and values["end_date"] < values["start_date"]:
        warn("end_date", "The end date is before the start date.")


def belongs_elsewhere(doc, key, printed):
    """The words in front of a value if they name something else, as in 'Ihr Angebot vom 06.04.2027'."""
    labels = doc.labels(printed)
    return labels[0] if labels and all(OTHER[key].search(label) for label in labels) else ""


def second_opinion(doc, values, warn):
    """The offline rules search for labels such as 'Bestellnummer:'. If they find another value, a person should look."""
    found = RulesEngine().extract(doc.text)[0]
    for key in ("po_number", "po_date", "payment_days"):
        raw = found[key]
        value = doc.day(raw) if key == "po_date" and raw else raw
        if not value or value == values[key] or (key in OTHER and belongs_elsewhere(doc, key, raw)):
            continue
        if key == "payment_days" and cash_discount(doc, list(re.finditer(rf"\b{raw}{DAYS}", doc.text, re.IGNORECASE))):
            continue
        if values[key]:
            warn(key, f"The PDF also gives “{raw}” with a matching label. Which one is right?")
        else:
            warn(key, f"The reader returned no valid value. “{raw}” stands after a matching label, so it was entered.", True)
            values[key] = value


def check_reused_dates(doc, values, payments, warn):
    """A date that is printed once cannot be the answer for two fields."""
    days = [p["planned_date"] for p in payments]
    used = Counter([values[key] for key in DATES] + days)
    printed = Counter(doc.day(raw) for raw in DATE_RE.findall(doc.text))
    fields = {key: [values[key]] for key in DATES} | {"milestones": days}
    if (values["start_date"], values["end_date"]) in doc.ranges:  # printed together, so these two are right
        del fields["start_date"], fields["end_date"]
    for key, own in fields.items():
        for day in own:
            if day and used[day] > printed[day] > 0:
                warn(key, f"The reader used {fmt_date(day)} for {used[day]} fields, but the PDF does not print it that often.")


def missing(key, doc):
    part = " The order is long, and an AI reader gets only its beginning and end." if len(doc.text) > MAX_CHARS else ""
    return "Not found in the PDF." + part + (" Please enter it." if key in REQUIRED else
                                             " If it stays empty, 30 days are used." if key == "payment_days" else "")


# --- payment schedule ----------------------------------------------------------------------------

def read_payments(doc, entries, net, warn):
    entries = [m for m in entries if "skonto" not in m["description"].casefold()]  # a discount is not an instalment
    if len(entries) > 1 and sum(read_money(m["amount"]) or 0 for m in entries) == 100_00:
        entries = [m | {"amount": f"{m['amount'].strip(' %')} %"} for m in entries]  # 30, 40 and 30 are percentages
    payments = []
    for number, m in enumerate(entries, 1):
        raw, day, notes = m["amount"], doc.day(m["date"], end=True), []
        percent = parse_percent(raw) if "%" in raw else None
        cents = round(net * percent / 100) if percent is not None and net else read_money(raw)
        if percent is not None and net:
            notes.append(f"{percent:g} % of the net amount")
        shown = cents in doc.amounts if percent is None else re.search(rf"(?<![\d.,]){percent:g}\s*%", doc.text.replace(",", "."))
        if not cents or not shown:
            notes.append("Amount not found in the PDF")
        if not day:
            notes.append("No clear date")
        elif day in doc.unclear:
            notes.append("Day and month may be swapped")
        elif day not in doc.dates and day not in doc.ends:
            notes.append("Date not found in the PDF")
        elif day not in doc.dates:
            notes.append(f"Last day of “{doc.ends[day]}”")
        name = m["description"]
        if not re.search(r"[^\W\d]{3}", re.sub(r"(?i)euro?|netto|net", "", name)):
            name = f"Instalment {number}"  # the reader repeated the amount instead of naming the payment
        payments.append({"description": name, "planned_date": day or "",
                         "amount": fmt_amount(cents) if cents else "", "note": ". ".join(notes)})
    return check_payments(doc, payments, net, warn)


def payment_plan(doc):
    """The place in the PDF that looks like a payment plan: a typical word with an amount and a date close behind it."""
    for m in PLAN.finditer(doc.text):
        near = doc.text[m.start():m.end() + 150]
        if re.search(r"%|€|EUR|[.,]\d\d\b", near) and (DATE_RE.search(near) or PERIOD_RE.search(near)):
            return " ".join(near.split())[:60]
    return ""


def check_payments(doc, payments, net, warn):
    days, plan = [p["planned_date"] for p in payments if p["planned_date"]], payment_plan(doc)
    if payments and not plan:
        # Ordered items have no payment dates. Their dates are all the same, or the first day of a period ("01.11.2027 bis ...").
        if len(days) > 1 and (len(set(days)) == 1 or set(days) <= {start for start, _ in doc.ranges}):
            warn("milestones", "The reader returned ordered items as payments. They were left out, because the order mentions no"
                               " payment plan.")
            return []
        warn("milestones", "The order does not mention a payment plan. These may be ordered items.")
    if plan and not payments:
        warn("milestones", f"The PDF mentions payments (“{plan}”), but none were read. Please add them.")
    if len(days) != len(set(days)):
        warn("milestones", "Several payments have the same date. These may be ordered items, not payments.")
    total, notes = sum(parse_money(p["amount"]) or 0 for p in payments), " ".join(p["note"] for p in payments)
    if payments and net and total != net:
        warn("milestones", f"The payments add up to {fmt_eur(total)}, the net amount is {fmt_eur(net)}.")
    if "not found" in notes or "No clear" in notes:
        warn("milestones", "Some payments could not be matched with the PDF.")
    if "swapped" in notes:
        warn("milestones", "The payment dates can mean day/month or month/day. Please check them.")
    return payments


# --- all together ----------------------------------------------------------------------------------

def review(fields, text, pages, company="") -> dict:
    """Return what the confirmation screen needs: values, warnings and positions."""
    doc = Document(text, pages)
    values, warnings, places = dict.fromkeys(LABELS, ""), {}, {}

    def warn(key, message, replace=False):
        if replace or key not in warnings:  # otherwise the first warning of a field stays, it is the most important one
            warnings[key] = message

    net = check_amount(doc, fields, warn)
    check_discount_and_options(doc, net, warn)
    for key in LABELS:
        raw = fields.get(SOURCE.get(key, key), "").strip()
        if key == "contract":
            value, printed = fmt_amount(net) if net is not None else "", doc.amounts.get(net, "")
        elif key in DATES:
            value, printed = read_date(doc, key, raw, warn)
        elif key == "client":
            value, printed = read_client(doc, raw, company, warn)
        else:
            value, printed = {"po_number": read_number, "title": read_title, "payment_days": read_days}[key](doc, raw, warn)
        values[key] = value
        if printed:
            places[key] = locate(pages, printed) or locate(pages, raw)
        if not raw:
            warn(key, missing(key, doc))
        elif not value:
            warn(key, f"The reader returned “{raw}”, which is not a valid value.")
        elif not printed:
            warn(key, "This value does not appear in the PDF. The reader may have made it up.")
        elif key in OTHER and (label := belongs_elsewhere(doc, key, printed)):
            warn(key, f"The reader returned “{raw}”. In the PDF this stands after “{label[-60:]}”, so it was not entered.")
            values[key] = ""
    if values["client"]:
        values["client"] = check_client(doc, values["client"], company, warn)
    check_period(doc, values, warn)
    second_opinion(doc, values, warn)
    milestones = read_payments(doc, fields.get("milestones", []), net, warn)
    check_reused_dates(doc, values, milestones, warn)

    if changed := CHANGED.search(text[:3000]):  # further down, such words belong to the general terms
        warn("special", f"This order changes an earlier one (“{changed[0]}”)."
                        " Please check that dates, amount and payments are the new ones.")
    hidden = " ".join(p["hidden"] for p in pages if p["hidden"])[:2000]
    if hidden:
        warn("hidden", "This PDF contains text that a person cannot see, or text printed over other text.")
    return {"values": values, "milestones": milestones, "warnings": warnings, "places": places,
            "raw": fields, "text": text, "page_count": len(pages),
            "hidden": hidden,
            "extras": any(p.get("extras") for p in pages)}


# Warnings about the whole document, each with its own box to tick ("long" only in orders read by older versions)
DOCUMENT = ("hidden", "long", "special")


def payment_rows(form):
    """The payment lines of the confirmation form, without empty ones."""
    rows = [dict(zip(("description", "planned_date", "amount"), r))
            for r in zip(form.getlist("m_description"), form.getlist("m_date"), form.getlist("m_amount"))]
    return [r for r in rows if any(v.strip() for v in r.values())]


def show_payments(rows) -> str:
    return "; ".join(f"{r['description']} {fmt_date(r['planned_date'])} {r['amount']}" for r in rows)


def compare(result, submitted) -> list[tuple[str, str, str]]:
    """What the person changed: (label, value read, value confirmed)."""
    changes = []
    for key, label in LABELS.items():
        read, confirmed = result["values"][key], str(submitted.get(key) or "").strip()
        same = (parse_money(read) == parse_money(confirmed)) if key == "contract" and confirmed else read == confirmed
        if not same:
            changes.append((label, read, confirmed))
    return changes
