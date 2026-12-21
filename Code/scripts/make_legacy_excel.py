"""Create a synthetic "old project list" as exported from the previous system.

40 project rows with typical problems on purpose: mixed date and number formats,
an unknown project manager, a missing client, an impossible date and a duplicate.
"""
import random
from datetime import date, timedelta
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Font

OUT = Path(__file__).resolve().parents[1] / "samples" / "legacy_projects.xlsx"
CLIENTS = ["Stadtwerke Beispielstadt GmbH", "Samplehaven Logistics SE", "Landratsamt Musterkreis",
           "Placeholder Robotics AG", "Musterquell Getränke GmbH & Co. KG", "Demo Insurance Group plc",
           "Testwerk Maschinenbau GmbH", "Beispiel Textil AG", "Gemeinde Probedorf", "Fiktiva Pharma GmbH",
           "Klinikum Musterstadt gGmbH", "Hochschule Beispielburg"]
TOPICS = {
    "Strategy & Organisation": ["Strategieprozess 2030", "Reorganisation Vertrieb", "Nachfolgeplanung",
                                "Markteintritt Österreich", "Prozesslandkarte", "Post-Merger-Integration",
                                "Einkaufsstrategie", "Organisationsentwicklung"],
    "IT & Digitalisation": ["ERP-Auswahl", "Digitale Personalakte", "IT-Sicherheitskonzept", "Data-Warehouse-Konzept",
                            "Einführung Ticketsystem", "Cloud-Strategie", "Digitaler Rechnungseingang", "CRM-Ablösung"],
    "Energy & Sustainability": ["Energieaudit DIN EN 16247", "Nachhaltigkeitsbericht", "Photovoltaik-Machbarkeit",
                                "Klimaschutzkonzept", "Wärmeplanung", "Abfallkonzept", "Lieferketten-Check",
                                "Fuhrpark-Elektrifizierung"],
    "Public Sector & Funding": ["Fördermittelberatung", "Evaluation Förderprogramm", "Smart-City-Konzept",
                                "Vergabeunterstützung", "Bürgerbeteiligung", "Breitbandstudie",
                                "Haushaltskonsolidierung", "Standortanalyse"],
    "Training & Coaching": ["Führungskräftetraining", "Projektmanagement-Schulung", "Agile Coaching",
                            "Moderationstraining", "Onboarding-Programm", "Train the Trainer", "Teamentwicklung",
                            "Konfliktmanagement"],
}
PEOPLE = ["Ben Muster", "Clara Probe", "Ben Muster", "Clara Probe", "David Beispiel"]


def german(cents):
    return f"{cents // 100:,}".replace(",", ".") + f",{cents % 100:02d} €"


