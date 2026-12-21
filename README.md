# Self-Hosted Project Register with a local purchase-order reader

A small intranet web app for a German consulting company. It replaces the project part of vtiger and the Excel lists: automatic project numbers (YY.PP.NNN), yearly budgets, payment schedules, overdue alerts, a change log, and Excel import and export. A language model on the company's own computer reads purchase orders from PDFs, and a person confirms every order before it is saved.

Challenge III, GIZ 2027. Rishit Kamboj.

![Overview page](Code/docs/images/dashboard.png)

| | |
|---|---|
| [Technical_Report.pdf](Technical_Report.pdf) | Technical report, 4 pages |
| [Presentation.pdf](Presentation.pdf) | Slides, also as [PowerPoint](Presentation.pptx) |
| [Code](Code) | The app, its SQLite database, tests and sample files |

## Start

Python 3.12 or newer. In the folder `Code`:

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/python manage.py serve
```

Open http://127.0.0.1:8000 and sign in with `admin` and `Demo-Admin-2026`. This password works only for the demo data.

Windows, the other demo users, the local model and use in a real office: see [Code/README.md](Code/README.md).

All companies, people and amounts are invented.
