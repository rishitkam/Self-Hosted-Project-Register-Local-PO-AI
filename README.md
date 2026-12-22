<h1 align="center">Self-Hosted Project Register</h1>
<p align="center"><b>Projects, budgets, invoices and purchase orders in one place, with an AI reader that never leaves your network.</b></p>
<p align="center">
<img alt="Python: 3.12+" src="https://img.shields.io/badge/Python-3.12+-3776AB?style=for-the-badge&logo=python&logoColor=white">
<img alt="FastAPI: web app" src="https://img.shields.io/badge/FastAPI-web%20app-009688?style=for-the-badge&logo=fastapi&logoColor=white">
<img alt="SQLite: one file" src="https://img.shields.io/badge/SQLite-one%20file-003B57?style=for-the-badge&logo=sqlite&logoColor=white">
<img alt="Jinja: templates" src="https://img.shields.io/badge/Jinja-templates-B41717?style=for-the-badge&logo=jinja&logoColor=white">
<img alt="Ollama: local AI" src="https://img.shields.io/badge/Ollama-local%20AI-000000?style=for-the-badge&logo=ollama&logoColor=white">
<img alt="Docker: files included" src="https://img.shields.io/badge/Docker-files%20included-2496ED?style=for-the-badge&logo=docker&logoColor=white">
<br>
<img alt="tests: 481 passed" src="https://img.shields.io/badge/tests-481%20passed-2EA44F?style=flat-square&logo=pytest&logoColor=white">
<img alt="exam: 128 of 135 fields" src="https://img.shields.io/badge/exam-128%20of%20135%20fields-E2572B?style=flat-square">
<img alt="cloud: none" src="https://img.shields.io/badge/cloud-none-6F42C1?style=flat-square">
<img alt="interface: English | German" src="https://img.shields.io/badge/interface-English%20%7C%20German-F2A900?style=flat-square">
</p>
<p align="center"><a href="#quick-start">Quick start</a> · <a href="#features">Features</a> · <a href="#architecture">Architecture</a> · <a href="#how-the-ai-reader-works">AI reader</a> · <a href="#protection-against-prompt-injection">Prompt injection</a> · <a href="#hard-cases">Hard cases</a> · <a href="#security">Security</a> · <a href="#results">Results</a> · <a href="Technical_Report.pdf">Report</a> · <a href="Presentation.pdf">Slides</a></p>

![Overview with late invoices, open amounts and budgets](Code/docs/images/dashboard.png)

A consulting company keeps its projects in an old CRM and in Excel lists. Project numbers are given by hand, late invoices are noticed late, and every purchase order is typed in from a PDF.

This app replaces that. It gives out project numbers, splits budgets over the years, shows late invoices on every page and reads purchase orders with a language model on the company's own computer.

> **The AI copies, the code checks, and a person decides.**

Built by Rishit Kamboj for Challenge III of the GIZ AI Innovation Challenge 2027. All companies, people and amounts are invented.

## Highlights

| | |
|---|---|
| **128 of 135 fields correct** | On 15 exam orders that were never used to improve the reader, with a 4B model on a laptop |
| **No cloud** | Model addresses outside the private network are refused, and so are Ollama's cloud models |
| **No blind trust in the AI** | Each value is compared with the PDF, and a person confirms every order |
| **Six layers against prompt injection** | From removing invisible text to the final check by a person |
| **481 automated tests** | Rights, money, numbers, imports, attacks and the reader |
| **43 orders measured** | Three readers compared on simple, difficult and unseen orders |
| **One process, one file** | FastAPI and SQLite. No build step, no JavaScript framework, no database server |

## Features

- **Project numbers** in the form `YY.PP.NNN` (year, practice area, running number), given automatically and never twice
- **Budgets over several years**, split by months to the exact cent, with planned and actual costs
- **Payment schedules** with partial payments and alerts for late invoices
- **Purchase orders** read from PDF, with the place of every value marked in the document
- **Two roles:** an admin sees everything, a project manager only their own projects
- **Change log** with old and new value, protected by the database
- **Excel import** with a check of every row and undo, and a formatted **Excel export**
- **Editable prompt** with versions, and three readers to switch between
- **Reading continues without AI:** if the model is down, the offline rules read the order and the page says so
- **English and German** interface

<table>
<tr><td width="50%"><img src="Code/docs/images/project.png" alt="A project with its orders, yearly budget and payments"><br><b>One project:</b> orders, yearly budget and payments</td>
<td width="50%"><img src="Code/docs/images/invoices.png" alt="Invoices sorted by status"><br><b>Invoices:</b> the late ones come first</td></tr>
<tr><td><img src="Code/docs/images/prompt.png" alt="The prompt with its versions"><br><b>Prompt:</b> each change is a new version, and going back takes one click</td>
<td><img src="Code/docs/images/german.png" alt="The overview in German"><br><b>German:</b> the whole interface, switched with one click</td></tr>
</table>

## Architecture

