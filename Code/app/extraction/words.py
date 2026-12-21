"""German and English words that tell what a value in an order means. Used by checks.py.

The lists are not complete. If a word is missing here, the person gets one hint less.
"""
import re


def words(pattern, flags=0):
    return re.compile(pattern, re.IGNORECASE | flags)


COMPANY = re.compile(r"(?<!\w)(?:[A-ZÄÖÜ][\w&.\-]*[ ]){1,5}(?:GmbH & Co\. KG|gGmbH|GmbH|AG|SE|KG|mbH|plc|Ltd\.?|Inc\.?|e\.V\.)(?!\w)")


def in_front(pattern):
    """The word itself, with at most three words between it and the value."""
    return words(rf"(?:{pattern})\S*(?:\s+\S+){{0,3}}$")


# Words in front of a value that show that it belongs to something else, as in "Ihr Angebot vom 06.04.2027".
_OTHER_PAPER = (r"angebot|offer|quot|proposal|rahmen(?:vertrag|vereinbarung|bestellung|auftrag)|framework|vorgänger|vorjahr"
                r"|previous|original|ersetzt|replaces")
_OTHER_DATE = in_front(rf"{_OTHER_PAPER}|druck|print|fassung|gespräch|meeting|gültig|valid|gewährleistung|warranty")
OTHER = {
    "po_number": in_front(rf"{_OTHER_PAPER}|kunden-?n|customer n|lieferant|vendor|supplier|banf|requisition|kostenstelle"
                          r"|cost cent|projekt-?n|project n"),
    "po_date": _OTHER_DATE, "start_date": _OTHER_DATE, "end_date": _OTHER_DATE,
    "client": in_front(r"versand|liefer|ship|deliver|spedition|supplier|vendor|ansprechpartner|contact"),
}
# What stands behind these words is the client.
CLIENT_LABEL = words(r"(?:Auftraggeber(?:in)?\s*:|Client\s*:|im Namen|für Rechnung|on behalf of)(?=([\s\S]{0,80}))")
BUYER = words(r"besteller|kunde\b|buyer|customer|ordered by")

# A label that the reader copied together with the title. Without a colon, only words that never start a title.
TITLE_LABEL = words(r"(?:(?:Projekt|Maßnahme|Vorhaben|Bezeichnung|Project(?: title)?|Subject|Re)\s*:"
                    r"|(?:Betreff|Thema|Gegenstand|Projekttitel|Projektbezeichnung)\b\s*:?"
                    r"|Projekt(?:nr\.?)?\s*\d{5,}\s*[-–:])\s*")
# No title ends with one of these.
UNFINISHED = words(r"(?:\b(?:und|oder|für|der|die|das|des|den|dem|eine[rsnm]?|zur?|zum|von|vom|mit|im|in|nach"
                   r"|and|for|of|the|to|with)|[-–&])$")

# Payment terms
DAYS = r"[\s\-]*(?:\(\w+\)\s*)?(?:Kalender|Werk|Arbeits|calendar |business )?(?:tage|days?\b)"
BEFORE_DAYS = r"(?:\bnet(?:to)?|(?:tage|days)\)?:?|ziel:?|terms?:?)\s*"
PAYING = words(r"zahl|rechnung|fällig|pay|invoice|\btage\s+(?:rein\s+)?netto|\bnet\b|due\b")
SKONTO_AFTER = words(r"\s*(?:mit|abzgl\.?|abzüglich|less|with|[-–/:=])?\s*\d+(?:[.,]\d+)?\s*%")  # "14 Tage 2 % Skonto"
SKONTO_BEFORE = words(r"(?:skonto|discount)[^\d.,;]{0,40}$")  # "2 % Skonto bei Zahlung in 14 Tagen"
AT_ONCE = words(r"(?:sofort|immediately|(?:up)?on receipt)[^.\n]{0,40}(?:zahlbar|fällig|payable|due)"
                r"|(?:zahlbar|fällig|payable|due)[^.\n]{0,20}(?:sofort|immediately|(?:up)?on receipt)")

# Amounts
NET = (r"(?:\bnetto|\bnet\b(?! \d{1,3}(?![\d.,]))|\bohne (?:MwSt|USt|Umsatzsteuer)|zzgl|zuzüglich|\+ ?(?:\d+ ?% ?)?(?:MwSt|USt|VAT)"
       r"|\bplus [\w% ]{0,12}VAT|\bex[ck]l)")
GROSS = r"(?:\bin[ck]l|\bbrutto|\bgross)"
EURO = r"(?:€|\bEUR)"
OTHER_CURRENCY = re.compile(r"\b(?:USD|CHF|GBP)\b|[$£]")
NO_VAT = words(r"reverse.charge|steuerschuldner\w*|\bohne (?:umsatz|mehrwert)steuer|steuerfrei|kleinunternehmer|tax.exempt|no vat")
# Whole lines, so that the warning can quote them
DISCOUNT = words(r"^(?!.*skonto)(?=.*\d).*(?:rabatt|nachlass|abzgl|abzüglich|discount).*$", re.MULTILINE)
OPTIONAL = words(r"^.*\b(?:eventual|optional|option\b|bedarfsposition).*$", re.MULTILINE)

# An order that changes an earlier one has old and new values.
CHANGED = words(r"\b(?:änderungs(?:bestellung|auftrag|datum)|bestelländerung|auftrags(?:änderung|erweiterung)\b"
                r"|nachtrag (?:nr|\d|zu|vom)|\d\. nachtrag|bisherige[rs]? (?:auftrags|bestell|netto|gesamt)|bisher\b.{0,20}\bneu\b"
                r"|neuer? (?:auftrags|bestell|gesamt)\w*(?:wert|summe)|(?:ändern|erweitern|erhöhen) wir"
                r"|change order|(?:order|contract) amendment|amendment (?:no|\d)|amended (?:purchase )?order"
                r"|revised (?:purchase )?order|new (?:order|contract|total) (?:value|amount)"
                r"|(?:ersetzt|replaces|supersedes) (?:(?:die|den|unsere|unseren|our|the) )?(?:\w+ )?(?:bestellung|auftrag|order))")

# Words that introduce a payment plan
PLAN = words(r"zahlungsplan|rechnungsplan|teilzahlung|teilbetr|teilrechnung|abschlag|\braten\b|\d\.\s*rate\b"
             r"|\brate\s+(?:fällig|termin|datum)|meilenstein|anzahlung|schlusszahlung|schlussrechnung|fakturierung"
             r"|projektfortschritt|milestone|instal+ment|payment (?:plan|schedule|due|date)|\bpayments\b|invoicing|invoice half")