def main():
    rnd = random.Random(2027)
    book = Workbook()
    ws = book.active
    ws.title = "Projektliste"
    ws.append(["Projektliste Musterberg Beratung GmbH (synthetische Daten)"])
    ws.append([])
    years, past = list(range(2022, 2030)), list(range(2022, 2027))  # costs are known up to 2026
    ws.append(["Projekt-Nr.", "Projektname", "Kunde", "Projektleiter", "Bereich", "Status", "Beginn", "Ende",
               "Auftragswert (netto)", "Bestell-Nr.", *[f"Budget {y}" for y in years], *[f"Ist {y}" for y in past],
               "Bemerkung"])
    pay = book.create_sheet("Zahlungsplan")
    pay.append(["Projekt-Nr.", "Beschreibung", "Betrag (netto)", "Geplant am", "Rechnungs-Nr.", "Rechnungsdatum",
                "Fällig am", "Bezahlt am"])
    for sheet, row in ((ws, 3), (pay, 1)):
        for cell in sheet[row]:
            cell.font = Font(bold=True)

    pairs = [(area, topic) for i in range(8) for area, topics in TOPICS.items() for topic in [topics[i]]]
    invoice = 1000
    cutoff = date(2026, 12, 1)
    for n, (area, topic) in enumerate(pairs, 1):
        start = date(2022, 2, 1) + timedelta(days=int(n * 43.5))
        months = rnd.choice([4, 6, 9, 12, 14, 18, 24])
        end = start + timedelta(days=int(months * 30.4))
        value = rnd.randrange(80, 1600) * 100_00
        status = "abgeschlossen" if end < cutoff else "laufend"
        if n in (9, 27):
            status = "storniert"
        ref = f"P-{start.year}-{n:03d}"
        # Budget per calendar year by days, whole euros, rest into the last year
        days = {y: (min(end, date(y, 12, 31)) - max(start, date(y, 1, 1))).days + 1
                for y in range(start.year, end.year + 1)}
        split = {y: value * d // sum(days.values()) // 100 * 100 for y, d in days.items()}
        split[end.year] += value - sum(split.values())
        # Actual costs: 84 to 106 % of the budget for the days up to the cutoff, in whole euros
        done = {y: (min(end, cutoff, date(y, 12, 31)) - max(start, date(y, 1, 1))).days + 1 for y in days}
        actual = {y: split[y] * done[y] // d * (84 + (n * 5 + y) % 23) // 10000 * 100
                  for y, d in days.items() if done[y] > 0 and status != "storniert"}
        as_text = n % 4 == 0  # every fourth row was typed by hand
        row = [ref, topic, CLIENTS[(n * 5) % 12], PEOPLE[n % 5], area, status,
               start.strftime("%d.%m.%Y") if as_text else start, end.strftime("%d.%m.%Y") if as_text else end,
               german(value) if as_text else value / 100, f"B-{rnd.randrange(10000, 99999)}" if n % 3 else None,
               *[split.get(y, 0) / 100 or None for y in years], *[actual.get(y, 0) / 100 or None for y in past], None]
        if n == 7:
            row[3], row[-1] = "Erika Ehemalig", "Projektleiterin ausgeschieden"
        if n == 18:
            row[2] = None
        if n == 23:
            row[7] = "31.02.2026"
        if n == 31:
            row[0] = f"P-{date(2022, 2, 1) + timedelta(days=int(30 * 43.5)):%Y}-030"
        if n == 12:
            row[5] = "siehe Akte"
        ws.append(row)
        if status == "storniert" or n in (18, 23, 31):
            continue
        parts = rnd.choice([1, 2, 3])
        for i in range(parts):
            amount = value // parts // 100 * 100 if i < parts - 1 else value - (value // parts // 100 * 100) * (parts - 1)
            planned = start + (end - start) * (i + 1) / parts
            line = [ref, "Schlussrechnung" if i == parts - 1 else f"{i + 1}. Abschlag", amount / 100, planned]
            if planned < cutoff:
                invoice += 1
                issued = planned + timedelta(days=5)
                due = issued + timedelta(days=30)
                late = n in (21, 29, 34) and i == parts - 1
                paid = None if late or due > cutoff else due - timedelta(days=rnd.randrange(0, 12))
                line += [f"RE-{invoice}", issued, due, paid]
            pay.append(line)
    for sheet, widths in ((ws, [13, 32, 34, 18, 26, 14, 12, 12, 18, 12, *[13] * 13, 30]),
                          (pay, [13, 18, 15, 13, 14, 15, 13, 13])):
        for i, w in enumerate(widths):
            sheet.column_dimensions[chr(65 + i)].width = w
        for row in sheet.iter_rows():
            for cell in row:
                if cell.is_date:
                    cell.number_format = "dd.mm.yyyy"
                elif isinstance(cell.value, float):
                    cell.number_format = '#,##0.00'
    OUT.parent.mkdir(exist_ok=True)
    book.save(OUT)
    print(f"{len(pairs)} project rows and {pay.max_row - 1} payments written to {OUT}")


def branch_office():
    """A short second list with English headings, for showing the import live."""
    book = Workbook()
    ws = book.active
    ws.title = "Projects"
    for row in [
        ["Project no.", "Title", "Client", "Project manager", "Area", "Status", "Start", "End", "Contract value",
         "Budget 2026", "Budget 2027", "Budget 2028"],
        ["N-01", "Tourismuskonzept Nord", "Gemeinde Probedorf", "Clara Probe", "Public Sector & Funding", "active",
         date(2026, 9, 1), date(2027, 8, 31), 54000, 18000, 36000, None],
        ["N-02", "Abwasserstudie", "Stadtwerke Beispielstadt GmbH", "Ben Muster", "03", "active",
         "01.10.2026", "31.03.2027", "27.500,00 €", "13.750,00", "13.750,00", None],
        ["27.05.010", "Trainerausbildung", "Beispiel Textil AG", "Clara Probe", "05", "planned",
         date(2027, 2, 1), date(2028, 1, 31), 33000, None, 30250, 2750],
        ["N-04", "Innenstadtbefragung", "Gemeinde Probedorf", "Frank Unbekannt", "04", "active",
         date(2026, 11, 1), date(2027, 4, 30), 18900, 6300, 12600, None],
        ["N-05", "Hafenlogistik", "Samplehaven Logistics SE", "Ben Muster", "02", "active",
         date(2027, 6, 1), date(2026, 12, 1), 41000, None, 41000, None]]:
        ws.append(row)
    for cell in ws[1]:
        cell.font = Font(bold=True)
    for column, width in zip("ABCDEFGHIJKL", (12, 28, 32, 18, 26, 12, 12, 12, 16, 13, 13, 13)):
        ws.column_dimensions[column].width = width
    for row in ws.iter_rows(min_row=2):
        for cell in row:
            if cell.is_date:
                cell.number_format = "dd.mm.yyyy"
    book.save(OUT.with_name("branch_office_projects.xlsx"))


if __name__ == "__main__":
    main()
    branch_office()
