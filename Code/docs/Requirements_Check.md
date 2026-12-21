# Where each requirement is met

Use the demo data (`README.md`, "Start the demo"). Sign in as `admin` unless the table says otherwise.

| Requirement | See it in the app | In the code | Tests |
|---|---|---|---|
| Self-hosted intranet web app with SQLite | Runs with one command, loads nothing from the internet | `manage.py`, `app/main.py`, `app/schema.sql` | `test_access.py` |
| Automatic project IDs (YY.PP.NNN) | Projects, New project: the number appears after saving | `next_project_no` in `app/register.py` | `test_register.py`, also with eight parallel writers |
| Multi-year budgets | Project page, "Budget by year" | `save_budgets`, `split_by_months` | `test_register.py` |
| Payment schedules | Project page, "Payment schedule"; partial payments on RE-2003 | `save_payment`, `payment_status` | `test_register.py`, `test_partial_payments.py` |
| Two roles (Admin, PM) | Sign in as `clara`, open /projects/26.02.002: refused | `can_access`, `scope`, `admin_user` | `test_access.py`, `test_protection.py` |
| Change log | Change log, and at the bottom of each project | `log`, `log_changes`, triggers in `app/schema.sql` | `test_protection.py` |
| Overdue-invoice alerts | Red number in the menu, overview, Invoices | `overdue_count`, `list_payments` | `test_register.py` |
| Editable prompt configuration | Prompt: each saved change is a new version, going back is possible | `prompt_save`, `prompt_activate` in `app/routes_admin.py` | `test_purchase_orders.py` |
| Switchable local model | Purchase orders, "Read with"; Settings | `build_engine` and three readers in `app/extraction/engines.py` | `test_engines.py`, two tests with the real model |
| PO PDF reader tested on at least five PDFs | 44 synthetic orders in `samples/`: 43 are scored, one is a scan that the app must refuse | `scripts/evaluate_po.py`, results in `docs/po_evaluation*.json` | `test_purchase_orders.py`, `test_po_checks.py` |
| Human confirmation | Upload an order: nothing is saved before "Confirm and save" | `check_confirmation`, `save_confirmation` in `app/routes_po.py` | `test_purchase_orders.py` |
| Excel importer, 30+ synthetic rows | Excel import; `samples/legacy_projects.xlsx` has 40 rows | `plan_import`, `commit_import`, `undo_import` in `app/excel_io.py` | `test_excel.py`, `test_undo_import.py` |
| Formatted .xlsx export | Projects, Export to Excel | `export_workbook` in `app/excel_io.py` | `test_excel.py`, `test_protection.py` |
| At least 15 pytest tests | `python -m pytest` | `tests/` | The report gives the number |
| Report, 3 to 4 pages | `Technical_Report.pdf`, next to the folder `Code` | | |
| 5 to 7 slides | `Presentation.pptx`, next to the folder `Code` | | |
| Only synthetic data, no credentials | All names and amounts are invented. The four demo passwords in the README work only for the demo data | | |

More than was asked: purchase orders are read in the background, an import can be undone, the interface can be switched to German, and a project can have several orders.
