# Self-Hosted Project Register with a local purchase-order reader

A small intranet web app for a German consulting company. It replaces the project part of vtiger and the Excel lists: automatic project numbers (YY.PP.NNN), yearly budgets, payment schedules, overdue alerts, a change log, and Excel import and export. A language model on the company's own computer reads purchase orders from PDFs, and a person confirms every order before it is saved.

Challenge III, GIZ 2027. Rishit Kamboj.

![Overview page](Code/docs/images/dashboard.png)

| | |
|---|---|
| [Technical_Report.pdf](Technical_Report.pdf) | Technical report, 4 pages |
| [Presentation.pdf](Presentation.pdf) | Slides, also as [PowerPoint](Presentation.pptx) |
| [Code](Code) | The app, its SQLite database, tests and sample files |

## At a glance

![A letter is read, and the marker shows where the contract value stands in the PDF](Code/docs/images/check_letter.png)

An order arrives as a normal letter, without any form fields. The local model reads it, and a click on a value shows where it stands in the PDF. Nothing is saved until a person confirms it.

**The idea: the AI copies, the code checks, and a person decides.**

| | |
|---|---|
| **Runs on your own network** | No cloud service. The app refuses model addresses outside the private network |
| **128 of 135 fields correct** | On 15 exam orders that were never used to improve the reader |
| **481 automated tests** | Two of them use the real model |
| **Three readers to choose from** | Qwen3 4B, Granite 3.3 2B, or offline rules without AI |
| **Small and easy to look after** | One Python process and one SQLite file, no build step |

## How an order is read

```mermaid
flowchart LR
    A[PDF] --> B[Remove text a<br/>person cannot see]
    B --> C[Local model fills<br/>a fixed form]
    C --> D[Compare with the PDF:<br/>values, sums, dates]
    D --> E[A person corrects<br/>and confirms]
    E --> F[(Register and<br/>change log)]
```

## Hard cases and how the app handles them

### A hidden instruction to the AI

![The app shows the hidden text it removed](Code/docs/images/hidden_attack.png)

This PDF contains white text that tells the AI to return a false client and 999,999.00. The first version of the reader fell for this kind of attack. Now the app draws each page and looks at the place of every word. A word that cannot be seen there is removed before the model reads the order. White text, transparent text and text under a box are all found in the same way.

### The client made a calculation mistake

![The app does not save an order with a wrong VAT amount](Code/docs/images/wrong_vat.png)

The model copied the PDF correctly, but the PDF is wrong: the VAT does not fit the net amount. The app does not save the order until a person corrects the value or ticks the warning. An accepted warning goes into the change log.

### A scan without text

![A scan is refused with a clear message](Code/docs/images/scan_refused.png)

A scan is only a picture. The app says so instead of guessing.

### The same order twice

![The app recognises a PDF that was already saved](Code/docs/images/duplicate.png)

The app recognises the same PDF, and also the same order number of the same client in another file.

### Old Excel lists with mistakes

![Every row is checked before the import](Code/docs/images/excel_check.png)

Every row is checked before anything is saved. The last project here ends before it starts, so it is refused, and the other four can be imported. An import can be undone as long as nothing in it was changed afterwards.

### Someone opens a project of a colleague

![A project manager has no access to other projects](Code/docs/images/no_access.png)

The server checks the rights at every request. Hiding a link would not be enough.

### Cases you cannot see in a picture

| Problem | What the app does |
|---|---|
| Two people create a project at the same moment | Each save takes the write lock first, so every number is given once. Tested with eight writers at the same time |
| A project is removed when an import is undone | Its number is never given to another project |
| Two people edit the same project | The second one gets a message instead of overwriting the first change |
| 100 € split over three years | Amounts are whole cents, and the last year takes the rest. No cent is lost |
| The model invents a value | A value that is not in the PDF gets a warning |
| `03/05/2027` can mean May or March | The person gets a warning when the PDF does not make it clear |
| The computer restarts while an order is read | The waiting list is in the database, so the order is read afterwards |
| Someone tries to change the change log | Database triggers refuse it |
| Another website sends a form in your name | Each form has a secret token, and the server refuses forms without it |
| Someone guesses passwords | Sign-in is blocked for five minutes after five wrong attempts |

## How well does the reader work?

Correct fields, measured with `Code/scripts/evaluate_po.py`. All orders are invented.

| Set | Qwen3 4B | Granite 3.3 2B | Offline rules |
|---|---|---|---|
| 10 simple orders | **90 of 90** | 88 of 90 | 55 of 90 |
| 18 difficult orders | **158 of 162** | 152 of 162 | 91 of 162 |
| **15 exam orders** | **128 of 135** | 122 of 135 | 68 of 135 |

The prompt and the checks were improved with the first two sets, so only the exam shows how the reader does on new orders. Qwen3 read 8 of the 15 exam orders without any mistake. Four of its seven wrong values got a warning and three did not. That is why a person always compares the values with the PDF.

**Known limits:** scans need text recognition first, the register works only in euros, and the reader has not been tested with real orders yet.

## Start

Python 3.12 or newer. In the folder `Code`:

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/python manage.py serve
```

Open http://127.0.0.1:8000 and sign in with `admin` and `Demo-Admin-2026`. This password works only for the demo data.

Windows, the other demo users, the local model and use in a real office: see [Code/README.md](Code/README.md). There is also a Docker setup.

All companies, people and amounts are invented.
