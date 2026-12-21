# Project Register with local purchase-order reader

Intranet web app that replaces the old CRM project list: automatic project numbers (YY.PP.NNN), yearly budgets, payment schedules, overdue alerts, a change log, and a purchase-order reader that runs on your own network. The interface is in English and German.

Challenge III, GIZ 2027. Author: Rishit Kamboj. All companies, people and amounts in this package are invented.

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
