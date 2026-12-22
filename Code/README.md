# Project Register with local purchase-order reader

Intranet web app that replaces the old CRM project list: automatic project numbers (YY.PP.NNN), yearly budgets, payment schedules, overdue alerts, a change log, and a purchase-order reader that runs on your own network. The interface is in English and German.

Challenge III, GIZ 2027. Author: Rishit Kamboj. All companies, people and amounts in this package are invented.

**Jump to:** [Start the demo](#start-the-demo) · [Hard cases](#hard-cases-and-how-the-app-handles-them) · [Results](#how-well-does-the-reader-work) · [Docker](#with-docker) · [Use in a real office](#use-in-a-real-office)

## At a glance

![A letter is read, and the marker shows where the contract value stands in the PDF](docs/images/check_letter.png)

An order arrives as a normal letter, without any form fields. The local model reads it, and a click on a value shows where it stands in the PDF. Nothing is saved until a person confirms it.

**The idea: the AI copies, the code checks, and a person decides.**

| | |
|---|---|
| **Runs on your own network** | No cloud service. The app refuses model addresses outside the private network |
| **128 of 135 fields correct** | On 15 exam orders that were never used to improve the reader |
| **481 automated tests** | Two of them use the real model |
| **Three readers to choose from** | Qwen3 4B, Granite 3.3 2B, or offline rules without AI |
| **Small and easy to look after** | One Python process and one SQLite file, no build step |

![The overview with late invoices, projects and budgets](docs/images/dashboard.png)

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

![The app shows the hidden text it removed](docs/images/hidden_attack.png)

This PDF contains white text that tells the AI to return a false client and 999,999.00. The first version of the reader fell for this kind of attack. Now the app draws each page and looks at the place of every word. A word that cannot be seen there is removed before the model reads the order. White text, transparent text and text under a box are all found in the same way.

### The client made a calculation mistake

![The app does not save an order with a wrong VAT amount](docs/images/wrong_vat.png)

The model copied the PDF correctly, but the PDF is wrong: the VAT does not fit the net amount. The app does not save the order until a person corrects the value or ticks the warning. An accepted warning goes into the change log.

### A scan without text

![A scan is refused with a clear message](docs/images/scan_refused.png)

A scan is only a picture. The app says so instead of guessing.

### The same order twice

![The app recognises a PDF that was already saved](docs/images/duplicate.png)

The app recognises the same PDF, and also the same order number of the same client in another file.

### Old Excel lists with mistakes

![Every row is checked before the import](docs/images/excel_check.png)

Every row is checked before anything is saved. The last project here ends before it starts, so it is refused, and the other four can be imported. An import can be undone as long as nothing in it was changed afterwards.

### Someone opens a project of a colleague

![A project manager has no access to other projects](docs/images/no_access.png)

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

Correct fields, measured with `scripts/evaluate_po.py`. All orders are invented.

| Set | Qwen3 4B | Granite 3.3 2B | Offline rules |
|---|---|---|---|
| 10 simple orders | **90 of 90** | 88 of 90 | 55 of 90 |
| 18 difficult orders | **158 of 162** | 152 of 162 | 91 of 162 |
| **15 exam orders** | **128 of 135** | 122 of 135 | 68 of 135 |

The prompt and the checks were improved with the first two sets, so only the exam shows how the reader does on new orders. Qwen3 read 8 of the 15 exam orders without any mistake. Four of its seven wrong values got a warning and three did not. That is why a person always compares the values with the PDF.

**Known limits:** scans need text recognition first, the register works only in euros, and the reader has not been tested with real orders yet.

## Start the demo

You need Python 3.12 or newer.

```bash
python3 -m venv .venv
```
```bash
.venv/bin/pip install -r requirements-dev.txt
```
```bash
.venv/bin/python manage.py serve
```

Open http://127.0.0.1:8000. On Windows:

```
py -3.12 -m venv .venv
.venv\Scripts\pip install -r requirements-dev.txt
.venv\Scripts\python manage.py serve
```

The folder `data` holds a ready demo database. To build it again, delete `data` and run `.venv/bin/python manage.py demo`. The overdue examples are then set relative to the current day.

| Username | Password | Role |
|---|---|---|
| admin | Demo-Admin-2026 | Admin |
| ben | Demo-Ben-2026 | Project manager |
| clara | Demo-Clara-2026 | Project manager |
| david | Demo-David-2026 | Project manager |

These passwords are for the demo only.

### With Docker

```bash
docker compose up --build
```

The start script is tested, the finished container is not yet. Open http://127.0.0.1:8080. The first start creates the demo data, and the users are the same. The app uses Ollama on the computer itself. On Linux, Ollama must also listen for containers (`OLLAMA_HOST=0.0.0.0`), and the firewall should block port 11434 from outside. To start again with new demo data, run `docker compose down -v` first. This deletes everything that was entered.

## Local AI model

The reader works without any model (offline rules). For better results, install [Ollama](https://ollama.com) and load a model once:

```bash
ollama pull qwen3:4b
```

`granite3.3:2b` is a smaller alternative. Every installed model appears in the "Read with" menu. Servers with the OpenAI interface, such as LM Studio or llama.cpp, can be entered under Settings. Addresses outside the private network and Ollama's cloud models are refused.

The OpenAI interface was tested with Ollama's own version of it, not with LM Studio or llama.cpp. For LM Studio, load a model with a context of at least 8192 tokens, start its local server and enter http://127.0.0.1:1234. For llama.cpp, run `llama-server -m model.gguf -c 8192 --port 8080` and enter http://127.0.0.1:8080. Choose the model, save, then press "Test saved reader". To switch off Ollama's cloud functions completely, start it with `OLLAMA_NO_CLOUD=1`.

## Tests and measurements

```bash
.venv/bin/python -m pytest
```

Two tests use the real model. They are skipped when Ollama is not running.

```bash
.venv/bin/python scripts/evaluate_po.py rules ollama:qwen3:4b ollama:granite3.3:2b
```

This compares the readers with the known answers and updates `docs/po_evaluation.json`. It always uses the built-in prompt, not one that was changed in the app. With `--hard` it uses the 18 difficult orders, with `--unseen` the 15 exam orders.

## Use in a real office

1. Set `REGISTER_DATA` to an empty folder outside the program folder, then run `python manage.py create-admin`. Add the other users in the app. They choose their own password when they first sign in.
2. Put a reverse proxy with HTTPS (for example Caddy or nginx) on the same machine, set `REGISTER_HTTPS=1` and start with `python manage.py serve`. The app then listens only on its own machine, and other computers reach it through the proxy. For a short trial without a proxy, use `--host 0.0.0.0`. Passwords then cross the network unencrypted, and the app prints a warning. With demo data the app refuses this, because the demo passwords are public.
3. Run `python manage.py backup <folder>` every night. It copies the database and the PDFs and is safe while the app is running.
4. To restore, stop the app. In the data folder, delete `register.db-wal` and `register.db-shm` if they exist, otherwise SQLite adds the old changes again after a crash. Put the copy back as `register.db`, together with `uploads`, and start the app.
5. To update, stop the app, make a backup, replace the program folder, install `requirements.txt` and start again. The database stores its version, and missing steps run at the start.
6. Run `python manage.py cleanup` every month. It deletes rejected orders and import records that are older than 90 days. Those imports can then no longer be undone.
7. Errors and failed logins are in `app.log` in the data folder.
8. Use one server process, started by a system service so that it runs again after a reboot. SQLite fits a company of this size; the report says when to change.

## Where things are

| Path | Content |
|---|---|
| `app/schema.sql` | All tables, rules and the triggers that protect the change log |
| `app/register.py` | Project numbers, rights, budgets, payments, change log |
| `app/orders.py` | Purchase orders of a project, each number once per client |
| `app/reading.py` | Reads uploaded orders in the background |
| `app/extraction/` | PDF text, prompt, three readers, checks against the PDF |
| `app/excel_io.py` | Import with preview and undo, formatted export |
| `app/i18n.py` | German texts |
| `app/routes_*.py`, `app/templates/` | Web pages |
| `tests/` | Automated tests |
| `samples/` | Synthetic purchase orders and Excel lists, made by `scripts/` |
| `docs/` | Sources of the report, pictures, measurements, table of requirements |
