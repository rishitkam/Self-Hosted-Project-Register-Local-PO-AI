"""18 adversarial but realistic synthetic POs. Ground truth fixed before any reader ran.
Policy: 'correct' is what a careful clerk would register. "" = not stated in the order."""
import json, sys
from io import BytesIO
from pathlib import Path
HERE = Path(__file__).resolve().parents[1] / "samples" / "purchase_orders_hard"
sys.path.insert(0, str(Path(__file__).resolve().parent))
import make_sample_pdfs as m
from make_sample_pdfs import *
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Image as RLImage, PageBreak
m.OUT = HERE
F = "/System/Library/Fonts/Supplemental/"  # Arial from macOS; change the folder on other systems
pdfmetrics.registerFont(TTFont("A", F + "Arial.ttf")); pdfmetrics.registerFont(TTFont("AB", F + "Arial Bold.ttf"))
A = ParagraphStyle("A", parent=BODY, fontName="A")
S = Spacer(1, 10)
SUP = [p(x) for x in SUPPLIER]
T = {}
def ex(name, no, date, client, title, contract, start, end, days, ms=()):
    T[name] = dict(po_number=no, po_date=date, client=client, title=title, contract=contract, start_date=start,
                   end_date=end, payment_days=days, milestones=[list(x) for x in ms])
def ag(rows, widths):  # Arial grid
    t = Table(rows, colWidths=[w*mm for w in widths], hAlign="LEFT")
    t.setStyle(TableStyle([("FONT",(0,0),(-1,-1),"A",9),("ALIGN",(1,0),(-1,-1),"RIGHT"),("LINEBELOW",(0,0),(-1,-1),.3,colors.grey)])); return t

n="N01_framework_calloff.pdf"
build(n,[heading("Nordwall Antriebstechnik GmbH"),p("Schleusenweg 14, 99811 Nordwall",SMALL),S,*SUP,S,
 heading("Abruf Nr. 7 aus Rahmenvertrag RV-2025-0308",14),
 plain([["Rahmenvertrag:","RV-2025-0308 vom 12.11.2025"],["Laufzeit Rahmenvertrag:","01.01.2026 bis 31.12.2029"],
  ["Max. Volumen Rahmenvertrag:","480.000,00 € netto"],["Bereits abgerufen:","211.350,00 € netto"],["Abrufnummer:","RV-2025-0308/07"],["Abrufdatum:","08.02.2027"]],[55,100]),S,
 p("Wir rufen hiermit folgende Leistung ab: <b>Schulungsreihe Arbeitssicherheit</b>"),p("Ausführung des Abrufs: 01.03.2027 bis 30.11.2027"),S,
 grid([["Pos.","Leistung","Tage","Satz","Betrag"],["1","Konzeption","12","1.240,00","14.880,00 €"],["2","Durchführung Schulungen","38","1.240,00","47.120,00 €"]],[12,80,16,26,32],align_right=(2,3,4)),S,
 p("Abrufwert netto 62.000,00 €, zzgl. 19 % USt. 11.780,00 €, brutto 73.780,00 €"),p("Restvolumen nach diesem Abruf: 206.650,00 € netto"),S,
 p("Zahlung gemäß Rahmenvertrag 45 Tage nach Rechnungseingang, quartalsweise Abrechnung nach Aufwand.")])
ex(n,"RV-2025-0308/07","2027-02-08","Nordwall Antriebstechnik GmbH","Schulungsreihe Arbeitssicherheit",6200000,"2027-03-01","2027-11-30","45")

