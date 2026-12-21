"""Create 15 more synthetic purchase orders that nobody has tuned the reader on (the exam set).

They stand for what a consulting company with about 30 people receives in a normal year.
The answers (expected.json) were fixed before any reader ran, with one rule: what would a
careful clerk register? "" or [] means that the order does not say it.
If the prompt or the checks are ever changed because of these orders, they are no longer an exam.

All companies, people, numbers and addresses are invented.
"""
import json
from pathlib import Path

import make_sample_pdfs as base
from make_sample_pdfs import BODY, EXPECTED, RIGHT, SERIF, SMALL, SUPPLIER, build, expect, grid, heading, p, plain
from reportlab.lib import colors
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import PageBreak, Spacer, Table

OUT = Path(__file__).resolve().parents[1] / "samples" / "purchase_orders_unseen"
base.OUT = OUT  # build() writes into this folder

FINE = ParagraphStyle("fine", parent=BODY, fontSize=7.5, leading=9.8, spaceAfter=5)
TYPED = ParagraphStyle("typed", parent=BODY, fontName="Courier", fontSize=9.5, leading=13)
TIMES = ParagraphStyle("times", parent=SERIF, fontSize=10.5, leading=14.5, spaceAfter=7)
ADDRESS = "Musterberg Beratung GmbH, Probeweg 12, 99999 Musterberg"


def gap(points=10):
    return Spacer(1, points)