```mermaid
flowchart TB
    subgraph net["Company network"]
        B["Browser<br/>admin or project manager"]
        subgraph app["One Python process"]
            W["FastAPI<br/>login, rights, form tokens"]
            R["Rules<br/>numbers, budgets, payments"]
            Q["Reading queue<br/>one order at a time"]
            X["PDF reader and checks"]
        end
        D[("SQLite<br/>13 tables, change log")]
        O["Ollama or another<br/>local model server"]
    end
    C["Internet"]
    B -->|"HTML forms"| W
    W --> R --> D
    W -->|"PDF upload"| Q
    Q --> X
    X -->|"visible text only"| O
    X -->|"values and warnings"| D
    X -. "refused" .-x C
```

| Layer | Used | Why |
|---|---|---|
| Web | FastAPI, Jinja2, very little JavaScript | Forms and tables need no framework in the browser, and the app works without internet |
| Data | SQLite, direct SQL | One file to back up. Rules and constraints are visible in [schema.sql](Code/app/schema.sql) |
| PDF | pdfplumber, pypdfium2 | One gives the words and their places, the other shows what a person really sees |
| AI | Qwen3 4B or Granite 3.3 2B with Ollama | Runs on a normal laptop. Any server with the OpenAI interface can be entered too |
| Excel | openpyxl | Reads old lists and writes formatted files |

### Data model

```mermaid
erDiagram
    users ||--o{ projects : manages
    clients ||--o{ projects : "is client of"
    practice_areas ||--o{ projects : groups
    practice_areas ||--o{ id_counters : "counts per year"
    projects ||--o{ budgets : "has one per year"
    projects ||--o{ payments : schedules
    projects ||--o{ purchase_orders : "is based on"
    clients ||--o{ purchase_orders : sends
    po_drafts |o--o| purchase_orders : becomes
    imports |o--o{ projects : creates
    projects |o--o{ audit_log : "is logged in"
```

Settings and prompts have a table each. Money is stored in whole cents, so nothing is lost by rounding.

### Two people, one number

Each save takes the write lock before it reads the counter. This was tested with eight writers at the same time.

```mermaid
sequenceDiagram
    participant A as Ben
    participant DB as SQLite
    participant C as Clara
    A->>DB: BEGIN IMMEDIATE (takes the lock)
    C->>DB: BEGIN IMMEDIATE
    Note over C,DB: Clara waits a moment
    A->>DB: counter + 1, save project 27.02.001
    A->>DB: COMMIT
    DB-->>C: lock is free
    C->>DB: counter + 1, save project 27.02.002
    C->>DB: COMMIT
```

### An invoice cannot have a wrong status

The status is not stored. It is worked out from the dates each time, so nobody can forget to update it.

```mermaid
stateDiagram-v2
    direction LR
    state "Invoice to send" as Send
    [*] --> Planned
    Planned --> Send : planned day arrives
    Planned --> Open : invoice entered
    Send --> Open : invoice entered
    Open --> Overdue : due date passes
    Open --> Paid : full amount received
    Overdue --> Paid : full amount received
    Paid --> [*]
```

## How the AI reader works

![A letter is read, and the marker shows where the contract value stands in the PDF](Code/docs/images/check_letter.png)

This order is a normal letter without any form fields. A click on a value shows where it stands in the PDF.

```mermaid
flowchart TD
    A["PDF uploaded"] --> B{"Does it have text?"}
    B -- "no, it is a scan" --> Z["Refused with a clear message"]
    B -- yes --> C["Draw the page and remove<br/>words a person cannot see"]
    C --> D["Wait in the queue"]
    D --> E{"Which reader?"}
    E -- "Qwen3 or Granite" --> F["Local model fills a fixed form<br/>JSON schema, temperature 0"]
    E -- "offline rules" --> G["Search for typical labels"]
    F --> H["Check every value"]
    G --> H
    H --> I["Is it in the PDF?<br/>Do VAT and payments add up?<br/>Do the dates make sense?"]
    I --> J["A person sees values,<br/>warnings and the PDF"]
    J --> K{"All warnings corrected<br/>or ticked?"}
    K -- no --> J
    K -- yes --> L[("Project, payments and<br/>change log saved together")]
```

- **The schema is a rule, not a request.** Ollama lets the model write only text that fits the form. The code still checks the answer afterwards.
- **The model is never the last word.** A correct form can hold a wrong value, so the checks work without AI.
- **Nobody waits.** An order takes about half a minute, and it is read in the background. The queue is stored in the database, so a restart loses no order.

### What the checks look for

| Check | Example |
|---|---|
| The value must be in the PDF | An invented order number gets a warning |
| The amounts must add up | Net plus VAT has to give a printed total, also with 19 % and 7 % in one order |
| The payments must match | The payment plan has to add up to the contract value |
| The words in front of a value must fit | A date after "Ihr Angebot vom" (your offer of) is not the order date |
| Cash discount is not the payment term | "14 Tage 2 % Skonto" does not become 14 days to pay |
| Dates must make sense | One printed date cannot answer two fields, and `KW 14/2027` (a calendar week) is understood |
| A second opinion | The offline rules search too. If they find another value, a person should look |