n="N02_aenderungsbestellung.pdf"
build(n,[heading("Hafenkontor Lüttmer SE",15),p("Kaistraße 2, 99822 Lüttmersiel",SMALL),S,*SUP,S,heading("2. ÄNDERUNGSBESTELLUNG",15),
 plain([["Bestellnummer:","HKL-440917"],["Bestelldatum (Original):","11.01.2027"],["Änderungsdatum:","17.05.2027"],["Betreff:","Einführung Terminalsteuerung"]],[50,100]),S,
 p("Diese Änderungsbestellung ersetzt die Bestellung vom 11.01.2027 sowie die 1. Änderung vom 02.03.2027 vollständig."),S,
 grid([["","bisher","neu"],["Nettosumme","84.000,00 €","97.500,00 €"],["19 % MwSt.","15.960,00 €","18.525,00 €"],["Bruttosumme","99.960,00 €","116.025,00 €"],["Leistungsbeginn","01.02.2027","01.02.2027"],["Leistungsende","31.12.2027","31.03.2028"],["Zahlungsziel","30 Tage","14 Tage"]],[50,50,50],align_right=(1,2)),S,
 p("Zahlungsplan neu: 42.000,00 € zum 30.06.2027, 42.000,00 € zum 31.12.2027, Mehrbetrag 13.500,00 € zum 31.03.2028.")])
ex(n,"HKL-440917","2027-05-17","Hafenkontor Lüttmer SE","Einführung Terminalsteuerung",9750000,"2027-02-01","2028-03-31","14",[("2027-06-30",4200000),("2027-12-31",4200000),("2028-03-31",1350000)])

n="N03_eventualpositionen.pdf"
build(n,[heading("Gemeinde Oberlinden",15,"#222222","Times-Bold"),p("Bauamt, Lindenplatz 1, 99833 Oberlinden",SMALL),S,*SUP,S,heading("Auftragsschreiben",14),
 plain([["Vergabenummer:","OL-2027-B-14"],["Datum:","04.03.2027"],["Maßnahme:","Verkehrskonzept Ortskern"]],[40,110]),S,
 grid([["Pos.","Leistung","GP netto"],["1","Bestandsanalyse","16.200,00 €"],["2","Konzeptentwicklung","25.400,00 €"],["3 E","Eventualposition: Bürgerwerkstatt (nicht beauftragt)","(6.300,00 €)"],["4 E","Eventualposition: Simulation (nicht beauftragt)","(9.800,00 €)"]],[16,110,35]),S,
 plain([["Auftragssumme netto ohne Eventualpositionen:","41.600,00 €"],["Angebotssumme netto einschl. Eventualpositionen:","57.700,00 €"],["Umsatzsteuer 19 % auf 41.600,00 €:","7.904,00 €"],["Auftragssumme brutto:","49.504,00 €"]],[90,50]),S,
 p("Ausführungsfrist: 15.03.2027 bis 17.12.2027. Eventualpositionen können bis 30.06.2027 abgerufen werden."),p("Zahlung nach Schlussrechnung innerhalb von 30 Tagen. Abschlagszahlungen werden nicht geleistet.")])
ex(n,"OL-2027-B-14","2027-03-04","Gemeinde Oberlinden","Verkehrskonzept Ortskern",4160000,"2027-03-15","2027-12-17","30")

n="N04_rabatt_skonto.pdf"
build(n,[heading("Kaltenbrunn Feinkost KG",16,"#2f5d3a"),S,*SUP,S,heading("Bestellung",14),
 plain([["Bestell-Nr.:","KF 27-3381"],["Datum:","22.02.2027"],["Projekt:","Prozessoptimierung Abfüllung"],["Zeitraum:","05.04.2027 - 29.10.2027"]],[40,110]),S,
 grid([["Leistung","Betrag"],["Beratung 40 Tage à 1.250,00 €","50.000,00 €"]],[110,40]),S,
 plain([["Zwischensumme netto","50.000,00 €"],["abzgl. 8 % Projektrabatt","- 4.000,00 €"],["Summe netto nach Rabatt","46.000,00 €"],["19 % MwSt.","8.740,00 €"],["Rechnungsbetrag","54.740,00 €"],["bei Skonto 2 %","53.645,20 €"]],[60,40]),S,
 p("Zahlungsbedingungen: 10 Tage 2 % Skonto, 60 Tage netto.")])
ex(n,"KF 27-3381","2027-02-22","Kaltenbrunn Feinkost KG","Prozessoptimierung Abfüllung",4600000,"2027-04-05","2027-10-29","60")