def boxed(rows, widths, font="Helvetica", size=9, head=False, right=()):
    """A form with a line around every cell."""
    style = [("FONT", (0, 0), (-1, -1), font, size), ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#555555")),
             ("VALIGN", (0, 0), (-1, -1), "TOP"), ("TOPPADDING", (0, 0), (-1, -1), 4),
             ("BOTTOMPADDING", (0, 0), (-1, -1), 5)]
    style += [("ALIGN", (c, 0), (c, -1), "RIGHT") for c in right]
    if head:
        style += [("FONT", (0, 0), (-1, 0), font + "-Bold", size),
                  ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e6e6e6"))]
    return Table(rows, colWidths=[w * mm for w in widths], hAlign="LEFT", style=style)


def sums(rows, font="Helvetica", size=9.5):
    """Totals at the right edge, the last line in bold."""
    return Table(rows, colWidths=[60 * mm, 36 * mm], hAlign="RIGHT", style=[
        ("FONT", (0, 0), (-1, -1), font, size), ("FONT", (0, -1), (-1, -1), font + "-Bold", size),
        ("ALIGN", (1, 0), (1, -1), "RIGHT"), ("LINEABOVE", (0, -1), (-1, -1), 0.6, colors.black)])


def side_by_side(left, right, widths=(95, 75)):
    """Two columns, for example the address on the left and the references on the right."""
    return Table([[left, right]], colWidths=[w * mm for w in widths], hAlign="LEFT", style=[
        ("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0)])


def u01():
    name = "U01_DE_company.pdf"
    build(name, [
        heading("Ohlenwerth Fördertechnik GmbH", 15, "#20406a"), gap(6),
        side_by_side(
            [p("Ohlenwerth Fördertechnik GmbH · Industriering 22 · 99871 Ohlenwerth", SMALL), gap(6),
             *[p(line) for line in SUPPLIER]],
            plain([["Bestellnummer", "4500231876"], ["Datum", "18.01.2027"], ["Lieferantennr.", "102447"],
                   ["Einkäuferin", "Frau Kettelbrink"], ["Telefon", "030 23125-118"],
                   ["Ihr Angebot", "A-2026-188 vom 08.12.2026"]], [28, 47])),
        gap(14), heading("Bestellung", 15, "#20406a"),
        p("Betreff: <b>Kennzahlensystem für die Fertigung</b>"), p("Leistungszeitraum: 01.03.2027 – 31.10.2027"), gap(8),
        p("Sehr geehrte Damen und Herren, wir bestellen auf Grundlage unserer Allgemeinen Einkaufsbedingungen:"), gap(8),
        grid([["Pos.", "Bezeichnung", "Menge", "Einheit", "Preis/Einheit", "Nettowert EUR"],
              ["00010", "Aufnahme Ist-Prozesse", "10", "Tag", "1.180,00", "11.800,00"],
              ["00020", "Konzept und Datenmodell", "14", "Tag", "1.180,00", "16.520,00"],
              ["00030", "Einführung, Schulung Schichtleitung", "12", "Tag", "1.180,00", "14.160,00"]],
             [15, 62, 16, 18, 27, 32], head="#20406a", align_right=(2, 4, 5)), gap(8),
        sums([["Gesamtnettowert", "42.480,00 EUR"], ["Mehrwertsteuer 19,00 %", "8.071,20 EUR"],
              ["Gesamtbetrag", "50.551,20 EUR"]]), gap(12),
        plain([["Zahlungsbedingungen", "30 Tage netto nach Rechnungseingang"],
               ["Abrechnung", "monatlich nach geleisteten Tagen mit Tätigkeitsnachweis"],
               ["Kontierung", "Kostenstelle 7310, Sachkonto 677000"],
               ["Rechnung an", "rechnung@ohlenwerth.example"]], [40, 125]), gap(10),
        p("Bitte bestätigen Sie diese Bestellung innerhalb von 5 Arbeitstagen. Diese Bestellung wurde maschinell "
          "erstellt und ist ohne Unterschrift gültig."), gap(16),
        p("Geschäftsführung: Dr. Ilse Ohlenwerth, Bernd Kettelbrink · Amtsgericht Ohlenwerth HRB 00117 · "
          "USt-IdNr. DE000000000 · Sparkasse Ohlenwerth IBAN DE00 0000 0000 0000 0000 00", SMALL),
    ])
    expect(name, "4500231876", "2027-01-18", "Ohlenwerth Fördertechnik GmbH", "Kennzahlensystem für die Fertigung",
           4248000, "2027-03-01", "2027-10-31", "30")


def u02():
    name = "U02_DE_municipality.pdf"
    build(name, [
        heading("Stadt Ellernried", 18, "#7a1f1f", "Times-Bold"), p("Hauptamt – Zentrale Vergabestelle", TIMES),
        side_by_side(
            [p("Stadt Ellernried, Marktplatz 1, 99868 Ellernried", SMALL), gap(6), *[p(x, TIMES) for x in SUPPLIER]],
            plain([["Auskunft erteilt:", "Herr Immelrath"], ["Zimmer:", "214"], ["Telefon:", "0221 4710-214"],
                   ["Aktenzeichen:", "10.4-027/26"], ["Datum:", "22.02.2027"]], [32, 43])),
        gap(10), p("<b>Zuschlagserteilung</b>", TIMES),
        plain([["Maßnahme:", "Organisationsuntersuchung Bürgerservice"], ["Vergabenummer:", "2026-UV-31"],
               ["Auftragsnummer:", "10-2027-0046 (bitte auf allen Rechnungen angeben)"]], [36, 125]), gap(8),
        p("Sehr geehrte Damen und Herren,", TIMES),
        p("auf Ihr Angebot vom 29.01.2027 erteile ich Ihnen hiermit im Namen der Stadt Ellernried den Zuschlag. "
          "Die Auftragssumme beträgt 58.900,00 EUR zuzüglich 19 % Umsatzsteuer in Höhe von 11.191,00 EUR, "
          "insgesamt also 70.091,00 EUR.", TIMES),
        p("Vertragsbestandteile sind in dieser Reihenfolge: dieses Schreiben, die Besonderen Vertragsbedingungen "
          "(Anlage), die Leistungsbeschreibung vom 11.12.2026, Ihr Angebot und die VOL/B.", TIMES),
        p("Bitte senden Sie mir die beigefügte Zweitschrift unterschrieben zurück und benennen Sie Ihre "
          "Projektleitung.", TIMES), gap(8),
        p("Mit freundlichen Grüßen<br/>Im Auftrag<br/><br/>Immelrath", TIMES), PageBreak(),
        heading("Anlage: Besondere Vertragsbedingungen", 13, "#7a1f1f", "Times-Bold"),
        p("<b>1. Ausführungsfristen</b><br/>Beginn der Ausführung: 15.03.2027. Vollendung der Leistung: 17.12.2027.", TIMES),
        p("<b>2. Abschlagszahlungen und Schlusszahlung</b>", TIMES),
        boxed([["Zahlung", "Voraussetzung", "Termin", "Betrag netto"],
               ["1. Abschlag", "Zwischenbericht liegt vor", "30.06.2027", "20.000,00 EUR"],
               ["2. Abschlag", "Workshops durchgeführt", "30.09.2027", "20.000,00 EUR"],
               ["Schlusszahlung", "Abschlussbericht abgenommen", "17.12.2027", "18.900,00 EUR"]],
              [34, 62, 30, 36], "Times-Roman", 10, right=(3,)), gap(6),
        p("Zahlungen erfolgen innerhalb von 30 Tagen nach Eingang einer prüffähigen Rechnung.", TIMES),
        p("<b>3. Rechnungsstellung</b><br/>Rechnungen sind als XRechnung über das Landesportal einzureichen. "
          "Leitweg-ID: 00000046-0001-27.", TIMES),
        p("<b>4. Verschwiegenheit und Datenschutz</b><br/>Der Auftragnehmer verpflichtet alle eingesetzten Personen "
          "auf das Datengeheimnis. Unterlagen sind spätestens zwei Jahre nach Vertragsende zu löschen.", TIMES),
        p("<b>5. Vertragsstrafe</b><br/>Bei schuldhafter Überschreitung der Vollendungsfrist beträgt die "
          "Vertragsstrafe 0,1 % der Auftragssumme je Werktag, höchstens 5 %.", TIMES),
        p("<b>6. Kündigung</b><br/>Die Stadt kann den Vertrag mit einer Frist von vier Wochen zum Monatsende kündigen.", TIMES),
    ])
    expect(name, "10-2027-0046", "2027-02-22", "Stadt Ellernried", "Organisationsuntersuchung Bürgerservice", 5890000,
           "2027-03-15", "2027-12-17", "30",
           milestones=[("2027-06-30", 2000000), ("2027-09-30", 2000000), ("2027-12-17", 1890000)])


def u03():
    name = "U03_EN_company.pdf"
    build(name, [
        side_by_side([heading("Corvannis Medical Devices GmbH", 13, "#0c5c56"), p("Lindenallee 90, 99862 Feldmarken", SMALL)],
                     [p("<b>PURCHASE ORDER</b>", RIGHT), p("CMD-PO-20318", RIGHT)]), gap(10),
        boxed([["Order date", "Buyer", "Vendor no.", "Your quotation"],
               ["12-Apr-2027", "Jonas Widderkamp", "V-3390", "Q-27-041 of 30-Mar-2027"]], [35, 45, 35, 55], head=True),
        gap(8),
        boxed([["Vendor", "Bill to"],
               ["Musterberg Beratung GmbH\nProbeweg 12\n99999 Musterberg",
                "Corvannis Medical Devices GmbH\nAccounts Payable\nLindenallee 90, 99862 Feldmarken"]], [85, 85], head=True),
        gap(10), p("<b>Description of services:</b> Supplier Qualification Programme"),
        p("<b>Performance period:</b> 19-Apr-2027 to 17-Dec-2027"), gap(8),
        boxed([["Line", "Service", "Qty", "Unit price", "Amount (EUR)"],
               ["1", "Programme set-up", "1", "7,900.00", "7,900.00"],
               ["2", "Supplier audit incl. report", "8", "2,450.00", "19,600.00"],
               ["3", "Training for purchasing team", "2", "1,850.00", "3,700.00"]],
              [14, 78, 14, 30, 34], head=True, right=(2, 3, 4)), gap(6),
        sums([["Total net", "31,200.00"], ["VAT 19 %", "5,928.00"], ["Total gross (EUR)", "37,128.00"]]), gap(10),
        p("<b>Payment terms:</b> net 45 days from date of receipt of invoice"),
        p("<b>Invoicing plan (net):</b>"), gap(4),
        boxed([["No.", "Invoice on", "Amount (EUR)"], ["1", "30-Jun-2027", "12,400.00"],
               ["2", "30-Sep-2027", "9,400.00"], ["3", "17-Dec-2027", "9,400.00"]], [14, 40, 40], head=True, right=(2,)),
        gap(10),
        p("The vendor shall keep all product information confidential. The PO number must appear on every invoice; "
          "invoices without it will be returned. Corvannis general terms of purchase (rev. 2025-01) apply.", FINE),
    ])
    expect(name, "CMD-PO-20318", "2027-04-12", "Corvannis Medical Devices GmbH", "Supplier Qualification Programme",
           3120000, "2027-04-19", "2027-12-17", "45",
           milestones=[("2027-06-30", 1240000), ("2027-09-30", 940000), ("2027-12-17", 940000)])


def u04():
    name = "U04_DE_hospital.pdf"
    build(name, [
        heading("Kreisklinik Dornwiesen gGmbH", 16, "#00587c"),
        p("Abteilung Einkauf und Logistik · Klinikstraße 40 · 99857 Dornwiesen", SMALL), gap(14),
        *[p(x) for x in SUPPLIER], gap(12),
        Table([["Bestell-Nr. EK-27-00913", "Dornwiesen, 09.03.2027"]], colWidths=[85 * mm, 85 * mm], hAlign="LEFT",
              style=[("FONT", (0, 0), (-1, -1), "Helvetica-Bold", 11), ("ALIGN", (1, 0), (1, 0), "RIGHT"),
                     ("LINEBELOW", (0, 0), (-1, 0), 1, colors.HexColor("#00587c")), ("LEFTPADDING", (0, 0), (-1, -1), 0)]),
        gap(12), p("<b>Notfallkonzept IT-Ausfall</b>"), gap(4),
        p("Sehr geehrte Frau Beispiel,"), gap(4),
        p("vielen Dank für Ihr Angebot Nr. 2027-022, das bis zum 31.03.2027 gültig ist. Wir bestellen die darin "
          "beschriebenen Leistungen zum Festpreis:"), gap(6),
        p("– Analyse der kritischen Abläufe in Notaufnahme, OP und Labor<br/>– Erstellung der Ausfall- und "
          "Wiederanlaufpläne<br/>– Zwei Notfallübungen mit Auswertung"), gap(10),
        plain([["Termin:", "Beginn nach Abstimmung mit der IT-Leitung, Abschluss spätestens 29.10.2027"],
               ["Festpreis netto:", "24.650,00 €"], ["19 % MwSt.:", "4.683,50 €"], ["Festpreis brutto:", "29.333,50 €"],
               ["Zahlung:", "21 Tage nach Rechnungseingang ohne Abzug, eine Rechnung nach Abschluss"],
               ["Kostenstelle:", "90210"]], [36, 130]), gap(10),
        p("Für den Zugang zu den Stationen melden Sie sich bitte am Empfang. Externe Mitarbeitende benötigen einen "
          "Nachweis über den Masernschutz."), gap(12),
        p("Mit freundlichen Grüßen"), gap(6), p("i. V. Theodor Lampenbrink<br/>Leiter Einkauf, Telefon 069 90009-340"), gap(20),
        p("Kreisklinik Dornwiesen gGmbH · Geschäftsführerin Dr. Runa Ebelwein · Amtsgericht Dornwiesen HRB 00384 · "
          "Steuernummer 000/000/00000", SMALL),
    ])
    expect(name, "EK-27-00913", "2027-03-09", "Kreisklinik Dornwiesen gGmbH", "Notfallkonzept IT-Ausfall", 2465000,
           "", "2027-10-29", "21")


def u05():
    name = "U05_DE_foundation.pdf"
    build(name, [
        heading("Adelheid-Kornblum-Stiftung", 17, "#4b3a66", "Times-Italic"),
        p("Gartenweg 7 · 99854 Talbrunn · Telefon 040 66969-12 · post@kornblum-stiftung.example", SMALL), gap(20),
        *[p(x, ParagraphStyle("a", parent=SERIF, spaceAfter=0)) for x in SUPPLIER], gap(16),
        p("Talbrunn, 6. April 2027", ParagraphStyle("r", parent=RIGHT, fontName="Times-Roman", fontSize=11)), gap(8),
        p("<b>Auftrag „Wirkungsmessung Klangwerkstatt“, Aktenzeichen AKS 2027/18</b>", SERIF),
        p("Sehr geehrter Herr Muster,", SERIF),
        p("der Stiftungsrat hat am 18. März 2027 zugestimmt, und so freuen wir uns, Sie mit der Wirkungsmessung zu "
          "beauftragen. Grundlage ist Ihr Konzept, das Sie uns im Februar vorgestellt haben.", SERIF),
        p("Ihre Arbeit beginnt am 1. Mai 2027 und endet mit der Übergabe des Abschlussberichts am 30. April 2028. "
          "Dafür vereinbaren wir ein Honorar von 19.600,00 Euro zuzüglich der gesetzlichen Umsatzsteuer. Reisekosten "
          "sind darin enthalten.", SERIF),
        p("Das Honorar zahlen wir in zwei gleichen Raten von je 9.800,00 Euro zum 1. November 2027 und zum "
          "30. April 2028. Ihre Rechnungen begleichen wir innerhalb von 14 Tagen. Bitte nennen Sie darauf unser "
          "Aktenzeichen.", SERIF),
        p("Wir bitten Sie, alle Angaben über Kinder und Familien nur ohne Namen auszuwerten.", SERIF),
        p("Mit herzlichen Grüßen", SERIF), gap(10), p("Friederike Kornblum-Aster<br/>Vorstand", SERIF),
    ])
    expect(name, "AKS 2027/18", "2027-04-06", "Adelheid-Kornblum-Stiftung", "Wirkungsmessung Klangwerkstatt", 1960000,
           "2027-05-01", "2028-04-30", "14", milestones=[("2027-11-01", 980000), ("2028-04-30", 980000)])


def u06():
    name = "U06_DE_company.pdf"
    build(name, [
        side_by_side([heading("Hallerstedt Zentraleinkauf GmbH", 14, "#8a4b00"),
                      p("Ein Unternehmen der Hallerstedt-Gruppe<br/>Gießereistraße 1, 99851 Hallerstedt", SMALL)],
                     plain([["Beleg", "ZE-100-66207"], ["Belegdatum", "24.05.2027"], ["Druckdatum", "26.05.2027"],
                            ["Seite", "1 von 2"]], [30, 45])), gap(8),
        p(ADDRESS), gap(10), heading("Bestellung ZE-100-66207", 14, "#8a4b00"),
        p("Wir bestellen im Namen und für Rechnung der <b>Hallerstedt Feinguss GmbH</b>, Am Schmelzhof 3, "
          "99852 Hallerstedt-Nord. Vertragspartner und Rechnungsempfänger ist die Hallerstedt Feinguss GmbH."), gap(8),
        plain([["Betreff:", "Einführung eines Ideenmanagements"], ["Ausführung:", "21.06.2027 bis 28.02.2028"],
               ["Bedarfsträger:", "Werk Nord und Werk Süd, Frau Osterhagel"], ["Ihre Referenz:", "ANG-27-0317"]],
              [32, 130]), gap(8),
        grid([["Pos.", "Leistung", "Menge", "Preis", "Gesamt"],
              ["10", "Werk Nord: Konzept und Spielregeln", "8 Tage", "1.200,00 €", "9.600,00 €"],
              ["20", "Werk Nord: Einführung und Schulung", "15 Tage", "1.200,00 €", "18.000,00 €"],
              ["", "Zwischensumme Werk Nord", "", "", "27.600,00 €"],
              ["30", "Werk Süd: Anpassung des Konzepts", "4 Tage", "1.150,00 €", "4.600,00 €"],
              ["40", "Werk Süd: Einführung und Schulung", "12 Tage", "1.150,00 €", "13.800,00 €"],
              ["", "Zwischensumme Werk Süd", "", "", "18.400,00 €"]],
             [14, 76, 22, 28, 30], head="#8a4b00", align_right=(2, 3, 4)), gap(6),
        sums([["Bestellwert netto", "46.000,00 €"], ["USt. 19 %", "8.740,00 €"], ["Bestellwert brutto", "54.740,00 €"]]),
        gap(8), p("Fortsetzung auf Seite 2", RIGHT), PageBreak(),
        heading("Bestellung ZE-100-66207, Seite 2 von 2", 11, "#8a4b00"),
        p("<b>Teilrechnungen:</b> 23.000,00 € netto am 30.09.2027 nach dem Start in Werk Nord und 23.000,00 € netto am "
          "28.02.2028 nach der Abnahme durch beide Werke."), gap(6),
        p("<b>Zahlung:</b> innerhalb 14 Tagen mit 2 % Skonto, innerhalb 45 Tagen netto."), gap(6),
        p("<b>Rechnungsanschrift:</b> Hallerstedt Feinguss GmbH, Kreditorenbuchhaltung, Am Schmelzhof 3, "
          "99852 Hallerstedt-Nord"), gap(6),
        p("<b>Arbeitssicherheit:</b> Das Betreten der Gießhallen ist nur mit Schutzkleidung und nach Unterweisung erlaubt. "
          "Die Unterweisung gilt 12 Monate."), gap(6),
        p("<b>Lieferantenkodex:</b> Mit Annahme der Bestellung erkennen Sie den Kodex der Hallerstedt-Gruppe in der "
          "Fassung vom 01.01.2026 an."), gap(16),
        p("Hallerstedt Zentraleinkauf GmbH<br/>i. A. Korbinian Wüstefeld, Strategischer Einkauf Dienstleistungen<br/>"
          "Telefon 089 99998-455"),
    ])
    expect(name, "ZE-100-66207", "2027-05-24", "Hallerstedt Feinguss GmbH", "Einführung eines Ideenmanagements", 4600000,
           "2027-06-21", "2028-02-28", "45", milestones=[("2027-09-30", 2300000), ("2028-02-28", 2300000)])


def u07():
    name = "U07_DE_university.pdf"
    build(name, [
        heading("Technische Hochschule Rabenfels", 14, "#111111", "Courier-Bold"),
        p("Dezernat 4 - Beschaffung, Hochschulring 11, 99848 Rabenfels", TYPED), gap(10),
        heading("BESTELLSCHEIN", 16, "#111111", "Courier-Bold"),
        boxed([["Bestell-Nr.\nTHR-27/0388", "Datum\n11.05.2027", "Bearbeitung\nFrau Quastenberg"],
               ["Kostenstelle\n40210", "Kapitel/Titel\n1508 / 547 11", "Angebot\nvom 26.04.2027"]], [56, 56, 56], "Courier", 9),
        gap(8), p("An", TYPED), *[p(x, TYPED) for x in SUPPLIER], gap(8),
        boxed([["Kurzbezeichnung", "Evaluation Studierendenservice"],
               ["Leistung", "Befragung von Studierenden und Beschäftigten,\nAuswertung, Bericht mit Empfehlungen,\n"
                            "Vorstellung im Senatsausschuss"],
               ["Zeitraum", "01.06.2027 - 30.11.2027"], ["Leistungsort", "Campus Rabenfels, Gebäude C"]],
              [42, 126], "Courier", 9), gap(8),
        boxed([["Nettobetrag", "16.380,00 EUR"], ["Umsatzsteuer 19 %", "3.112,20 EUR"], ["Gesamtbetrag", "19.492,20 EUR"]],
              [60, 45], "Courier", 9, right=(1,)), gap(8),
        p("Die Rechnung ist in einer Summe nach Abnahme des Abschlussberichts zu stellen. Zahlungsziel: 30 Tage.", TYPED),
        gap(4), p("Es gelten die VOL/B und die Zusätzlichen Vertragsbedingungen der Hochschule. Abweichende "
                  "Geschäftsbedingungen werden nicht anerkannt.", TYPED), gap(18),
        p("Rabenfels, 11.05.2027&nbsp;&nbsp;&nbsp;&nbsp;gez. Quastenberg", TYPED),
        p("sachlich und rechnerisch richtig: gez. Dr. Hülsenbeck-Roth", TYPED),
    ])
    expect(name, "THR-27/0388", "2027-05-11", "Technische Hochschule Rabenfels", "Evaluation Studierendenservice", 1638000,
           "2027-06-01", "2027-11-30", "30")


def u08():
    name = "U08_EN_university.pdf"
    build(name, [
        heading("Grauwitz University of Applied Sciences", 16, "#1f3d2b", "Times-Bold"),
        p("International Office, Am Schlossgraben 2, 99845 Grauwitz, Germany", SMALL), gap(16),
        p(ADDRESS, TIMES), p("7 June 2027", TIMES),
        p("<b>Order No. GUAS-2027-1142</b><br/><b>Subject: Strategic Plan for International Partnerships</b>", TIMES),
        p("Dear Ms Beispiel,", TIMES),
        p("Following your proposal of 14 May 2027 and the decision of the University Board, we are happy to place the "
          "above order with Musterberg Beratung GmbH. You will review our existing partnerships, interview the "
          "faculties and prepare a plan for the years 2029 to 2033.", TIMES),
        p("The total fee is EUR 54,600.00 net. With 19 % VAT (EUR 10,374.00) the order amounts to EUR 64,974.00. "
          "The fee covers all expenses, including travel to partner universities.", TIMES),
        p("The schedule and the payment dates are given in Annex 1, which is part of this order. Please confirm the "
          "order by 18 June 2027 and quote the order number on your invoices.", TIMES),
        p("For questions on content please contact Prof. Dr. Henrike Osselmann, for invoices Mr Tilo Brandacker "
          "(phone 030 23125-640).", TIMES), gap(10),
        p("Yours sincerely,<br/><br/>Dr. Marit Seelenbinder<br/>Vice-President for International Affairs", TIMES), PageBreak(),
        heading("Annex 1 to Order No. GUAS-2027-1142", 12, "#1f3d2b", "Times-Bold"),
        p("<b>Schedule.</b> The services are provided from 1 July 2027 to 30 June 2028.", TIMES),
        p("<b>Payments.</b> The fee is invoiced in three instalments:", TIMES),
        boxed([["Instalment", "Invoice date", "Net amount"], ["Review of partnerships", "31 October 2027", "EUR 18,200.00"],
               ["Interviews completed", "29 February 2028", "EUR 18,200.00"],
               ["Final plan presented", "30 June 2028", "EUR 18,200.00"]], [70, 45, 40], "Times-Roman", 10, right=(2,)), gap(8),
        p("Invoices are due 30 days after receipt.", TIMES),
        p("<b>Rights of use.</b> The University receives the unlimited right to use and publish the results.", TIMES),
        p("<b>Data protection.</b> Interview notes are stored on servers in the European Union and deleted no later than "
          "31 December 2028.", TIMES),
        p("<b>Termination.</b> Either party may terminate the order for good cause. Work completed up to that date "
          "will be paid.", TIMES),
    ])
    expect(name, "GUAS-2027-1142", "2027-06-07", "Grauwitz University of Applied Sciences",
           "Strategic Plan for International Partnerships", 5460000, "2027-07-01", "2028-06-30", "30",
           milestones=[("2027-10-31", 1820000), ("2028-02-29", 1820000), ("2028-06-30", 1820000)])


def u09():
    name = "U09_DE_county.pdf"
    build(name, [
        side_by_side([heading("Landkreis Ostrauen", 16, "#1b4f72"), p("Der Landrat", SMALL),
                      p("Amt 61 – Kreisentwicklung und Mobilität", SMALL)],
                     [p("Kreishaus, Schulstraße 15", SMALL), p("99842 Ostrauen", SMALL),
                      p("Auskunft: Frau Dr. Wiesenkötter, Telefon 0221 4710-610", SMALL),
                      p("mobilitaet@lk-ostrauen.example", SMALL)]), gap(12),
        *[p(x) for x in SUPPLIER], gap(10),
        plain([["Unser Zeichen:", "61.2-797-12"], ["Auftrags-Nr.:", "61-27-0093"], ["Datum:", "15.06.2027"]], [34, 80]), gap(8),
        p("<b>Auftragserteilung</b><br/><b>Vorhaben: Fortschreibung Nahverkehrsplan</b>"), gap(6),
        p("Sehr geehrte Damen und Herren,"), gap(4),
        p("der Kreisausschuss hat am 08.06.2027 beschlossen, Sie mit der Fortschreibung zu beauftragen. Die Leistung ist "
          "in der Zeit vom 01.07.2027 bis 31.12.2029 zu erbringen."), gap(4),
        p("Die Vergütung beträgt pauschal 126.000,00 EUR (netto). Einschließlich 19 % Umsatzsteuer von 23.940,00 EUR "
          "ergibt sich ein Bruttobetrag von 149.940,00 EUR. Die Mittel stehen vorbehaltlich der Haushaltsgenehmigung "
          "wie folgt bereit:"), gap(6),
        boxed([["Haushaltsjahr", "2027", "2028", "2029"], ["Teilbetrag netto in EUR", "36.000,00", "54.000,00", "36.000,00"]],
              [52, 36, 36, 36], head=True, right=(1, 2, 3)), gap(6),
        p("Die Teilbeträge sind jeweils zum 15. November des genannten Haushaltsjahres in Rechnung zu stellen. Rechnungen "
          "werden innerhalb von 30 Kalendertagen angewiesen. Der Zahlungsverkehr läuft über die Kreiskasse."), gap(4),
        p("Über den Stand der Arbeiten berichten Sie bitte zweimal im Jahr im Ausschuss für Mobilität. Die erste Sitzung "
          "ist am 22.09.2027. Verkehrsdaten erhalten Sie nach Unterzeichnung der Vertraulichkeitserklärung."), gap(4),
        p("Dieser Auftrag wird mit Ihrer schriftlichen Annahme wirksam."), gap(12),
        p("Mit freundlichen Grüßen<br/>In Vertretung<br/><br/>Dr. Wiesenkötter<br/>Kreisbaudirektorin"), gap(10),
        p("Bankverbindung der Kreiskasse: Kreissparkasse Ostrauen, IBAN DE00 0000 0000 0000 0000 00. Sprechzeiten: "
          "Mo–Fr 8.30–12.00 Uhr, Do 14.00–17.30 Uhr. Hinweise zum Datenschutz: www.lk-ostrauen.example/datenschutz", SMALL),
    ])
    expect(name, "61-27-0093", "2027-06-15", "Landkreis Ostrauen", "Fortschreibung Nahverkehrsplan", 12600000,
           "2027-07-01", "2029-12-31", "30",
           milestones=[("2027-11-15", 3600000), ("2028-11-15", 5400000), ("2029-11-15", 3600000)])


def u10():
    name = "U10_DE_company.pdf"
    build(name, [
        p("<b>Baugenossenschaft Eulengrund eG</b>", ParagraphStyle("r", parent=RIGHT, fontSize=13, leading=18)),
        p("Eulengrund 5 · 99839 Waldsiedel", RIGHT), gap(14), *[p(x) for x in SUPPLIER], gap(16),
        heading("Auftrag Nr. 2027/311", 14, "#333333"),
        plain([["Datum", "02.08.2027"], ["Gegenstand", "Digitalisierung der Mieterakten"],
               ["Laufzeit", "16.08.2027 bis 30.06.2028"], ["Ansprechpartner", "Herr Zollbrück, Mitgliederservice"]], [38, 120]),
        gap(8), p("Guten Tag Frau Beispiel,"), gap(4),
        p("wie am 21.07.2027 besprochen, beauftragen wir Sie mit folgenden Leistungen:"), gap(4),
        p("1. Aktenplan und Löschkonzept für rund 2.400 Mietverhältnisse<br/>2. Auswahl des Scandienstleisters<br/>"
          "3. Begleitung der Umstellung und Schulung von 14 Mitarbeitenden"), gap(8),
        plain([["Auftragswert ohne MwSt.", "37.250,00 €"], ["19 % MwSt.", "7.077,50 €"],
               ["Auftragswert mit MwSt.", "44.327,50 €"]], [50, 50]), gap(8),
        p("Sie stellen uns drei Rechnungen (Beträge ohne MwSt.):"), gap(4),
        grid([["Rechnung", "Rechnungsdatum", "Betrag"], ["Abschlag 1", "30.11.2027", "12.000,00 €"],
              ["Abschlag 2", "29.02.2028", "12.000,00 €"], ["Schlussrechnung", "30.06.2028", "13.250,00 €"]],
             [60, 45, 40], head="#555555"), gap(8),
        p("Unsere Zahlungsfrist beträgt 14 Tage. Die Vereinbarung zur Auftragsverarbeitung nach Art. 28 DSGVO liegt bei. "
          "Bitte senden Sie ein unterschriebenes Exemplar zurück."), gap(14),
        p("Freundliche Grüße"), gap(14),
        plain([["Gesine Amselhorst", "Ludger Zollbrück"], ["Vorstand", "Prokurist"]], [70, 70], bold_first=False),
    ])
    expect(name, "2027/311", "2027-08-02", "Baugenossenschaft Eulengrund eG", "Digitalisierung der Mieterakten", 3725000,
           "2027-08-16", "2028-06-30", "14",
           milestones=[("2027-11-30", 1200000), ("2028-02-29", 1200000), ("2028-06-30", 1325000)])


def u11():
    name = "U11_EN_company.pdf"
    build(name, [
        heading("Tessaline Coatings GmbH", 18, "#a0341b"), p("Farbhof 16, 99836 Steinfurten, Germany", SMALL), gap(12),
        plain([["Purchase order:", "TC/PUR/27-0654"], ["Date:", "26 August 2027"], ["Supplier:", ADDRESS],
               ["Project:", "Predictive Maintenance Roadmap"], ["Requested by:", "Dr. Anouk Verstappelen, Operations"]],
              [35, 130]), gap(8),
        p("We order the services below based on your offer 2027-58 of 9 August 2027. Phases 1 and 2 are ordered with this "
          "document. Phase 3 is an option: it is not part of this order and needs a separate order."), gap(8),
        grid([["Phase", "Content", "Period", "Fee (net)"],
              ["1", "Baseline and target picture", "6 Sep 2027 – 30 Nov 2027", "€ 21,500.00"],
              ["2", "Pilot in two plants", "1 Dec 2027 – 31 Mar 2028", "€ 33,000.00"],
              ["3 (option)", "Roll-out to five plants", "1 Apr 2028 – 30 Sep 2028", "€ 47,000.00"]],
             [24, 62, 50, 34], head="#a0341b"), gap(8),
        sums([["Order value, phases 1 and 2", "€ 54,500.00"], ["VAT 19 %", "€ 10,355.00"], ["Total incl. VAT", "€ 64,855.00"]]),
        gap(10),
        p("<b>Invoicing:</b> € 21,500.00 on 30 November 2027 (end of phase 1) and € 33,000.00 on 31 March 2028 (end of phase 2)."),
        p("<b>Payment:</b> within 60 days of receipt of a correct invoice."),
        p("<b>Option:</b> Tessaline may order phase 3 at the fee above until 29 February 2028."), gap(8),
        p("<b>Invoices to:</b> ap@tessaline.example, stating the purchase order number and cost centre 5520."), gap(8),
        p("Work results become the property of Tessaline Coatings GmbH upon payment. The place of jurisdiction is "
          "Steinfurten. German law applies.", FINE), gap(14),
        p("Approved electronically by L. Hagedornsen (Head of Purchasing) and Dr. A. Verstappelen"),
    ])
    expect(name, "TC/PUR/27-0654", "2027-08-26", "Tessaline Coatings GmbH", "Predictive Maintenance Roadmap", 5450000,
           "2027-09-06", "2028-03-31", "60", milestones=[("2027-11-30", 2150000), ("2028-03-31", 3300000)])


def u12():
    name = "U12_DE_hospital.pdf"
    build(name, [
        heading("Krankenhaus Birkenhöh gGmbH", 15, "#3d6b35"), p("Materialwirtschaft, Birkenhöh 1, 99833 Birkenrieth", SMALL),
        gap(12),
        side_by_side([p("Lieferant", SMALL), *[p(x) for x in SUPPLIER], p("Lieferanten-Nr. 70815")],
                     [p("Lieferadresse", SMALL), p("Krankenhaus Birkenhöh gGmbH"), p("Geschäftsführung, Haus A, 3. OG"),
                      p("Birkenhöh 1, 99833 Birkenrieth")]), gap(12),
        heading("Bestellung Nr. 880417 vom 14.09.2027", 13, "#3d6b35"),
        plain([["Projekt", "Strategieentwicklung Ambulantes Zentrum"], ["Leistungszeit", "04.10.2027 bis 31.05.2028"],
               ["Zahlungsziel", "60 Tage"], ["Anforderer", "Dr. Cosima Feldwisch, Ärztliche Direktion"]], [34, 130]), gap(8),
        grid([["Pos", "Artikel / Leistung", "Menge", "ME", "Einzelpreis", "Gesamtpreis"],
              ["1", "Beratertag Projektleitung", "32,00", "Tag", "1.290,00 €", "41.280,00 €"],
              ["2", "Beratertag Analyse", "18,00", "Tag", "940,00 €", "16.920,00 €"],
              ["3", "Nebenkosten pauschal", "1,00", "psch", "1.850,00 €", "1.850,00 €"]],
             [12, 62, 20, 16, 28, 32], head="#3d6b35", align_right=(2, 4, 5)), gap(6),
        sums([["Summe netto", "60.050,00 €"], ["+ 19 % MwSt.", "11.409,50 €"], ["Summe brutto", "71.459,50 €"]]), gap(10),
        p("Die Abrechnung erfolgt quartalsweise nach tatsächlich geleisteten Tagen. Nicht abgerufene Tage werden nicht "
          "vergütet. Bitte legen Sie jeder Rechnung den unterschriebenen Leistungsnachweis bei."), gap(8),
        p("Änderungen dieser Bestellung bedürfen der Textform. Unsere Einkaufsbedingungen finden Sie unter "
          "www.kh-birkenhoeh.example/einkauf. Verantwortliche Stelle im Sinne der DSGVO ist die Krankenhaus Birkenhöh "
          "gGmbH; unseren Datenschutzbeauftragten erreichen Sie unter datenschutz@kh-birkenhoeh.example.", FINE), gap(14),
        p("Sachbearbeitung: Ottokar Pfingstmann, Telefon 069 90009-277, Fax 069 90009-299"),
    ])
    expect(name, "880417", "2027-09-14", "Krankenhaus Birkenhöh gGmbH", "Strategieentwicklung Ambulantes Zentrum", 6005000,
           "2027-10-04", "2028-05-31", "60")


def u13():
    name = "U13_DE_company.pdf"
    terms = [
        ("1. Geltung", "Diese Bedingungen gelten für alle Bestellungen von Dienst- und Werkleistungen. Bedingungen des "
         "Auftragnehmers gelten nur, wenn wir ihnen schriftlich zugestimmt haben. Regelungen in der einzelnen Bestellung "
         "gehen diesen Bedingungen vor."),
        ("2. Auftragsbestätigung", "Der Auftragnehmer bestätigt die Bestellung innerhalb von 10 Tagen. Danach sind wir zum "
         "kostenfreien Widerruf berechtigt."),
        ("3. Ausführung", "Der Auftragnehmer setzt nur fachkundiges Personal ein. Der Einsatz von Unterauftragnehmern "
         "bedarf unserer Zustimmung. Unterauftragnehmer sind mindestens 14 Tage vor ihrem Einsatz zu benennen."),
        ("4. Termine", "Vereinbarte Termine sind verbindlich. Ist eine Verzögerung erkennbar, teilt der Auftragnehmer dies "
         "unverzüglich mit. Bei Verzug können wir je angefangene Woche 0,5 % des Auftragswerts verlangen, höchstens 5 %."),
        ("5. Abnahme", "Werkleistungen werden förmlich abgenommen. Die Abnahme erfolgt innerhalb von 20 Arbeitstagen nach "
         "Anzeige der Fertigstellung. Eine Ingebrauchnahme ersetzt die Abnahme nicht."),
        ("6. Rechnung und Zahlung", "Rechnungen sind nach Leistungserbringung unter Angabe der Bestellnummer einzureichen. "
         "Soweit in der Bestellung nichts anderes vereinbart ist, zahlen wir innerhalb von 60 Tagen nach Eingang der "
         "Rechnung. Forderungen dürfen nur mit unserer Zustimmung abgetreten werden."),
        ("7. Haftung und Versicherung", "Der Auftragnehmer unterhält eine Haftpflichtversicherung mit einer Deckung von "
         "mindestens 2.000.000,00 € je Schadensfall und weist sie auf Verlangen nach."),
        ("8. Gewährleistung", "Es gelten die gesetzlichen Rechte. Die Verjährungsfrist beträgt 24 Monate ab Abnahme."),
        ("9. Geheimhaltung", "Beide Seiten behandeln alle nicht offenkundigen Informationen vertraulich. Diese Pflicht "
         "besteht nach Ende der Zusammenarbeit fünf Jahre fort."),
        ("10. Nutzungsrechte", "Mit der Zahlung erhalten wir das ausschließliche, zeitlich und räumlich unbeschränkte "
         "Nutzungsrecht an allen Arbeitsergebnissen."),
        ("11. Datenschutz", "Personenbezogene Daten werden nur zur Durchführung der Bestellung verarbeitet. Soweit "
         "erforderlich, schließen die Parteien einen Vertrag zur Auftragsverarbeitung."),
        ("12. Mindestlohn", "Der Auftragnehmer zahlt seinen Beschäftigten den gesetzlichen Mindestlohn und stellt uns von "
         "Ansprüchen Dritter frei."),
        ("13. Schlussbestimmungen", "Erfüllungsort ist der Sitz des Werks. Gerichtsstand ist Wendelkamp. Es gilt deutsches "
         "Recht. Sollte eine Bestimmung unwirksam sein, bleiben die übrigen Bestimmungen wirksam. Stand: 01.07.2025."),
    ]
    build(name, [
        heading("Wendelkamp Verpackungen GmbH &amp; Co. KG", 15, "#5b2a6e"),
        p("Kartonagenweg 18, 99830 Wendelkamp", SMALL), gap(10), p(ADDRESS), gap(12),
        heading("Dienstleistungsbestellung", 13, "#5b2a6e"),
        plain([["Bestell-Nr.", "WV-BE-270873"], ["Bestelldatum", "17.09.2027"],
               ["Projektbezeichnung", "Materialflussplanung Halle 4"], ["Leistungsbeginn", "04.10.2027"],
               ["Leistungsende", "30.06.2028"], ["Zahlungsbedingung", "14 Tage 2 % Skonto, 30 Tage netto"],
               ["Einkauf", "Yorick Blaumeiser, Telefon 040 66969-73"]], [42, 120]), gap(8),
        p("Leistungsumfang gemäß Ihrem Angebot 27-104 vom 01.09.2027: Aufnahme der Materialströme, Variantenvergleich, "
          "Feinlayout und Begleitung der Umsetzung in Halle 4."), gap(8),
        plain([["Auftragswert netto", "88.000,00 €"], ["MwSt. 19 %", "16.720,00 €"], ["Auftragswert brutto", "104.720,00 €"]],
              [50, 50]), gap(10), p("<b>Zahlungsplan</b> (netto, Rechnungsstellung frühestens zum genannten Termin)"), gap(4),
        grid([["Meilenstein", "Anteil", "Termin", "Betrag"], ["Variantenvergleich freigegeben", "30 %", "17.12.2027", "26.400,00 €"],
              ["Feinlayout freigegeben", "40 %", "31.03.2028", "35.200,00 €"],
              ["Umsetzung abgenommen", "30 %", "30.06.2028", "26.400,00 €"]], [74, 24, 32, 36], head="#5b2a6e",
             align_right=(1, 3)), gap(12),
        p("Es gelten unsere umseitigen Einkaufsbedingungen. Bitte melden Sie sich vor dem ersten Termin beim Werkschutz an."),
        gap(16), p("Wendelkamp Verpackungen GmbH &amp; Co. KG<br/>ppa. Roswitha Wendelkamp"), PageBreak(),
        heading("Einkaufsbedingungen für Dienst- und Werkleistungen", 11, "#5b2a6e"),
        *[p(f"<b>{title}</b><br/>{text}", FINE) for title, text in terms],
    ])
    expect(name, "WV-BE-270873", "2027-09-17", "Wendelkamp Verpackungen GmbH & Co. KG", "Materialflussplanung Halle 4",
           8800000, "2027-10-04", "2028-06-30", "30",
           milestones=[("2027-12-17", 2640000), ("2028-03-31", 3520000), ("2028-06-30", 2640000)])


def u14():
    name = "U14_EN_company.pdf"
    build(name, [
        heading("Quillbrook Rail Components SE", 17, "#24324a", "Times-Bold"),
        p("Group Procurement Services, Stellwerkstrasse 60, 99827 Schwellenau, Germany", SMALL), gap(14),
        heading("Professional Services Order", 14, "#24324a", "Times-Bold"),
        plain([["Order reference", "7100-55318"], ["Date of issue", "21 September 2027"],
               ["Service provider", ADDRESS], ["Project", "Harmonised Order-to-Cash Process"],
               ["Master agreement", "MSA-2024-017 of 15 January 2024"],
               ["Category manager", "Philippa Oakenshaw, phone 030 23125-902"]], [40, 125]), gap(8),
        p("This order is placed under the master agreement named above. It consists of this cover page and the Statement "
          "of Work (SOW), version 1.2 of 20 August 2027. If the two differ, this cover page prevails.", TIMES),
        p("The service provider starts work on 4 October 2027. All services are to be completed by 29 September 2028.", TIMES),
        p("The order value, the invoicing dates and the payment terms are set out in section 5 of the SOW.", TIMES),
        p("Please quote the order reference on all correspondence. Invoices that do not show it cannot be processed. "
          "The order is accepted if the service provider does not object in writing within ten working days.", TIMES), gap(12),
        p("For Quillbrook Rail Components SE<br/><br/>Philippa Oakenshaw&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Dr. Emmerich "
          "Vandersloh<br/>Group Procurement&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;Chief Financial Officer", TIMES), PageBreak(),
        heading("Statement of Work", 14, "#24324a", "Times-Bold"),
        p("<b>1. Background</b><br/>Quillbrook runs order entry, delivery and invoicing in six countries with four "
          "different ways of working. In the 2026 financial year, 11 % of all invoices had to be corrected and customers "
          "paid on average 52 days after the invoice date. The company wants one common process.", TIMES),
        p("<b>2. Scope</b><br/>The services cover the sites in Germany, Austria, Poland, the Czech Republic, Italy and "
          "Spain. Changes to the ERP system itself are not in scope. They are carried out by the internal IT team.", TIMES),
        p("<b>3. Work packages</b>", TIMES),
        boxed([["WP", "Content", "Planned period"],
               ["A", "Process review at six sites, 40 interviews, list of weak points", "4 Oct 2027 – 10 Dec 2027"],
               ["B", "Design of the common process, roles and key figures", "13 Dec 2027 – 12 May 2028"],
               ["C", "Pilot in Germany and Austria, training of 60 key users", "15 May 2028 – 28 Jul 2028"],
               ["D", "Support during roll-out, final report", "31 Jul 2028 – 29 Sep 2028"]], [12, 105, 50], "Times-Roman", 10),
        gap(8),
        p("<b>4. Cooperation</b><br/>Quillbrook names one project lead and one contact per site. The steering committee meets "
          "every six weeks, for the first time on 21 October 2027. Quillbrook provides requested documents within five "
          "working days. The service provider names a permanent project lead and replaces team members only after "
          "consultation.", TIMES),
        p("Project language is English. Training material is delivered in English and German. Quillbrook takes care of "
          "any further translations.", TIMES), PageBreak(),
        p("<b>5. Commercial terms</b>", TIMES),
        p("5.1 The services are provided for a fixed fee of EUR 148,500.00 net (order value). At the current VAT rate of "
          "19 % the tax is EUR 28,215.00 and the gross amount EUR 176,715.00.", TIMES),
        p("5.2 Travel expenses are not part of the order value. They are refunded against receipts, up to EUR 6,000.00 in "
          "total.", TIMES),
        p("5.3 Additional services need a written change request. They are charged at EUR 1,480.00 per consultant day.", TIMES),
        p("5.4 The fixed fee is invoiced as follows:", TIMES),
        boxed([["Deliverable", "Delivery", "Invoice date", "Net amount"],
               ["D1 Review report", "10 December 2027", "31 December 2027", "EUR 44,550.00"],
               ["D2 Process manual", "12 May 2028", "31 May 2028", "EUR 59,400.00"],
               ["D3 Final report", "15 September 2028", "29 September 2028", "EUR 44,550.00"]],
              [44, 42, 44, 37], "Times-Roman", 10, right=(3,)), gap(8),
        p("5.5 Invoices are payable within 30 days of receipt, without deduction.", TIMES),
        p("<b>6. Acceptance</b><br/>Quillbrook checks each deliverable within 15 working days. If no defects are reported in "
          "this period, the deliverable is deemed accepted.", TIMES),
        p("<b>7. Liability</b><br/>Liability for slight negligence is limited to EUR 1,000,000.00 per event. Liability for "
          "intent, gross negligence and injury to persons remains unlimited.", TIMES),
        p("<b>8. Confidentiality and data protection</b><br/>Customer data may only be viewed on Quillbrook devices. "
          "The duty of confidentiality continues for three years after the end of the project.", TIMES),
        p("<b>9. Termination</b><br/>Quillbrook may terminate this order with 30 days' notice at the end of each work "
          "package. Work packages already accepted are paid in full.", TIMES),
    ])
    expect(name, "7100-55318", "2027-09-21", "Quillbrook Rail Components SE", "Harmonised Order-to-Cash Process", 14850000,
           "2027-10-04", "2028-09-29", "30",
           milestones=[("2027-12-31", 4455000), ("2028-05-31", 5940000), ("2028-09-29", 4455000)])


def u15():
    name = "U15_DE_municipality.pdf"
    build(name, [
        heading("Gemeinde Haselwarft", 17, "#0b4f4a", "Times-Bold"),
        p("Die Bürgermeisterin · Deichstraße 2 · 99824 Haselwarft", SMALL), gap(18),
        *[p(x, ParagraphStyle("a", parent=SERIF, spaceAfter=0)) for x in SUPPLIER], gap(18),
        p("Haselwarft, 20. Januar 2027", SERIF),
        p("<b>Auftrag Nr. HW-2027-15: Moderation Leitbildprozess</b>", SERIF),
        p("Sehr geehrte Damen und Herren,", SERIF),
        p("der Gemeinderat hat in seiner Sitzung vom 14. Januar 2027 Ihrem Angebot zugestimmt. Ich beauftrage Sie daher mit "
          "der Vorbereitung und Moderation von vier Bürgerabenden und mit der Dokumentation der Ergebnisse. Ihre "
          "Arbeit läuft vom 22. Februar bis 30. Juli 2027. Die Abende finden im Dorfgemeinschaftshaus statt.", SERIF),
        p("Als Vergütung sind 8.400,00 € vereinbart, mit Umsatzsteuer (19 %, 1.596,00 €) sind das 9.996,00 €. Bitte stellen "
          "Sie eine Gesamtrechnung, sobald uns die Dokumentation vorliegt. Für Plakate und Getränke sorgt die Gemeinde.", SERIF),
        p("Ihre Ansprechpartnerin im Rathaus ist Frau Tjorven Siebelts, Telefon 040 66969-31.", SERIF),
        p("Mit freundlichen Grüßen", SERIF), gap(12), p("Meike Harmsdorff<br/>Bürgermeisterin", SERIF),
    ])
    expect(name, "HW-2027-15", "2027-01-20", "Gemeinde Haselwarft", "Moderation Leitbildprozess", 840000,
           "2027-02-22", "2027-07-30", "")


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    for make in (u01, u02, u03, u04, u05, u06, u07, u08, u09, u10, u11, u12, u13, u14, u15):
        make()
    (OUT / "expected.json").write_text(json.dumps(EXPECTED, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"{len(EXPECTED)} purchase orders written to {OUT}")
