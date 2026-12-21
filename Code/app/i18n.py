"""The texts of the app in German.

All texts are written in English in the code and in the templates. This dictionary says what a German
reader sees instead. A text is translated when it is shown, not when it is made. So a message that was
stored in the database appears in the language of the person who reads it, and a text without an entry
here is simply shown in English.

{} stands for a part that changes, such as an amount or a name. The first entry that fits is used.
"""
import re
from functools import lru_cache

LANGUAGES = {"en": "English", "de": "Deutsch"}

DE = {
    # --- sentences that are added to another message. They must stand first. ---
    "{} The offline rules were used instead.": "{} Stattdessen wurden die Offline-Regeln verwendet.",
    "{} The values below are from the earlier reading.": "{} Die Werte unten stammen vom vorigen Lesen.",
    "{} Correct this, or tick the box.": "{} Korrigieren Sie das, oder setzen Sie das Häkchen.",
    "{} Please enter it.": "{} Bitte geben Sie den Wert ein.",
    "{} If it stays empty, 30 days are used.": "{} Bleibt das Feld leer, gelten 30 Tage.",
    "{} The order is long, and an AI reader gets only its beginning and end.":
        "{} Die Bestellung ist lang, und ein KI-Modell bekommt nur Anfang und Ende.",
    "{} This is not a valid value.": "{} Das ist kein gültiger Wert.",
    "{} But the payments add up to {}, and the PDF shows a total for this amount, so it was entered.":
        "{} Die Zahlungen ergeben aber {}, und dazu steht im PDF eine passende Gesamtsumme. Deshalb wurde dieser Betrag"
        " eingetragen.",
    "{} But only {} plus VAT gives the total of {} in the PDF, so that amount was entered.":
        "{} Aber nur {} plus MwSt. ergibt die Gesamtsumme von {} im PDF. Deshalb wurde dieser Betrag eingetragen.",
    "Payment {}: {}": "Zahlung {}: {}",
    "Not marked as paid. {}": "Nicht als bezahlt markiert. {}",

    # --- every page ---
    "Project Register": "Projektregister",
    "Skip to content": "Zum Inhalt springen",
    "Main": "Hauptmenü",
    "Overview": "Übersicht",
    "Projects": "Projekte",
    "Invoices": "Rechnungen",
    "Purchase orders": "Bestellungen",
    "Excel import": "Excel-Import",
    "Change log": "Änderungsprotokoll",
    "Prompt": "Prompt",
    "Settings": "Einstellungen",
    "Users": "Benutzer",
    "overdue": "überfällig",
    "Admin": "Admin",
    "PM": "PL",
    "Sign out": "Abmelden",
    "Demo system. All companies, people and amounts are invented.":
        "Demosystem. Alle Firmen, Personen und Beträge sind erfunden.",
    "Error": "Fehler",
    "Page {} of the purchase order": "Seite {} der Bestellung",
    "Page {} of {}": "Seite {} von {}",
    "Pages": "Seiten",
    "Previous": "Zurück",
    "Next": "Weiter",
    "Newer": "Neuere",
    "Older": "Ältere",
    "Actions": "Aktionen",
    "Save": "Speichern",
    "Cancel": "Abbrechen",
    "Add": "Hinzufügen",
    "Remove": "Entfernen",
    "Filter": "Filtern",
    "Clear": "Zurücksetzen",
    "Search": "Suche",
    "All": "Alle",
    "Choose": "Bitte wählen",
    "Total": "Summe",
    "Status": "Status",
    "to": "bis",
    "default": "Standard",

    # --- words for counting, and the kinds of entries in the change log ---
    "project": "Projekt",
    "projects": "Projekte",
    "payment": "Zahlung",
    "payments": "Zahlungen",
    "invoice": "Rechnung",
    "invoices": "Rechnungen",
    "purchase order": "Bestellung",
    "purchase orders": "Bestellungen",
    "day": "Tag",
    "days": "Tage",
    "second": "Sekunde",
    "seconds": "Sekunden",
    "budget": "Budget",
    "user": "Benutzer",
    "settings": "Einstellungen",
    "practice area": "Bereich",
    "prompt": "Prompt",
    "import": "Import",
    "export": "Export",
    "cleanup": "Bereinigung",

    # --- status names ---
    "Planned": "Geplant",
    "Active": "Aktiv",
    "On hold": "Pausiert",
    "Completed": "Abgeschlossen",
    "Cancelled": "Abgebrochen",
    "Overdue": "Überfällig",
    "Invoice to send": "Abzurechnen",
    "Open": "Offen",
    "Paid": "Bezahlt",
    "Partly paid": "Teilweise bezahlt",
    "Reading": "Wird gelesen",
    "Not read": "Nicht gelesen",
    "To check": "Zu prüfen",
    "Confirmed": "Bestätigt",
    "Rejected": "Abgelehnt",

    # --- sign in, password, error pages ---
    "Sign in": "Anmelden",
    "Username": "Benutzername",
    "Password": "Passwort",
    "There are no users yet. Run manage.py demo or manage.py create-admin on the server.":
        "Es gibt noch keine Benutzer. Führen Sie auf dem Server manage.py demo oder manage.py create-admin aus.",
    "Username or password is wrong.": "Benutzername oder Passwort ist falsch.",
    "Too many failed attempts. Try again in five minutes.":
        "Zu viele Fehlversuche. Versuchen Sie es in fünf Minuten noch einmal.",
    "Too many attempts. Try again in five minutes.": "Zu viele Versuche. Versuchen Sie es in fünf Minuten noch einmal.",
    "Change password": "Passwort ändern",
    "Current password": "Aktuelles Passwort",
    "New password": "Neues Passwort",
    "At least {} characters.": "Mindestens {} Zeichen.",
    "Use at least {} characters.": "Verwenden Sie mindestens {} Zeichen.",
    "The current password is wrong.": "Das aktuelle Passwort ist falsch.",
    "Choose a password that differs from the current one.": "Wählen Sie ein anderes Passwort als das aktuelle.",
    "Password changed. Other devices were signed out.": "Passwort geändert. Andere Geräte wurden abgemeldet.",
    "Your password was set by an admin. Please choose your own one first.":
        "Ihr Passwort wurde von einem Admin vergeben. Bitte wählen Sie zuerst ein eigenes.",
    "Go to the overview": "Zur Übersicht",
    "No access": "Kein Zugriff",
    "This page or project belongs to someone else. Ask an admin if you need access.":
        "Diese Seite oder dieses Projekt gehört jemand anderem. Wenden Sie sich an einen Admin, wenn Sie Zugriff brauchen.",
    "Not found": "Nicht gefunden",
    "This entry does not exist.": "Diesen Eintrag gibt es nicht.",
    "Form expired": "Formular abgelaufen",
    "Your session has changed since this form was opened. Go back, reload the page and try again.":
        "Ihre Sitzung hat sich geändert, seit dieses Formular geöffnet wurde. Gehen Sie zurück, laden Sie die Seite neu"
        " und versuchen Sie es noch einmal.",
    "Changed by someone else": "Von jemand anderem geändert",
    "Another person saved this entry after you opened it. Nothing was overwritten. Reload it and enter your change again.":
        "Jemand anderes hat diesen Eintrag gespeichert, nachdem Sie ihn geöffnet haben. Es wurde nichts überschrieben."
        " Laden Sie den Eintrag neu und geben Sie Ihre Änderung noch einmal ein.",
    "Request not possible": "Anfrage nicht möglich",
    "This page does not exist or cannot be opened this way.": "Diese Seite gibt es nicht, oder sie lässt sich so nicht öffnen.",
    "Something went wrong": "Etwas ist schiefgegangen",
    "Your last change was not saved. The error is in the log file of the server.":
        "Ihre letzte Änderung wurde nicht gespeichert. Der Fehler steht in der Protokolldatei des Servers.",
    "The file is larger than 10 MB.": "Die Datei ist größer als 10 MB.",
    "Choose a file first.": "Wählen Sie zuerst eine Datei aus.",

    # --- overview and invoices ---
    "All projects": "Alle Projekte",
    "My projects": "Meine Projekte",
    "Export to Excel": "Excel-Export",
    "Open, not yet due": "Offen, noch nicht fällig",
    "Ready to invoice": "Abzurechnen",
    "Active contracts, net": "Aktive Aufträge, netto",
    "waiting to be checked and confirmed.": "noch zu prüfen und zu bestätigen.",
    "Overdue invoices": "Überfällige Rechnungen",
    "Late": "Verspätung",
    "No invoice is overdue.": "Keine Rechnung ist überfällig.",
    "No planned payment is waiting for its invoice.": "Keine geplante Zahlung wartet auf ihre Rechnung.",
    "Budget by year": "Budget nach Jahren",
    "No budgets yet.": "Noch keine Budgets.",
    "Filter by status": "Nach Status filtern",
    "Due or planned": "Fällig oder geplant",
    "Nothing here.": "Keine Einträge.",
    "Total of all {} payments": "Summe aller {} Zahlungen",
    "Mark as paid": "Als bezahlt buchen",
    "Undo paid": "Buchung zurücknehmen",
    "Enter invoice": "Rechnung erfassen",
    "{} paid on": "{} bezahlt am",
    "Undo paid for {}": "Buchung zurücknehmen für {}",
    "Invoice {} marked as paid on {}.": "Rechnung {} ist als bezahlt am {} gebucht.",
    "Invoice {} is no longer marked as paid, and nothing is recorded as received. If a part has arrived, enter it in the"
    " payment.":
        "Rechnung {} gilt nicht mehr als bezahlt, und es ist kein Geldeingang eingetragen. Ist ein Teil eingegangen,"
        " tragen Sie ihn bei der Zahlung ein.",

    # --- projects ---
    "New project": "Neues Projekt",
    "Edit project": "Projekt bearbeiten",
    "Create a project": "Projekt anlegen",
    "Create project": "Projekt anlegen",
    "Save project": "Projekt speichern",
    "Export this list to Excel": "Diese Liste nach Excel exportieren",
    "Number, title, client, PO": "Nummer, Titel, Kunde, Bestellung",
    "Running in": "Läuft im Jahr",
    "Any year": "Alle Jahre",
    "No project matches.": "Kein passendes Projekt.",
    "Project": "Projekt",
    "Number": "Nummer",
    "Title": "Titel",
    "Client": "Kunde",
    "Project manager": "Projektleitung",
    "Practice area": "Bereich",
    "Period": "Laufzeit",
    "Start": "Beginn",
    "End": "Ende",
    "Start date": "Startdatum",
    "End date": "Enddatum",
    "Contract, net": "Auftragswert, netto",
    "Contract value, net": "Auftragswert, netto",
    "Contract value, net, in €": "Auftragswert, netto, in €",
    "Contract value (net)": "Auftragswert (netto)",
    "Payment terms": "Zahlungsziel",
    "Payment terms in days": "Zahlungsziel in Tagen",
    "Payment terms (days)": "Zahlungsziel (Tage)",
    "Old number": "Alte Nummer",
    "Notes": "Bemerkungen",
    "inactive": "nicht aktiv",
    "Fields marked * are required.": "Felder mit * sind Pflichtfelder.",
    "The project number is assigned when you save: start year, practice area, running number.":
        "Die Projektnummer wird beim Speichern vergeben: Startjahr, Bereich, laufende Nummer.",
    "Part of the project number, so it cannot change.": "Teil der Projektnummer, deshalb nicht änderbar.",
    "For example 48.500,00": "Zum Beispiel 48.500,00",
    "For example 12.000,00": "Zum Beispiel 12.000,00",
    "Add further orders later on the project page.": "Weitere Bestellungen können Sie später beim Projekt hinzufügen.",
    "Create yearly budgets, split by the number of months in each year":
        "Jahresbudgets anlegen, verteilt nach der Zahl der Monate in jedem Jahr",
    "Changes to this project": "Änderungen an diesem Projekt",
    "Project {} created.": "Projekt {} wurde angelegt.",
    "Project saved.": "Projekt gespeichert.",
    "{} is required.": "{} fehlt.",
    "{} may have at most {} characters.": "{}: höchstens {} Zeichen.",
    "{} is missing or not a valid date.": "{} fehlt oder ist kein gültiges Datum.",
    "{} must be between 2000 and 2099.": "{} muss zwischen 2000 und 2099 liegen.",
    "{} is not a valid date.": "{} ist kein gültiges Datum.",
    "End date is before the start date.": "Das Enddatum liegt vor dem Startdatum.",
    "Contract value is missing or not an amount, for example 48.500,00.":
        "Der Auftragswert fehlt oder ist kein Betrag, zum Beispiel 48.500,00.",
    "Unknown status.": "Unbekannter Status.",
    "Payment terms must be 0 to 365 days.": "Das Zahlungsziel muss 0 bis 365 Tage sein.",
    "PO date is not a valid date.": "Das Bestelldatum ist kein gültiges Datum.",
    "Choose a project manager.": "Wählen Sie eine Projektleitung.",
    "Choose a practice area.": "Wählen Sie einen Bereich.",
    "All 999 numbers for {}.{} are used.": "Alle 999 Nummern für {}.{} sind vergeben.",

    # --- orders of a project ---
    "Order": "Bestellung",
    "Add order": "Bestellung hinzufügen",
    "Add purchase order": "Bestellung hinzufügen",
    "For an order without a PDF. If you have the PDF, upload it under":
        "Für eine Bestellung ohne PDF. Wenn Sie das PDF haben, laden Sie es unter",
    "and save it to this project.": "hoch und speichern Sie es zu diesem Projekt.",
    "PO number": "Bestellnummer",
    "PO date": "Bestelldatum",
    "Net value": "Nettowert",
    "Net value, in €": "Nettowert, in €",
    "Add the value of this order to the contract value, which is now {}":
        "Den Wert dieser Bestellung zum Auftragswert addieren (bisher {})",
    "Tick this for a new call-off or an amendment. Leave it empty if the contract value already includes this order.":
        "Für einen neuen Abruf oder Nachtrag ankreuzen. Leer lassen, wenn der Auftragswert diese Bestellung schon enthält.",
    "Save order": "Bestellung speichern",
    "Date": "Datum",
    "PDF": "PDF",
    "from {}": "von {}",
    "None": "Keines",
    "Not known": "Nicht bekannt",
    "Remove order {}? The contract value stays as it is.": "Bestellung {} entfernen? Der Auftragswert bleibt unverändert.",
    "Remove order {}": "Bestellung {} entfernen",
    "The value of {} is not known, so the orders cannot be compared with the contract value. To enter it, remove the order"
    " and add it again.":
        "Der Wert von {} ist nicht bekannt. Deshalb lassen sich die Bestellungen nicht mit dem Auftragswert vergleichen."
        " Um ihn einzutragen, entfernen Sie die Bestellung und fügen Sie sie neu hinzu.",
    "The orders add up to {}, the contract value is {}.": "Die Bestellungen ergeben zusammen {}, der Auftragswert ist {}.",
    "An order may be missing.": "Möglicherweise fehlt eine Bestellung.",
    "The contract value may need to be raised.": "Möglicherweise muss der Auftragswert erhöht werden.",
    "No purchase orders.": "Keine Bestellungen.",
    "Order added.": "Bestellung hinzugefügt.",
    "Order removed. Contract value and payments stay as they are.":
        "Bestellung entfernt. Auftragswert und Zahlungen bleiben unverändert.",
    "Enter the order number. If the order has none, write for example “Letter of 14.01.2027”.":
        "Geben Sie die Bestellnummer ein. Hat die Bestellung keine, schreiben Sie zum Beispiel „Schreiben vom 14.01.2027“.",
    "Enter one order number only. Add the other orders one by one.":
        "Geben Sie nur eine Bestellnummer ein. Fügen Sie die anderen Bestellungen einzeln hinzu.",
    "The order number may have at most 100 characters.": "Die Bestellnummer darf höchstens 100 Zeichen haben.",
    "This order is already in the register as {}. An amendment needs a number of its own, for example “{} / 1”.":
        "Diese Bestellung steht schon im Register, beim Projekt {}. Ein Nachtrag braucht eine eigene Nummer, zum Beispiel"
        " „{} / 1“.",
    "Order date is not a valid date.": "Das Bestelldatum ist kein gültiges Datum.",
    "Net value is missing or not an amount, for example 12.000,00.":
        "Der Nettowert fehlt oder ist kein Betrag, zum Beispiel 12.000,00.",
    "This order comes from a confirmed PDF. Only an admin can remove it.":
        "Diese Bestellung stammt aus einem bestätigten PDF. Nur ein Admin kann sie entfernen.",
    "Order {} of this client is already in project {}. Please check whether both projects have the same order.":
        "Bestellung {} dieses Kunden steht schon im Projekt {}. Bitte prüfen Sie, ob beide Projekte dieselbe Bestellung haben.",

    # --- budgets ---
    "Year": "Jahr",
    "Actual": "Ist",
    "Planned, €": "Geplant, €",
    "Actual, €": "Ist, €",
    "Planned {}, in euros": "Geplant {}, in Euro",
    "Actual {}, in euros": "Ist {}, in Euro",
    "Planned, in euros": "Geplant, in Euro",
    "{} of the contract value is not yet in the budget.": "{} des Auftragswerts sind noch nicht im Budget.",
    "The budget is {} higher than the contract value.": "Das Budget ist um {} höher als der Auftragswert.",
    "Save budget": "Budget speichern",
    "To remove a year, clear the whole row.": "Um ein Jahr zu entfernen, leeren Sie die ganze Zeile.",
    "Budget saved.": "Budget gespeichert.",
    "A budget row has an amount but no year. Enter the year, or clear the amounts.":
        "Eine Budgetzeile hat einen Betrag, aber kein Jahr. Geben Sie das Jahr ein, oder löschen Sie die Beträge.",
    "Budget row {}: enter a year and amounts such as 48.500,00.":
        "Budgetzeile {}: Geben Sie ein Jahr und Beträge wie 48.500,00 ein.",
    "Each year can appear only once in the budget.": "Jedes Jahr darf im Budget nur einmal vorkommen.",
    "Budget years must be between 2000 and 2099.": "Budgetjahre müssen zwischen 2000 und 2099 liegen.",

    # --- payments ---
    "Payment schedule": "Zahlungsplan",
    "Payment": "Zahlung",
    "Add payment": "Zahlung hinzufügen",
    "Edit payment": "Zahlung bearbeiten",
    "Save payment": "Zahlung speichern",
    "Remove payment": "Zahlung entfernen",
    "Remove this payment from the schedule?": "Diese Zahlung aus dem Zahlungsplan entfernen?",
    "Description": "Beschreibung",
    "Amount": "Betrag",
    "Amount, net": "Betrag, netto",
    "Amount (net)": "Betrag (netto)",
    "Amount, net, €": "Betrag, netto, €",
    "Amount, net, in €": "Betrag, netto, in €",
    "Planned for": "Geplant am",
    "Planned date": "Plandatum",
    "Invoice": "Rechnung",
    "Invoice number": "Rechnungsnummer",
    "Invoice date": "Rechnungsdatum",
    "Due": "Fällig am",
    "Due date": "Fälligkeitsdatum",
    "Outstanding": "Offener Betrag",
    "Received": "Erhalten",
    "Received so far, net, in €": "Bisher erhalten, netto, in €",
    "Paid on": "Bezahlt am",
    "Paid date": "Zahlungsdatum",
    "Not sent": "Nicht gestellt",
    "Leave empty for {} days after the invoice date.": "Leer lassen für {} Tage nach dem Rechnungsdatum.",
    "Only if the client has paid a part.": "Nur wenn der Kunde einen Teil bezahlt hat.",
    "The day on which everything had arrived.": "Der Tag, an dem alles eingegangen war.",
    "{} of the contract value is not yet in the payment schedule.": "{} des Auftragswerts sind noch nicht im Zahlungsplan.",
    "The payment schedule is {} higher than the contract value.": "Der Zahlungsplan ist um {} höher als der Auftragswert.",
    "No payments planned.": "Keine Zahlungen geplant.",
    "Payment added.": "Zahlung hinzugefügt.",
    "Payment saved.": "Zahlung gespeichert.",
    "Payment removed.": "Zahlung entfernt.",
    "Description is required.": "Die Beschreibung fehlt.",
    "Amount is missing or not valid, for example 12.000,00.": "Der Betrag fehlt oder ist nicht gültig, zum Beispiel 12.000,00.",
    "Planned date is required.": "Das Plandatum fehlt.",
    "Enter the invoice date as well.": "Geben Sie auch das Rechnungsdatum ein.",
    "Enter the invoice number as well.": "Geben Sie auch die Rechnungsnummer ein.",
    "A payment needs an invoice before it can be marked as paid.":
        "Eine Zahlung braucht eine Rechnung, bevor sie als bezahlt gebucht werden kann.",
    "Due date is before the invoice date.": "Das Fälligkeitsdatum liegt vor dem Rechnungsdatum.",
    "Paid date is before the invoice date.": "Das Zahlungsdatum liegt vor dem Rechnungsdatum.",
    "Paid date is in the future.": "Das Zahlungsdatum liegt in der Zukunft.",
    "Received is not an amount, for example 4.000,00.": "„Bisher erhalten“ ist kein Betrag, zum Beispiel 4.000,00.",
    "A payment needs an invoice before money can be received.":
        "Eine Zahlung braucht eine Rechnung, bevor ein Geldeingang eingetragen werden kann.",
    "This is more than the amount of {}. Enter it net, without VAT.":
        "Das ist mehr als der Betrag von {}. Geben Sie den Betrag netto ein, ohne MwSt.",
    "The whole amount has arrived. Enter the date of the payment as well.":
        "Der ganze Betrag ist eingegangen. Geben Sie auch das Datum der Zahlung ein.",
    "This is only a part of the amount. If everything has arrived, enter {}. If not, leave “Paid on” empty.":
        "Das ist nur ein Teil des Betrags. Wenn alles eingegangen ist, geben Sie {} ein. Wenn nicht, lassen Sie „Bezahlt am“"
        " leer.",
    "This payment is marked as paid. Only an admin can change it.":
        "Diese Zahlung ist als bezahlt gebucht. Nur ein Admin kann sie ändern.",
    "{} of an issued invoice can only be changed by an admin.": "{} einer gestellten Rechnung kann nur ein Admin ändern.",
    "The invoice number": "Die Rechnungsnummer",
    "The invoice date": "Das Rechnungsdatum",
    "The amount": "Den Betrag",
    "The due date": "Das Fälligkeitsdatum",
    "Only an admin can lower the amount that was already received.":
        "Den bereits erhaltenen Betrag kann nur ein Admin verringern.",
    "Invoice number {} is already used.": "Die Rechnungsnummer {} ist schon vergeben.",
    "Invoice {} was cancelled. Use a new number.": "Rechnung {} wurde storniert. Verwenden Sie eine neue Nummer.",
    "This payment is already marked as paid, or it has no invoice yet.":
        "Diese Zahlung ist schon als bezahlt gebucht, oder sie hat noch keine Rechnung.",
    "This payment has an invoice, so it cannot be removed.": "Diese Zahlung hat eine Rechnung und kann nicht entfernt werden.",
    "Cancel invoice": "Rechnung stornieren",
    "Reason for cancelling invoice {}": "Grund für die Stornierung der Rechnung {}",
    "The payment can then be invoiced again under a new number. {} is never used again.":
        "Danach kann für die Zahlung eine Rechnung mit neuer Nummer gestellt werden. {} wird nie wieder verwendet.",
    "Enter the reason for cancelling the invoice.": "Geben Sie den Grund für die Stornierung ein.",
    "Only an invoice without any money received can be cancelled.":
        "Nur eine Rechnung ohne Geldeingang kann storniert werden.",
    "Invoice {} cancelled. The payment can be invoiced again.":
        "Rechnung {} ist storniert. Für die Zahlung kann eine neue Rechnung gestellt werden.",

    # --- purchase orders: list, reading, check ---
    "PDF from the client": "PDF vom Kunden",
    "Read with": "Lesen mit",
    "Reader": "Gelesen mit",
    "Read PDF": "PDF lesen",
    "Uploading the PDF.": "Das PDF wird hochgeladen.",
    "You can keep working while a model reads the PDF. It is read on this network only. Nothing is saved to the register"
    " until you confirm the values.":
        "Sie können weiterarbeiten, während ein Modell das PDF liest. Es wird nur in diesem Netzwerk gelesen. Ins Register"
        " kommt erst etwas, wenn Sie die Werte bestätigen.",
    "Uploaded purchase orders": "Hochgeladene Bestellungen",
    "File": "Datei",
    "Uploaded": "Hochgeladen",
    "By": "Von",
    "Offline rules": "Offline-Regeln",
    "offline rules": "Offline-Regeln",
    "the offline rules": "den Offline-Regeln",
    "No purchase orders yet. Upload a PDF above.": "Noch keine Bestellungen. Laden Sie oben ein PDF hoch.",
    "Reading purchase order": "Bestellung wird gelesen",
    "Reading with {}, started {} {} ago. This usually takes 15 to 40 seconds.":
        "Gelesen wird mit {}, begonnen vor {} {}. Das dauert meist 15 bis 40 Sekunden.",
    "Waiting for {}.": "Warten auf das Lesen mit {}.",
    "1 other order is read before this one.": "Vorher wird noch 1 andere Bestellung gelesen.",
    "{} other orders are read before this one.": "Vorher werden noch {} andere Bestellungen gelesen.",
    "This order is next.": "Diese Bestellung ist als Nächste an der Reihe.",
    "This page shows the result as soon as it is there. You can also close it and come back later: the order stays in the"
    " list of":
        "Diese Seite zeigt das Ergebnis, sobald es da ist. Sie können sie auch schließen und später wiederkommen: Die"
        " Bestellung bleibt in der Liste der",
    "Cancel reading": "Lesen abbrechen",
    "Purchase order was not read": "Bestellung wurde nicht gelesen",
    "Read the PDF again, for example with another reader. Or reject it and":
        "Lesen Sie das PDF noch einmal, zum Beispiel mit einer anderen Lesemethode. Oder lehnen Sie es ab und",
    "enter the project by hand": "legen Sie das Projekt von Hand an",
    "Read again with": "Noch einmal lesen mit",
    "Read again": "Noch einmal lesen",
    "Reading the PDF again.": "Das PDF wird noch einmal gelesen.",
    "Reject": "Ablehnen",
    "Reject this purchase order? Nothing will be saved to the register.":
        "Diese Bestellung ablehnen? Es wird nichts im Register gespeichert.",
    "Download PDF": "PDF herunterladen",
    "Check": "Prüfen",
    "Check {}": "{} prüfen",
    "Check purchase order": "Bestellung prüfen",
    "Purchase order": "Bestellung",
    "read with {} in {} s": "gelesen mit {} in {} s",
    "prompt version {}": "Prompt-Version {}",
    "This PDF contains text that a person cannot see, or text printed over other text. Hidden text was not given to the"
    " reader. Please be careful with this order. Found: “{}”":
        "Dieses PDF enthält Text, den man nicht sehen kann, oder Text, der über anderem Text liegt. Der versteckte Text"
        " wurde nicht mitgelesen. Seien Sie bei dieser Bestellung bitte vorsichtig. Gefunden: „{}“",
    "This PDF contains comments or form fields. The reader does not read them, so please check them yourself.":
        "Dieses PDF enthält Kommentare oder Formularfelder. Sie werden nicht mitgelesen. Bitte prüfen Sie sie selbst.",
    "This order is very long. An AI reader gets only its beginning and end. The checks use the whole text.":
        "Diese Bestellung ist sehr lang. Ein KI-Modell bekommt nur Anfang und Ende. Die Prüfungen nutzen den ganzen Text.",
    "This exact PDF was already saved to project {}.": "Genau dieses PDF wurde schon zum Projekt {} gespeichert.",
    "PDF pages": "Seiten des PDF",
    "Text as the reader sees it": "Text, wie er gelesen wird",
    "Click into a field to see where its value is in the PDF.":
        "Klicken Sie in ein Feld, um zu sehen, wo der Wert im PDF steht.",
    "1 point needs your attention.": "1 Punkt braucht Ihre Aufmerksamkeit.",
    "{} points need your attention.": "{} Punkte brauchen Ihre Aufmerksamkeit.",
    "Not saved yet. Please look at the marked fields.": "Noch nicht gespeichert. Bitte sehen Sie sich die markierten Felder an.",
    "Project title": "Projekttitel",
    "I checked this value": "Ich habe diesen Wert geprüft",
    "I checked the payments": "Ich habe die Zahlungen geprüft",
    "I have seen this": "Ich habe das gesehen",
    "I compared these values with the PDF": "Ich habe diese Werte mit dem PDF verglichen",
    "No payment schedule was found in the PDF. Add the payments here or later in the project.":
        "Im PDF wurde kein Zahlungsplan gefunden. Ergänzen Sie die Zahlungen hier oder später beim Projekt.",
    "Add a payment": "Zahlung ergänzen",
    "Save to": "Speichern in",
    "A new project": "Ein neues Projekt",
    "Save to this project anyway": "Trotzdem zu diesem Projekt speichern",
    "Add the value of this order to the contract value": "Den Wert dieser Bestellung zum Auftragswert addieren",
    "The order and its payments are added. Title and period of the project stay as they are. Please adjust the yearly budget"
    " afterwards.":
        "Die Bestellung und ihre Zahlungen werden hinzugefügt. Titel und Laufzeit des Projekts bleiben unverändert. Bitte"
        " passen Sie danach das Jahresbudget an.",
    "Confirm and save": "Bestätigen und speichern",
    "on {}": "am {}",
    "saved to": "gespeichert zu",
    "{}, as read": "{}, wie gelesen",
    "Corrected by hand": "Von Hand korrigiert",
    "{} changed to {}": "{} geändert in {}",
    "empty": "leer",
    "Correct this, or tick the box to say that you checked it.":
        "Korrigieren Sie das, oder bestätigen Sie mit dem Häkchen, dass Sie es geprüft haben.",
    "Please confirm that you compared the values with the PDF.":
        "Bitte bestätigen Sie, dass Sie die Werte mit dem PDF verglichen haben.",
    "This project belongs to {}, not to {}.": "Dieses Projekt gehört zum Kunden {}, nicht zu {}.",
    "This order is already in the register as {}. It is the same PDF.":
        "Diese Bestellung steht schon im Register, beim Projekt {}. Es ist dasselbe PDF.",
    "The payments add up to {}, the order value is {}.": "Die Zahlungen ergeben zusammen {}, der Bestellwert ist {}.",
    "Purchase order saved to project {}.": "Die Bestellung wurde zum Projekt {} gespeichert.",
    "Purchase order rejected. Nothing was saved to the register.":
        "Bestellung abgelehnt. Es wurde nichts im Register gespeichert.",
    "Reading was cancelled.": "Das Lesen wurde abgebrochen.",
    "An unexpected error happened. The details are in the log file of the server.":
        "Ein unerwarteter Fehler ist aufgetreten. Einzelheiten stehen in der Protokolldatei des Servers.",

    # --- what the checks of a purchase order say ---
    "Not found in the PDF.": "Im PDF nicht gefunden.",
    "The PDF breaks this number over two lines. “{}” was completed.":
        "Diese Nummer ist im PDF auf zwei Zeilen verteilt. „{}“ wurde ergänzt.",
    "“{}” is very short for an order number.": "„{}“ ist für eine Bestellnummer sehr kurz.",
    "The PDF gives only “{}”. Please enter the day.": "Im PDF steht nur „{}“. Bitte geben Sie den Tag ein.",
    "“{}” can mean day/month or month/day. This date was read as {}.":
        "„{}“ kann Tag/Monat oder Monat/Tag bedeuten. Gelesen wurde {}.",
    "{}, so the name at the top of the PDF was entered. Is this the client?":
        "{}. Deshalb wurde der Name oben im PDF eingetragen. Ist das der Kunde?",
    "{} is our own company": "{} ist unsere eigene Firma",
    "The reader did not name a client": "Es wurde kein Kunde gelesen",
    "{} is our own company. The client is the one who sent the order.":
        "{} ist unsere eigene Firma. Der Kunde ist der Absender der Bestellung.",
    "The title may go on in the next line of the PDF: “{}”. Please complete it.":
        "Der Titel geht im PDF vielleicht in der nächsten Zeile weiter: „{}“. Bitte ergänzen Sie ihn.",
    "The PDF says “{}”. This was read as 0 days.": "Im PDF steht „{}“. Das wurde als 0 Tage gelesen.",
    "In the PDF, {} days is the limit for a cash discount. Please enter the normal payment term.":
        "{} Tage sind im PDF die Frist für Skonto. Bitte geben Sie das normale Zahlungsziel ein.",
    "“{}” does not stand near a word about payment. Is it the payment term?":
        "Neben „{}“ steht im PDF nichts über die Zahlung. Ist das das Zahlungsziel?",
    "The order is in {}. The register works in euros only.": "Die Bestellung lautet auf {}. Das Register rechnet nur in Euro.",
    "The reader returned “{}”.": "Gelesen wurde „{}“.",
    "The reader returned no net amount.": "Es wurde kein Nettobetrag gelesen.",
    "The order says “{}”, so the total of {} was entered as the net amount.":
        "In der Bestellung steht „{}“. Deshalb wurde die Gesamtsumme von {} als Nettobetrag eingetragen.",
    "The PDF gives only an amount with VAT ({}). Please enter the net amount.":
        "Im PDF steht nur ein Betrag mit MwSt. ({}). Bitte geben Sie den Nettobetrag ein.",
    "This value does not appear in the PDF. The reader may have made it up.":
        "Dieser Wert steht nicht im PDF. Er ist möglicherweise erfunden.",
    "The PDF shows several totals, also {} net. Which one was ordered?":
        "Im PDF stehen mehrere Summen, auch {} netto. Welche wurde bestellt?",
    "Net plus {} % VAT is {}, but the gross amount read is {}. Please check the PDF.":
        "Netto plus {} % MwSt. ergibt {}, als Bruttobetrag wurde aber {} gelesen. Bitte prüfen Sie das PDF.",
    "The PDF shows no matching total with VAT. Please check that this is the net amount of the whole order.":
        "Im PDF steht keine passende Gesamtsumme mit MwSt. Bitte prüfen Sie, ob das der Nettobetrag der ganzen Bestellung ist.",
    "The order gives a discount: “{}”. Is this the amount after the discount?":
        "Die Bestellung nennt einen Rabatt: „{}“. Ist das der Betrag nach Abzug?",
    "The order lists optional items: “{}”. Is this the amount without them?":
        "Die Bestellung enthält optionale Positionen: „{}“. Ist das der Betrag ohne sie?",
    "The reader returned “{}”. But the PDF says “{} {}”, so that name was entered.":
        "Gelesen wurde „{}“. Im PDF steht aber „{} {}“, deshalb wurde dieser Name eingetragen.",
    "The order names other companies too: {}. Is this the client?":
        "Die Bestellung nennt auch andere Firmen: {}. Ist das der Kunde?",
    "The reader returned no valid date. The only period in the PDF is “{}”, so it was entered.":
        "Es wurde kein gültiges Datum gelesen. Der einzige Zeitraum im PDF ist „{}“, deshalb wurde er eingetragen.",
    "The PDF also gives the period “{}”, which starts earlier.": "Im PDF steht auch der Zeitraum „{}“, der früher beginnt.",
    "The PDF also gives the period “{}”, which ends later.": "Im PDF steht auch der Zeitraum „{}“, der später endet.",
    "The end date is before the start date.": "Das Enddatum liegt vor dem Startdatum.",
    "The PDF also gives “{}” with a matching label. Which one is right?":
        "Im PDF steht hinter einer passenden Bezeichnung auch „{}“. Was ist richtig?",
    "The reader returned no valid value. “{}” stands after a matching label, so it was entered.":
        "Es wurde kein gültiger Wert gelesen. „{}“ steht hinter einer passenden Bezeichnung und wurde deshalb eingetragen.",
    "The reader used {} for {} fields, but the PDF does not print it that often.":
        "{} wurde für {} Felder verwendet, steht aber nicht so oft im PDF.",
    "The reader returned “{}”, which is not a valid value.": "Gelesen wurde „{}“. Das ist kein gültiger Wert.",
    "The reader returned “{}”. In the PDF this stands after “{}”, so it was not entered.":
        "Gelesen wurde „{}“. Im PDF steht das hinter „{}“, deshalb wurde es nicht eingetragen.",
    "This order changes an earlier one (“{}”). Please check that dates, amount and payments are the new ones.":
        "Diese Bestellung ändert eine frühere („{}“). Bitte prüfen Sie, ob Termine, Betrag und Zahlungen die neuen sind.",
    "This PDF contains text that a person cannot see, or text printed over other text.":
        "Dieses PDF enthält Text, den man nicht sehen kann, oder Text, der über anderem Text liegt.",
    "The reader returned ordered items as payments. They were left out, because the order mentions no payment plan.":
        "Als Zahlungen wurden bestellte Positionen gelesen. Sie wurden weggelassen, weil die Bestellung keinen Zahlungsplan"
        " nennt.",
    "The order does not mention a payment plan. These may be ordered items.":
        "Die Bestellung nennt keinen Zahlungsplan. Das sind vielleicht bestellte Positionen.",
    "The PDF mentions payments (“{}”), but none were read. Please add them.":
        "Im PDF werden Zahlungen genannt („{}“), es wurde aber keine gelesen. Bitte ergänzen Sie sie.",
    "Several payments have the same date. These may be ordered items, not payments.":
        "Mehrere Zahlungen haben dasselbe Datum. Das sind vielleicht bestellte Positionen und keine Zahlungen.",
    "The payments add up to {}, the net amount is {}.": "Die Zahlungen ergeben zusammen {}, der Nettobetrag ist {}.",
    "Some payments could not be matched with the PDF.": "Einige Zahlungen ließen sich im PDF nicht wiederfinden.",
    "The payment dates can mean day/month or month/day. Please check them.":
        "Die Zahlungstermine können Tag/Monat oder Monat/Tag bedeuten. Bitte prüfen Sie sie.",
    # Notes about one payment. Up to three stand one after the other.
    "{} % of the net amount. {}": "{} % des Nettobetrags. {}",
    "{} % of the net amount": "{} % des Nettobetrags",
    "Amount not found in the PDF. {}": "Betrag nicht im PDF gefunden. {}",
    "Amount not found in the PDF": "Betrag nicht im PDF gefunden",
    "No clear date": "Kein eindeutiges Datum",
    "Day and month may be swapped": "Tag und Monat sind vielleicht vertauscht",
    "Date not found in the PDF": "Datum nicht im PDF gefunden",
    "Last day of “{}”": "Letzter Tag von „{}“",

    # --- files and models that cannot be read or reached ---
    "This file is not a PDF.": "Diese Datei ist kein PDF.",
    "This PDF is damaged or password-protected and cannot be read.":
        "Dieses PDF ist beschädigt oder mit einem Passwort geschützt und kann nicht gelesen werden.",
    "This PDF is damaged and cannot be read.": "Dieses PDF ist beschädigt und kann nicht gelesen werden.",
    "This PDF has more than {} pages.": "Dieses PDF hat mehr als {} Seiten.",
    "This PDF has very large pages. Please ask for a PDF in A4.":
        "Dieses PDF hat sehr große Seiten. Bitte lassen Sie sich ein PDF in A4 schicken.",
    "A page of this PDF contains far more text than a normal order.":
        "Eine Seite dieses PDF enthält viel mehr Text als eine normale Bestellung.",
    "This PDF contains far more text than a normal order.": "Dieses PDF enthält viel mehr Text als eine normale Bestellung.",
    "This PDF contains no readable text. It is probably a scan. Ask the client for the original PDF, or enter the project by"
    " hand.":
        "Dieses PDF enthält keinen lesbaren Text. Es ist wahrscheinlich ein Scan. Bitten Sie den Kunden um das"
        " Original-PDF, oder legen Sie das Projekt von Hand an.",
    "No such page.": "Diese Seite gibt es nicht.",
    "This reader is not available. Choose one from the list.":
        "Diese Lesemethode ist nicht verfügbar. Wählen Sie eine aus der Liste.",
    "Unknown reader.": "Unbekannte Lesemethode.",
    "The model address must look like http://127.0.0.1:11434.":
        "Die Adresse des Modells muss so aussehen: http://127.0.0.1:11434.",
    "The model server {} was not found in the network.": "Der Modellserver {} wurde im Netzwerk nicht gefunden.",
    "{} is outside the company network. Only local model servers are allowed.":
        "{} liegt außerhalb des Firmennetzwerks. Erlaubt sind nur lokale Modellserver.",
    "The model server at {} is not reachable.": "Der Modellserver unter {} ist nicht erreichbar.",
    "No model is set. An admin can choose one under Settings.":
        "Es ist kein Modell eingestellt. Ein Admin kann es unter Einstellungen auswählen.",
    "{} runs in the cloud, not on this network. Choose a local model.":
        "{} läuft in der Cloud, nicht in diesem Netzwerk. Wählen Sie ein lokales Modell.",
    "The model did not return usable data.": "Das Modell hat keine brauchbaren Daten geliefert.",
    "{} gave no answer within {} seconds.": "{} hat innerhalb von {} Sekunden nicht geantwortet.",
    "The model {} is not installed on the model server.": "Das Modell {} ist auf dem Modellserver nicht installiert.",
    "This order may be too long for the model. Start the model with a context of at least {} tokens.":
        "Diese Bestellung ist vielleicht zu lang für das Modell. Starten Sie das Modell mit einem Kontext von mindestens"
        " {} Tokens.",
    "The model server answered with error {}.": "Der Modellserver hat mit dem Fehler {} geantwortet.",
    "No Ollama server answers at {}.": "Unter {} antwortet kein Ollama-Server.",
    "The model server sent an unexpected answer.": "Der Modellserver hat eine unerwartete Antwort geschickt.",
    "This order is too long for the model.": "Diese Bestellung ist zu lang für das Modell.",

    # --- Excel import ---
    "Upload the old project list. You see a check of every row before anything is saved.":
        "Laden Sie die alte Projektliste hoch. Sie sehen erst eine Prüfung jeder Zeile, bevor etwas gespeichert wird.",
    "Checking the file.": "Die Datei wird geprüft.",
    "Excel or CSV file (.xlsx, .csv)": "Excel- oder CSV-Datei (.xlsx, .csv)",
    "Practice area for rows without one": "Bereich für Zeilen ohne Bereich",
    "Refuse these rows": "Diese Zeilen ablehnen",
    "A vtiger export has no practice area.": "Ein Export aus vtiger enthält keinen Bereich.",
    "Check file": "Datei prüfen",
    "Last imports": "Letzte Importe",
    "Imported by": "Importiert von",
    "When": "Wann",
    "Undo": "Rückgängig",
    "Undone on {}": "Rückgängig gemacht am {}",
    "Undo import": "Rückgängig machen",
    "Undo the import of {}? Its {} projects are removed, with their budgets and payments.":
        "Den Import von {} rückgängig machen? Die {} Projekte daraus werden mit ihren Budgets und Zahlungen entfernt.",
    "Cannot be undone": "Nicht mehr möglich",
    "An import can be undone as long as nobody has changed one of its projects. The project numbers it used are not given"
    " out again.":
        "Ein Import lässt sich rückgängig machen, solange niemand eines seiner Projekte geändert hat. Die verwendeten"
        " Projektnummern werden nicht noch einmal vergeben.",
    "What the file needs": "Was die Datei enthalten muss",
    "One or more sheets with the columns Projektname, Kunde, Bereich, Beginn, Ende and Auftragswert. Projekt-Nr.,"
    " Projektleiter, Status, Bestell-Nr., Budget 2026, Ist 2026 and Bemerkung are read too. English column names also work.":
        "Ein oder mehrere Blätter mit den Spalten Projektname, Kunde, Bereich, Beginn, Ende und Auftragswert. Auch"
        " Projekt-Nr., Projektleiter, Status, Bestell-Nr., Budget 2026, Ist 2026 und Bemerkung werden gelesen. Englische"
        " Spaltennamen funktionieren ebenfalls.",
    "Other sheets can hold the payments: Projekt-Nr., Beschreibung, Betrag, Geplant am, Rechnungs-Nr., Rechnungsdatum,"
    " Fällig am, Bezahlt am, Erhalten (if only a part was paid).":
        "Weitere Blätter können die Zahlungen enthalten: Projekt-Nr., Beschreibung, Betrag, Geplant am, Rechnungs-Nr.,"
        " Rechnungsdatum, Fällig am, Bezahlt am, Erhalten (wenn nur ein Teil bezahlt wurde).",
    "Every project gets a new number. Its old number is kept next to it. Numbers already in the form YY.PP.NNN stay the same.":
        "Jedes Projekt bekommt eine neue Nummer. Die alte Nummer bleibt daneben erhalten. Nummern, die schon die Form"
        " YY.PP.NNN haben, bleiben gleich.",
    "Check import": "Import prüfen",
    "Undone import": "Rückgängig gemachter Import",
    "Finished import": "Abgeschlossener Import",
    "{} of {} projects and {} payments can be imported.": "{} von {} Projekten und {} Zahlungen können importiert werden.",
    "Use another file": "Andere Datei verwenden",
    "Import {} projects": "{} Projekte importieren",
    "Import {} project": "{} Projekt importieren",
    "{} ready": "{} bereit",
    "{} with a note": "{} mit Hinweis",
    "{} not possible": "{} nicht möglich",
    "{} already imported": "{} schon importiert",
    "Contract values, to import": "Auftragswerte, zu importieren",
    "Payments, to import": "Zahlungen, zu importieren",
    "{} of {} in the file": "{} von {} in der Datei",
    "Sheets read": "Gelesene Blätter",
    "{}: {} projects": "{}: {} Projekte",
    "{}: {} payments": "{}: {} Zahlungen",
    "{} payment rows will not be imported": "{} Zahlungszeilen werden nicht importiert",
    "{}, row {}, project {}": "{}, Zeile {}, Projekt {}",
    "without number": "ohne Nummer",
    "Rows in the file": "Zeilen der Datei",
    "Row": "Zeile",
    "Manager, area": "Leitung, Bereich",
    "Budgets, payments": "Budgets, Zahlungen",
    "Result": "Ergebnis",
    "Ready": "Bereit",
    "Note": "Hinweis",
    "Not possible": "Nicht möglich",
    "Skipped": "Übersprungen",
    "{} projects imported.": "{} Projekte wurden importiert.",
    "{} project imported.": "{} Projekt wurde importiert.",
    "Import undone. {} projects were removed. Their project numbers are not given out again.":
        "Import rückgängig gemacht. {} Projekte wurden entfernt. Ihre Projektnummern werden nicht noch einmal vergeben.",
    "This file is damaged or protected and cannot be read.":
        "Diese Datei ist beschädigt oder geschützt und kann nicht gelesen werden.",
    "Please upload an .xlsx or .csv file. Old .xls files can be saved as .xlsx in Excel.":
        "Bitte laden Sie eine .xlsx- oder .csv-Datei hoch. Alte .xls-Dateien lassen sich in Excel als .xlsx speichern.",
    "A sheet has more than {} rows. Please split the file.": "Ein Blatt hat mehr als {} Zeilen. Bitte teilen Sie die Datei auf.",
    "No project list found. A sheet needs at least the columns Projektname, Kunde, Beginn and Ende (or Title, Client, Start,"
    " End).":
        "Keine Projektliste gefunden. Ein Blatt braucht mindestens die Spalten Projektname, Kunde, Beginn und Ende (oder"
        " Title, Client, Start, End).",
    "Sheet {}: these columns are not imported: {}.": "Blatt {}: Diese Spalten werden nicht importiert: {}.",
    "Sheet {} is not imported, because it is hidden.": "Blatt {} wird nicht importiert, weil es ausgeblendet ist.",
    "Sheet {} is not imported, because it has no known column headings.":
        "Blatt {} wird nicht importiert, weil es keine bekannten Spaltenüberschriften hat.",
    "Same project number as row {}.": "Dieselbe Projektnummer wie Zeile {}.",
    "Already imported as {}.": "Schon importiert als {}.",
    "This list has another {}. Please change it in the register by hand.":
        "In dieser Liste steht etwas anderes: {}. Bitte ändern Sie es von Hand im Register.",
    "{} ({} instead of {}), {}": "{} ({} statt {}), {}",
    "{} ({} instead of {})": "{} ({} statt {})",
    "title": "Titel",
    "start": "Beginn",
    "end": "Ende",
    "contract value": "Auftragswert",
    "status": "Status",
    "There is no project {} in this file.": "Es gibt in dieser Datei kein Projekt {}.",
    "without a number": "ohne Nummer",
    "New payment for {}. Please add it in the register by hand.":
        "Neue Zahlung für {}. Bitte tragen Sie sie von Hand im Register ein.",
    "Its project cannot be imported.": "Das Projekt dazu kann nicht importiert werden.",
    "Practice area {} does not exist.": "Den Bereich {} gibt es nicht.",
    "Practice area “{}” is unknown.": "Der Bereich „{}“ ist unbekannt.",
    "Project number {} is already used.": "Die Projektnummer {} ist schon vergeben.",
    "The number {} does not match the start year {}.": "Die Nummer {} passt nicht zum Startjahr {}.",
    "The number {} belonged to “{}” until that import was undone. It is not given to another project.":
        "Die Nummer {} gehörte zu „{}“, bis dieser Import rückgängig gemacht wurde. Sie wird keinem anderen Projekt gegeben.",
    "The number {} is far above the numbers in use. It would leave only {} numbers for this year and area.":
        "Die Nummer {} liegt weit über den bisher vergebenen Nummern. Für dieses Jahr und diesen Bereich blieben nur noch"
        " {} Nummern.",
    "A project with this title, client and start date is already in the register.":
        "Ein Projekt mit diesem Titel, Kunden und Startdatum steht schon im Register.",
    "Project manager “{}” is not an active user. {} is entered instead.":
        "Projektleitung „{}“ ist kein aktiver Benutzer. Stattdessen wird {} eingetragen.",
    "Status “{}” is unknown. Set to {} because of the end date.":
        "Der Status „{}“ ist unbekannt. Wegen des Enddatums wird „{}“ gesetzt.",
    "{} is longer than {} characters and will be cut.": "{}: länger als {} Zeichen, der Rest wird abgeschnitten.",
    "Contract value “{}” is read as {}.": "Der Auftragswert „{}“ wird als {} gelesen.",
    "Budget {}: “{}” is not an amount.": "Budget {}: „{}“ ist kein Betrag.",
    "The yearly budgets do not add up to the contract value.":
        "Die Jahresbudgets ergeben zusammen nicht den Auftragswert.",
    "Order number {} already belongs to another project of this client. It is written to the notes.":
        "Die Bestellnummer {} gehört schon zu einem anderen Projekt dieses Kunden. Sie wird in die Bemerkungen geschrieben.",
    "This list was already imported.": "Diese Liste wurde schon importiert.",
    "The register has changed since this check. Please upload the file again.":
        "Das Register hat sich seit dieser Prüfung geändert. Bitte laden Sie die Datei noch einmal hoch.",
    "This import cannot be undone. Either this was already done, or it was made before the register could undo imports.":
        "Dieser Import lässt sich nicht rückgängig machen. Entweder ist das schon geschehen, oder er stammt aus der Zeit,"
        " bevor das Register das konnte.",
    "This import cannot be undone, because these projects were changed since: {}{}. Nothing was removed. Please correct the"
    " projects by hand, or set them to Cancelled.":
        "Dieser Import lässt sich nicht rückgängig machen, weil diese Projekte seitdem geändert wurden: {}{}. Es wurde"
        " nichts entfernt. Bitte korrigieren Sie die Projekte von Hand, oder setzen Sie sie auf „Abgebrochen“.",
    "{} and {} more": "{} und {} weitere",

    # --- Excel export (the import can read these headings again, see COLUMNS in excel_io.py) ---
    "Exported {} {} by {}. Only projects with {}. Amounts in euros, net.":
        "Exportiert am {} {} von {}. Nur Projekte mit: {}. Beträge in Euro, netto.",
    "Exported {} {} by {}. Amounts in euros, net.": "Exportiert am {} {} von {}. Beträge in Euro, netto.",
    "To leave out cancelled projects, filter by status; the totals follow the filter. Planned payments of cancelled projects"
    " are not listed.":
        "Um abgebrochene Projekte auszublenden, filtern Sie nach dem Status; die Summen folgen dem Filter. Geplante"
        " Zahlungen abgebrochener Projekte sind nicht aufgeführt.",
    "search text “{}”, {}": "Suchtext „{}“, {}",
    "search text “{}”": "Suchtext „{}“",
    "status “{}”, {}": "Status „{}“, {}",
    "status “{}”": "Status „{}“",
    "practice area “{}”, {}": "Bereich „{}“, {}",
    "practice area “{}”": "Bereich „{}“",
    "running in “{}”, {}": "Laufzeit in „{}“, {}",
    "running in “{}”": "Laufzeit in „{}“",
    "project manager “{}”": "Projektleitung „{}“",
    "Project register": "Projektregister",
    "Payments": "Zahlungen",
    "Orders": "Bestellungen",
    "Project no.": "Projekt-Nr.",
    "Contract value": "Auftragswert",
    "Invoiced": "Abgerechnet",
    "Not yet invoiced": "Noch nicht abgerechnet",
    "Project status": "Projektstatus",
    "Invoice no.": "Rechnungs-Nr.",
    "Days overdue": "Tage überfällig",
    "Order date": "Bestelldatum",
    "total": "gesamt",
    "Total of visible rows": "Summe der sichtbaren Zeilen",
    "Page &P of &N": "Seite &P von &N",

    # --- change log ---
    "Project, field or value": "Projekt, Feld oder Wert",
    "Who": "Wer",
    "Everyone": "Alle",
    "Entry": "Eintrag",
    "What": "Was",
    "Before": "Vorher",
    "After": "Nachher",
    "No entries.": "Keine Einträge.",
    "{} entries. They cannot be edited or deleted.": "{} Einträge. Sie können nicht geändert oder gelöscht werden.",
    "from PO": "aus Bestellung",
    "from Excel": "aus Excel",
    "corrected while checking the PO": "beim Prüfen der Bestellung korrigiert",
    "created": "angelegt",
    "changed": "geändert",
    "added": "hinzugefügt",
    "removed": "entfernt",
    "deleted": "durchgeführt",
    "uploaded": "hochgeladen",
    "read": "gelesen",
    "read again": "noch einmal gelesen",
    "could not be read": "nicht lesbar",
    "reading cancelled": "(Lesen abgebrochen)",
    "corrected by hand": "von Hand korrigiert",
    "warning accepted": "trotz Warnung bestätigt",
    "confirmed": "bestätigt",
    "rejected": "abgelehnt",
    "finished": "abgeschlossen",
    "undone": "rückgängig gemacht",
    "exported": "erstellt",
    "invoice cancelled": "(Rechnung storniert)",
    "new version": "neue Version",
    "Planned {}": "Geplant {}",
    "Actual {}": "Ist {}",
    "Name": "Name",
    "Role": "Rolle",
    "Warning accepted": "Warnung bestätigt",
    "Active version": "Aktive Version",
    "(not shown)": "(nicht angezeigt)",
    "value not known": "Wert nicht bekannt",
    "yes": "ja",
    "no": "nein",
    "admin": "Admin",
    "pm": "Projektleitung",
    "{} projects": "{} Projekte",
    "{} rejected orders, {} import records": "{} abgelehnte Bestellungen, {} Importprotokolle",
    "older than {} days": "älter als {} Tage",
    "PO reader": "Bestellungen lesen",
    "language": "Sprache",
    "company_name": "Eigene Firma",
    "engine": "Lesemethode",
    "ollama_url": "Ollama-Adresse",
    "ollama_model": "Ollama-Modell",
    "openai_url": "OpenAI-kompatible Adresse",
    "openai_model": "OpenAI-kompatibles Modell",
    "timeout_s": "Längste Wartezeit (Sekunden)",
    "fallback_rules": "Offline-Regeln als Ersatz",

    # --- settings ---
    "Default language": "Standardsprache",
    "For new sessions. Everyone can switch with the button at the top.":
        "Gilt für neue Sitzungen. Mit der Schaltfläche oben kann jeder umschalten.",
    "Purchase order reader": "Bestellungen lesen",
    "Default reader": "Standard-Lesemethode",
    "Ollama": "Ollama",
    "OpenAI-compatible local server": "OpenAI-kompatibler lokaler Server",
    "Offline rules (no AI)": "Offline-Regeln (ohne KI)",
    "{} (OpenAI-compatible)": "{} (OpenAI-kompatibel)",
    "{} (not available now)": "{} (zurzeit nicht verfügbar)",
    "No model set": "Kein Modell eingestellt",
    "Our company": "Eigene Firma",
    "Helps the reader to tell us from the client.": "Hilft beim Lesen, uns vom Kunden zu unterscheiden.",
    "Ollama address": "Ollama-Adresse",
    "Ollama model": "KI-Modell in Ollama",
    "Installed: {}": "Installiert: {}",
    "Ollama is not running or has no model.": "Ollama läuft nicht oder hat kein Modell.",
    "OpenAI-compatible address": "OpenAI-kompatible Adresse",
    "For LM Studio, llama.cpp or vLLM on this network.": "Für LM Studio, llama.cpp oder vLLM in diesem Netzwerk.",
    "OpenAI-compatible model": "OpenAI-kompatibles KI-Modell",
    "Offered: {}": "Angeboten: {}",
    "This server is not running or offers no model.": "Dieser Server läuft nicht oder bietet kein Modell an.",
    "Longest wait in seconds": "Längste Wartezeit in Sekunden",
    "If the model is not available, use the offline rules":
        "Wenn das Modell nicht verfügbar ist, die Offline-Regeln verwenden",
    "Only addresses on this computer or in the private network are accepted.":
        "Erlaubt sind nur Adressen auf diesem Computer oder im privaten Netzwerk.",
    "Save settings": "Einstellungen speichern",
    "Test saved reader": "Gespeicherte Lesemethode testen",
    "Testing the reader.": "Die Lesemethode wird getestet.",
    "Practice areas": "Bereiche",
    "The two digits in the middle of each project number.": "Die zwei Ziffern in der Mitte jeder Projektnummer.",
    "Code": "Code",
    "In use": "In Verwendung",
    "Name of {}": "Name von {}",
    "New code": "Neuer Code",
    "Name of the new area": "Name des neuen Bereichs",
    "Choose a reader.": "Wählen Sie eine Lesemethode.",
    "Enter the name of your company.": "Geben Sie den Namen Ihrer Firma ein.",
    "Enter 5 to 900 seconds.": "Geben Sie 5 bis 900 Sekunden ein.",
    "Settings saved. But the model {} is not installed in Ollama.":
        "Einstellungen gespeichert. Aber das Modell {} ist in Ollama nicht installiert.",
    "Settings saved.": "Einstellungen gespeichert.",
    "{}: answer after {} seconds. Read: order number {}, client {}, net amount {}. {}":
        "{}: Antwort nach {} Sekunden. Gelesen: Bestellnummer {}, Kunde {}, Nettobetrag {}. {}",
    "nothing": "nichts",
    "All three are correct.": "Alle drei Werte sind richtig.",
    "Correct would be TEST-1, Beispiel GmbH and 1.000,00 EUR. Try another model or prompt.":
        "Richtig wären TEST-1, Beispiel GmbH und 1.000,00 EUR. Versuchen Sie es mit einem anderen Modell oder Prompt.",
    "Enter a two-digit code and a name.": "Geben Sie einen zweistelligen Code und einen Namen ein.",
    "Code {} already exists.": "Den Code {} gibt es schon.",
    "Practice area {} saved.": "Bereich {} gespeichert.",

    # --- prompt and users ---
    "Prompt for the purchase order reader": "Prompt zum Lesen von Bestellungen",
    "Instructions": "Anweisungen",
    "Fields and document": "Felder und Dokument",
    "{} is replaced by the text of the PDF and {} by the name in the settings. Field names such as net_amount are fixed.":
        "{} wird durch den Text des PDF ersetzt und {} durch den Namen in den Einstellungen. Feldnamen wie net_amount sind"
        " fest.",
    "What did you change?": "Was haben Sie geändert?",
    "Save as new version": "Als neue Version speichern",
    "Versions": "Versionen",
    "Version {}": "Version {}",
    "No note": "Keine Notiz",
    "Use this version": "Diese Version verwenden",
    "Enter instructions with at most 8000 characters.": "Geben Sie Anweisungen mit höchstens 8000 Zeichen ein.",
    "The text must contain {} exactly once and have at most 8000 characters.":
        "Der Text muss {} genau einmal enthalten und darf höchstens 8000 Zeichen haben.",
    "Prompt version {} saved and in use.": "Prompt-Version {} ist gespeichert und in Verwendung.",
    "Prompt version {} is in use.": "Prompt-Version {} ist in Verwendung.",
    "Role of {}": "Rolle von {}",
    "{} is active": "{} ist aktiv",
    "New password for {}": "Neues Passwort für {}",
    "Add a user": "Benutzer hinzufügen",
    "Add user": "Benutzer hinzufügen",
    "Full name": "Vollständiger Name",
    "First password": "Erstes Passwort",
    "Use 2 to 40 letters, digits, dots or dashes.": "Verwenden Sie 2 bis 40 Buchstaben, Ziffern, Punkte oder Striche.",
    "Full name is required.": "Der vollständige Name fehlt.",
    "Choose a role.": "Wählen Sie eine Rolle.",
    "This username is already used.": "Dieser Benutzername ist schon vergeben.",
    "User {} created.": "Benutzer {} angelegt.",
    "User {} saved.": "Benutzer {} gespeichert.",
    "A new password needs at least {} characters.": "Ein neues Passwort braucht mindestens {} Zeichen.",
    "At least one active admin must remain.": "Mindestens ein aktiver Admin muss bleiben.",
}

# A text with {} becomes a search pattern in which each {} fits any text.
PATTERNS = [(re.compile(re.escape(english).replace(r"\{\}", "(.*?)")), german)
            for english, german in DE.items() if "{}" in english]


@lru_cache(maxsize=5000)
def translate(text, lang):
    """The text in this language, as plain text. The page escapes it like any other text."""
    if lang != "de" or not text:
        return text
    if text in DE:
        return DE[text]
    for pattern, german in PATTERNS:
        if found := pattern.fullmatch(text):
            # A part can be a known text itself, such as the name of a status.
            return german.format(*[translate(part, lang) for part in found.groups()])
    if "\n" in text:  # several messages, one per line
        return "\n".join(translate(line, lang) for line in text.split("\n"))
    return text