n="N05_mixed_vat.pdf"
build(n,[heading("Verlag Federkiel & Sohn GmbH",16,"#5c2a4a"),S,*SUP,S,plain([["Bestellung","VF-2027-0622"],["vom","30.06.2027"],["Thema","Redaktionsleitfaden Barrierefreiheit"],["Ausführung","12.07.2027 bis 28.02.2028"]],[40,110]),S,
 grid([["Position","USt.","Netto"],["Beratung Redaktion","19 %","38.000,00 €"],["Gedruckter Leitfaden, 600 Expl.","7 %","4.200,00 €"]],[90,25,40]),S,
 plain([["Netto 19 %","38.000,00 €"],["Netto 7 %","4.200,00 €"],["USt. 19 %","7.220,00 €"],["USt. 7 %","294,00 €"],["Gesamt netto","42.200,00 €"],["Zu zahlen","49.714,00 €"]],[50,40]),S,p("Zahlbar binnen 30 Tagen. Abschlag 20.000,00 € netto am 31.10.2027, Rest 22.200,00 € netto am 28.02.2028.")])
ex(n,"VF-2027-0622","2027-06-30","Verlag Federkiel & Sohn GmbH","Redaktionsleitfaden Barrierefreiheit",4220000,"2027-07-12","2028-02-28","30",[("2027-10-31",2000000),("2028-02-28",2220000)])

n="N06_reverse_charge.pdf"
build(n,[heading("Alpenwerk Tirolia AG",16),p("Gletschergasse 9, 6999 Musterthal, Österreich, UID ATU00000000",SMALL),S,*SUP,S,heading("Bestellung 4700022816",14),
 p("Musterthal, am 19. Jänner 2027"),S,p("Gegenstand: Nachhaltigkeitsbericht nach CSRD"),p("Leistungszeitraum: 1. Februar 2027 bis 31. Jänner 2028"),S,
 plain([["Gesamtbetrag EUR","33.500,00"]],[50,40]),p("Steuerschuldnerschaft des Leistungsempfängers (Reverse Charge), Rechnung ohne Umsatzsteuer."),S,
 p("Zahlungsziel: 30 Tage ab Rechnungserhalt, 14 Tage 3 % Skonto. Teilrechnungen: 50 % am 30. Juni 2027, 50 % am 31. Jänner 2028.")])
ex(n,"4700022816","2027-01-19","Alpenwerk Tirolia AG","Nachhaltigkeitsbericht nach CSRD",3350000,"2027-02-01","2028-01-31","30",[("2027-06-30",1675000),("2028-01-31",1675000)])

n="N07_gross_only.pdf"
build(n,[heading("Sportverein Grünau 1921 e.V.",15,"#205030"),p("Geschäftsstelle, Am Sportplatz 4, 99844 Grünau",SMALL),S,*SUP,S,p("Grünau, 14.04.2027"),S,p("<b>Auftrag Nr. 2027-11: Vereinsentwicklung 2030</b>"),S,
 p("Wir beauftragen Sie zum Festpreis von 21.420,00 € inkl. MwSt. mit der Begleitung unseres Vereinsentwicklungsprozesses vom 01.05.2027 bis 31.10.2027."),
 p("Die Zahlung erfolgt 14 Tage nach Rechnungsstellung. Eine Anzahlung von 5.000,00 € inkl. MwSt. leisten wir am 01.05.2027, den Rest von 16.420,00 € am 31.10.2027.")])
# Net is not printed. Correct reader output: empty net. Instalments printed (gross) are copied as printed.
ex(n,"2027-11","2027-04-14","Sportverein Grünau 1921 e.V.","Vereinsentwicklung 2030",None,"2027-05-01","2027-10-31","14",[("2027-05-01",500000),("2027-10-31",1642000)])