## Protection against prompt injection

A purchase order comes from outside, so its text can try to give the AI orders. No single protection is enough, so there are six:

```mermaid
flowchart LR
    A["1. See<br/>remove text a<br/>person cannot see"] --> B["2. Instruct<br/>the order is data,<br/>not a command"]
    B --> C["3. Limit<br/>the answer must<br/>fit a fixed form"]
    C --> D["4. Compare<br/>each value must be<br/>in the visible text"]
    D --> E["5. Confirm<br/>a person sees PDF,<br/>values and warnings"]
    E --> F["6. Contain<br/>the model has no<br/>tools and no database"]
```

1. **See what a person sees.** Each page is drawn, and a word that does not stand out from its background is removed. This finds white, transparent, covered, tiny and off-page text with one rule, not a list of tricks. The user sees what was removed.
2. **Treat the order as data.** The prompt says so. This alone did not stop the attack in the first version, so the app does not depend on it.
3. **Limit the answer.** The JSON schema leaves no room for other actions, and the code checks the answer again.
4. **Compare with the PDF.** A value that is not in the visible text gets a warning.
5. **Let a person decide.** Nothing reaches the register before every warning is corrected or ticked.
6. **Give the model no power.** It gets text and returns text. It cannot open a file, change the database or send anything.

**What remains:** an instruction in normal, visible text could still mislead a model. The last three layers are there for this case.

## Hard cases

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

## Security

| Risk | Protection |
|---|---|
| Hidden instructions in a PDF | Invisible text is removed, values are compared with the PDF, and a person confirms |
| Order data leaves the company | The model address is looked up and must be private. The request then goes to exactly this address |
| Forms sent by another website (CSRF) | Secret token in every form, and strict cookies |
| Foreign scripts in a page (XSS) | Typed text stays text, and the browser runs only the app's own files (CSP) |
| Database commands in a text field | SQL and values are always sent separately |
| A manipulated name server (DNS rebinding) | The request goes to the IP address that was checked. The name is not looked up a second time |
| A PDF made to block the server | Limits for pages, page size and drawing commands, one PDF at a time |
| Stolen or guessed passwords | scrypt with a salt, a pause after five wrong attempts, and sign-out ends all sessions |
| Formulas in the Excel export | A title that starts with `=` stays text |
| Changes that nobody can explain | Every change is logged. Database triggers refuse to edit or delete an entry |

![The change log](Code/docs/images/change_log.png)

## Results

Correct fields, measured with `Code/scripts/evaluate_po.py`. All orders are invented.

| Set | Qwen3 4B | Granite 3.3 2B | Offline rules |
|---|---|---|---|
| 10 simple orders | **90 of 90** | 88 of 90 | 55 of 90 |
| 18 difficult orders | **158 of 162** | 152 of 162 | 91 of 162 |
| **15 exam orders** | **128 of 135** | 122 of 135 | 68 of 135 |

The prompt and the checks were improved with the first two sets, so only the exam shows how the reader does on new orders. Qwen3 read 8 of the 15 exam orders without any mistake. Four of its seven wrong values got a warning and three did not. That is why a person always compares the values with the PDF.

What the work on the checks changed for Qwen3:

| | Before | After |
|---|---|---|
| Correct fields, difficult orders | 118 of 162 | **158 of 162** |
| Correct fields, exam | 124 of 135 | **128 of 135** |
| Needless warnings, exam | 23 | **5** |

**Known limits:** scans need text recognition first, the register works only in euros, and the reader has not been tested with real orders yet.

## Quick start

You need Python 3.12 or newer.

```bash
git clone https://github.com/rishitkam/Self-Hosted-Project-Register-Local-PO-AI.git
cd Self-Hosted-Project-Register-Local-PO-AI/Code
python3 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/python manage.py serve
```

Open http://127.0.0.1:8000 and sign in with `admin` and `Demo-Admin-2026`. This password works only for the demo data.

For the AI reader, install [Ollama](https://ollama.com) and load the model. Without it, choose "Offline rules".

```bash
ollama pull qwen3:4b
```

**Windows, Docker, the other demo users and use in a real office:** see [Code/README.md](Code/README.md).

### Tests

```bash
.venv/bin/python -m pytest
```

Two tests use the real model and are skipped when Ollama is not running.

## What is in this repository

| Path | Content |
|---|---|
| [Technical_Report.pdf](Technical_Report.pdf) | Technical report, 4 pages |
| [Presentation.pdf](Presentation.pdf) | Slides, also as [PowerPoint](Presentation.pptx) |
| [Code/app](Code/app) | The app |
| [Code/app/extraction](Code/app/extraction) | PDF text, prompt, three readers and the checks |
| [Code/tests](Code/tests) | Automated tests |
| [Code/samples](Code/samples) | 44 invented purchase orders and two Excel lists |
| [Code/docs](Code/docs) | Measurements and [where each requirement is met](Code/docs/Requirements_Check.md) |

## Next steps

1. Test with real, anonymised orders
2. Text recognition for scans, with a second reader to compare
3. A connection to the accounting system