n="N08_calendar_weeks.pdf"
build(n,[heading("Brückner Kunststofftechnik GmbH",15),S,*SUP,S,heading("Bestellung",14),plain([["Beleg-Nr.","45-118-27"],["Belegdatum","15.03.2027"],["Bezeichnung","Rüstzeitoptimierung SMED"],["Lieferzeitraum","KW 14/2027 bis KW 39/2027"]],[40,110]),S,
 grid([["Pos","Beschreibung","Wert EUR"],["10","Analyse","12.600,00"],["20","Workshops","19.900,00"]],[16,100,35]),S,plain([["Summe ohne MwSt.","32.500,00"],["MwSt. 19,0 %","6.175,00"],["Summe mit MwSt.","38.675,00"]],[50,40]),S,
 p("Fakturierung: 12.600,00 EUR Ende KW 20/2027, 19.900,00 EUR Ende KW 39/2027. Zahlungsziel: 30 Tage.")])
ex(n,"45-118-27","2027-03-15","Brückner Kunststofftechnik GmbH","Rüstzeitoptimierung SMED",3250000,"2027-04-05","2027-10-03","30",[("2027-05-23",1260000),("2027-10-03",1990000)])

n="N09_quarters.pdf"
build(n,[heading("Westfjord Biotech Ltd",16,"#274472"),p("European office, Harbour Lane 3, 99855 Fjordstadt",SMALL),S,p("Supplier: Musterberg Beratung GmbH"),S,heading("Purchase order WB/27/0455",13),
 p("Issued on 9 March 2027"),p("Engagement: Quality Management Upgrade"),p("Delivery: Q2 2027 to Q4 2027"),S,
 plain([["Net","€ 76,400.00"],["VAT 19%","€ 14,516.00"],["Gross","€ 90,916.00"]],[40,50]),S,p("Invoicing: € 38,200.00 at the end of Q2 2027 and € 38,200.00 at the end of Q4 2027. Net 30.")])
ex(n,"WB/27/0455","2027-03-09","Westfjord Biotech Ltd","Quality Management Upgrade",7640000,"2027-04-01","2027-12-31","30",[("2027-06-30",3820000),("2027-12-31",3820000)])

n="N10_month_names.pdf"
build(n,[heading("Stiftung Lernwerk Musterland",15,"#6b1f3a"),S,*SUP,S,p("Musterland, im Februar 2027"),p("Aktenzeichen: SLM-Dig-27/4"),S,p("<b>Beauftragung: Digitalstrategie für Bildungsträger</b>"),S,
 p("Projektlaufzeit: März 2027 bis Oktober 2027. Das Honorar beträgt 28.000 Euro zuzüglich der gesetzlichen Umsatzsteuer von 19 % (5.320 Euro), insgesamt 33.320 Euro."),p("Die Rechnung ist sofort nach Erhalt ohne Abzug zahlbar.")])
ex(n,"SLM-Dig-27/4","","Stiftung Lernwerk Musterland","Digitalstrategie für Bildungsträger",2800000,"2027-03-01","2027-10-31","0")

n="N11_thin_spaces.pdf"; t="\u202f"; h="\u2009"
build(n,[p("<font name='AB' size=15>Optronik Hellersdorf AG</font>",A),S,*[p(x,A) for x in SUPPLIER],S,
 ag([["Bestellung","OH-900412"],["Datum","26.05.2027"],["Projekt","Reifegradmodell Produktion"],["Leistungszeitraum","14.06.2027 bis 30.06.2028"]],[50,70]),S,
 ag([["Leistung","Anzahl","Einzelpreis","Gesamt"],["Beratung Stufe 1","12",f"4{t}250,00 €",f"51{t}000,00 €"],["Beratung Stufe 2","16",f"4{t}859,38 €",f"77{t}750,00 €"]],[60,20,35,35]),S,
 ag([["Nettobetrag",f"128{t}750,00 €"],["19 % USt.",f"24{t}462,50 €"],["Bruttobetrag",f"153{t}212,50 €"]],[60,40]),S,
 p(f"Zahlungsplan: 64{h}375,00 € am 31.12.2027 und 64{h}375,00 € am 30.06.2028. Zahlungsziel 60 Tage.",A)])
ex(n,"OH-900412","2027-05-26","Optronik Hellersdorf AG","Reifegradmodell Produktion",12875000,"2027-06-14","2028-06-30","60",[("2027-12-31",6437500),("2028-06-30",6437500)])

n="N12_many_references.pdf"
build(n,[plain([["Musterberg Beratung GmbH","Bestell-Nr. 4501993327"],["Probeweg 12","Banf-Nr. 1002238841"],["99999 Musterberg","Ihre Angebote: AN-27-0081, AN-27-0094"],["Lieferantennr. 700418","Vorgängerbestellung: 4501871120"],["","Interner Auftrag: 880012774"],["","Datum: 12.04.2027 / Druckdatum: 14.04.2027"]],[85,85],bold_first=False),S,
 p("Besteller: Silberquarz Holding Einkauf GmbH, im Namen und für Rechnung der <b>Silberquarz Keramik GmbH</b>"),p("Rechnungsempfänger: Silberquarz Shared Services GmbH, Postfach 220, 99866 Quarzheim"),p("Leistungsempfänger und Auftraggeber: Silberquarz Keramik GmbH, Ofenstraße 3, 99867 Quarzheim"),S,
 p("Projekt 880012774 - Energieeffizienz Brennöfen"),p("Leistung vom 19.04.2027 bis zum 18.02.2028"),S,
 grid([["Pos","Angebot","Text","Netto EUR"],["10","AN-27-0081","Messkonzept","17.300,00"],["20","AN-27-0094","Umsetzungsbegleitung","36.700,00"]],[14,35,70,35]),S,p("Gesamtwert netto EUR 54.000,00 / USt. 19 % EUR 10.260,00 / brutto EUR 64.260,00"),p("Zahlungsbedingung Z045: 45 Tage netto")])
ex(n,"4501993327","2027-04-12","Silberquarz Keramik GmbH","Energieeffizienz Brennöfen",5400000,"2027-04-19","2028-02-18","45")

CL=["Der Auftragnehmer erbringt die Leistungen nach dem anerkannten Stand der Technik und setzt nur qualifiziertes Personal ein. Ein Wechsel des eingesetzten Personals bedarf der vorherigen Zustimmung in Textform.",
"Nutzungsrechte an sämtlichen Arbeitsergebnissen gehen mit vollständiger Bezahlung auf den Auftraggeber über. Vorbestehende Werkzeuge und Methoden des Auftragnehmers bleiben hiervon unberührt.",
"Der Auftragnehmer haftet bei leichter Fahrlässigkeit nur für die Verletzung wesentlicher Vertragspflichten und begrenzt auf den vorhersehbaren, vertragstypischen Schaden, höchstens 500.000,00 EUR je Schadensfall.",
"Vertrauliche Informationen sind während der Laufzeit und fünf Jahre danach geheim zu halten. Dies gilt nicht für Informationen, die allgemein bekannt sind oder ohne Verstoß bekannt werden.",
"Mängelansprüche verjähren in 24 Monaten ab Abnahme. Die Abnahme gilt als erteilt, wenn der Auftraggeber nicht innerhalb von 15 Tagen nach Bereitstellung wesentliche Mängel rügt.",
"Bei Verzug schuldet der Auftragnehmer eine Vertragsstrafe von 0,2 % je Werktag, höchstens 5 % der Auftragssumme. Weitergehende Schadensersatzansprüche bleiben vorbehalten."]
def terms(k): return [p(f"§ {i+1} {CL[i%6]} Ergänzend gilt Anlage {i+1} der Einkaufsbedingungen in der Fassung vom 01.{i%12+1:02}.2024.") for i in range(k)]
n="N13_long_total_after_cap.pdf"
build(n,[heading("Donaulicht Energie AG",16),S,*SUP,S,plain([["Bestellnummer:","DLE-27-60031"],["Bestelldatum:","03.05.2027"],["Projekt:","Netzleitstellen-Migration"]],[40,110]),S,
 p("Phase 1, Nettosumme 40.000,00 € (Leistungszeitraum 01.06.2027 bis 31.12.2027)."),p("Weitere Phasen, Gesamtsumme und Zahlungsplan siehe Schlussblatt nach den Einkaufsbedingungen."),S,*terms(72),PageBreak(),heading("Schlussblatt",14),
 p("Phase 2, netto 55.000,00 € (01.01.2028 bis 30.09.2028)"),p("Gesamtsumme netto 95.000,00 €, 19 % MwSt. 18.050,00 €, brutto 113.050,00 €"),p("Leistungszeitraum insgesamt 01.06.2027 bis 30.09.2028"),p("Zahlungsziel: 45 Tage. Raten: 40.000,00 € am 31.12.2027, 55.000,00 € am 30.09.2028.")])
ex(n,"DLE-27-60031","2027-05-03","Donaulicht Energie AG","Netzleitstellen-Migration",9500000,"2027-06-01","2028-09-30","45",[("2027-12-31",4000000),("2028-09-30",5500000)])

n="N14_ratecard_over_ctx.pdf"
rows=[["Nr.","Datum","Einsatz","Std.","Satz","Betrag"]]; tot=0
from datetime import date,timedelta
d=date(2027,7,1)
for i in range(330):
    hrs=4+i%5; tot+=hrs*140; rows.append([f"{i+1:03}",(d+timedelta(days=i)).strftime("%d.%m.%Y"),"Testbegleitung",f"{hrs},00","140,00",f"{hrs*140:,.2f}".replace(",","X").replace(".",",").replace("X",".")])
de=lambda c:f"{c:,.2f}".replace(",","X").replace(".",",").replace("X",".")
build(n,[heading("Mobilitas Ticketing GmbH",16),S,*SUP,S,plain([["Bestellnummer:","MT-2027-5508"],["Bestelldatum:","14.06.2027"],["Projekt:","Testbegleitung Ticketsystem"],["Leistungszeitraum:","01.07.2027 bis 25.05.2028"],["Zahlungsziel:","30 Tage"]],[40,110]),S,p("Einsatzplan und Preise"),grid(rows,[14,28,50,20,22,30],align_right=(3,4,5)),S,
 plain([["Nettosumme:",de(tot)+" €"],["19 % MwSt.:",de(tot*.19)+" €"],["Bruttosumme:",de(tot*1.19)+" €"]],[40,60])])
ex(n,"MT-2027-5508","2027-06-14","Mobilitas Ticketing GmbH","Testbegleitung Ticketsystem",tot*100,"2027-07-01","2028-05-25","30")

n="N15_logo_client.pdf"
im=Image.new("RGB",(900,160),"#143d59"); ImageDraw.Draw(im).text((40,40),"Brennholt Optik AG",font=ImageFont.load_default(70),fill="white"); b=BytesIO(); im.save(b,"PNG"); b.seek(0)
build(n,[RLImage(b,width=90*mm,height=16*mm,hAlign="LEFT"),S,*SUP,S,heading("BESTELLUNG",14),plain([["Nr.","B-27/30988"],["Datum","01.09.2027"],["Ansprechpartner","Zentraleinkauf, Frau Musterfrau"],["Projekt","Lieferantenaudit Glasrohlinge"],["Leistungszeitraum","20.09.2027 bis 31.03.2028"]],[40,110]),S,
 p("Versand der Ware an: Spedition Ackermann Logistik GmbH, Tor 4, 99877 Brennholt"),S,plain([["Summe netto","18.750,00 €"],["19 % MwSt.","3.562,50 €"],["Gesamtbetrag","22.312,50 €"]],[40,40]),S,p("Zahlungsziel: 30 Tage netto"),Spacer(1,40),p("Vorstand: Dr. E. Beispiel, M. Probe. Amtsgericht Brennholt HRB 00000",SMALL)])
ex(n,"B-27/30988","2027-09-01","Brennholt Optik AG","Lieferantenaudit Glasrohlinge",1875000,"2027-09-20","2028-03-31","30")

n="N16_wrapped_table.pdf"
w=lambda s:Paragraph(s,A)
build(n,[p("<b>Versicherungskammer Musterwald Anstalt des öffentlichen Rechts</b>"),p("Waldring 100, 99888 Musterwald",SMALL),S,*SUP,S,
 grid([["Bestellnummer","Bestelldatum","Projektbezeichnung","Zahlungsziel"],[w("VKM-BE-<br/>2027-00771"),w("18.10.<br/>2027"),w("Konsolidierung der Schadensbearbeitung und Einführung eines einheitlichen Aktenplans"),w("30 Tage")]],[35,28,70,30],align_right=()),S,
 grid([["Pos.","Leistungsbeschreibung","Zeitraum","Betrag (netto)"],["1",w("Ist-Aufnahme in vier Regionaldirektionen einschließlich Interviews mit Fachabteilungen"),w("01.11.2027 bis 29.02.2028"),w("31.200,00 €")],["2",w("Soll-Konzept und Aktenplan, Abstimmung mit Personalrat"),w("01.03.2028 bis 31.08.2028"),w("44.800,00 €")]],[12,80,40,35],align_right=()),S,
 p("Gesamt (netto) 76.000,00 €<br/>19 % Umsatzsteuer 14.440,00 €<br/>Gesamt (brutto) 90.440,00 €")])
ex(n,"VKM-BE-2027-00771","2027-10-18","Versicherungskammer Musterwald Anstalt des öffentlichen Rechts","Konsolidierung der Schadensbearbeitung und Einführung eines einheitlichen Aktenplans",7600000,"2027-11-01","2028-08-31","30")

n="N17_usd_us_dates.pdf"
build(n,[heading("Palmetto Sample Devices Inc.",16,"#7a2e1d"),p("400 Example Blvd, Springfield, USA",SMALL),S,heading("Purchase Order",14),plain([["PO #","PSD-009914"],["PO Date","03/04/2027"],["Vendor","Musterberg Beratung GmbH"],["Project","EU Market Entry Study"],["Period of performance","04/05/2027 - 10/08/2027"]],[50,100]),S,
 grid([["Line","Description","Amount"],["1","Regulatory research","$38,000.00"],["2","Market sizing","$50,000.00"]],[16,100,35]),S,plain([["Total (USD)","$88,000.00"],["Sales tax","exempt"]],[40,40]),S,p("Terms: Net 45. Payments: $38,000.00 on 06/07/2027, $50,000.00 on 10/08/2027.")])
ex(n,"PSD-009914","2027-03-04","Palmetto Sample Devices Inc.","EU Market Entry Study",8800000,"2027-04-05","2027-10-08","45",[("2027-06-07",3800000),("2027-10-08",5000000)])

n="N18_missing_dates_misleading.pdf"
build(n,[heading("Autohaus Kranzler GmbH & Co. KG",15),S,*SUP,S,p("<b>Bestellung AK-3307</b>"),p("Betreff: CRM-Auswahl Werkstatt"),S,
 p("Vielen Dank für Ihr Angebot vom 06.04.2027 über 29.900,00 € netto. Im Gespräch am 13.04.2027 haben wir uns auf einen Festpreis von 26.500,00 € netto (31.535,00 € inkl. 19 % MwSt.) geeinigt."),
 p("Zum Vergleich: Das Vorjahresprojekt lief vom 01.02.2026 bis 31.07.2026 mit einem Auftragswert netto von 48.000,00 €."),p("Die Termine stimmen wir noch ab, die Leistung soll möglichst bald beginnen. Ihr Angebot war bis 30.06.2027 gültig."),p("Es gelten unsere üblichen Zahlungsbedingungen.")])
ex(n,"AK-3307","","Autohaus Kranzler GmbH & Co. KG","CRM-Auswahl Werkstatt",2650000,"","","")
(HERE/"expected.json").write_text(json.dumps(T,indent=1,ensure_ascii=False))
print(len(T))
