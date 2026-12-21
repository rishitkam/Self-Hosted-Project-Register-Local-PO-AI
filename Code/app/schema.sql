-- AUTOINCREMENT: the id of a removed row is never used again, so old log entries cannot show up elsewhere.
-- Money is stored as whole cents (INTEGER), dates as ISO text (YYYY-MM-DD).

CREATE TABLE IF NOT EXISTS users (
    id              INTEGER PRIMARY KEY,
    username        TEXT NOT NULL UNIQUE COLLATE NOCASE,
    full_name       TEXT NOT NULL,
    role            TEXT NOT NULL CHECK (role IN ('admin', 'pm')),
    password_hash   TEXT NOT NULL,
    active          INTEGER NOT NULL DEFAULT 1,
    session_version INTEGER NOT NULL DEFAULT 1,
    must_change     INTEGER NOT NULL DEFAULT 0  -- 1: the password came from an admin, so the user must choose an own one
);

CREATE TABLE IF NOT EXISTS practice_areas (
    code   TEXT PRIMARY KEY CHECK (code GLOB '[0-9][0-9]'),
    name   TEXT NOT NULL,
    active INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS clients (
    id   INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE COLLATE NOCASE
);

-- One counter per year and practice area. It only ever goes up, so a number is never reused.
CREATE TABLE IF NOT EXISTS id_counters (
    year      INTEGER NOT NULL,
    area_code TEXT NOT NULL REFERENCES practice_areas(code),
    last_seq  INTEGER NOT NULL,
    PRIMARY KEY (year, area_code)
);

CREATE TABLE IF NOT EXISTS projects (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    project_no     TEXT NOT NULL UNIQUE
                   CHECK (project_no GLOB '[0-9][0-9].[0-9][0-9].[0-9][0-9][0-9]'),
    title          TEXT NOT NULL,
    client_id      INTEGER NOT NULL REFERENCES clients(id),
    area_code      TEXT NOT NULL REFERENCES practice_areas(code),
    pm_id          INTEGER NOT NULL REFERENCES users(id),
    status         TEXT NOT NULL CHECK (status IN ('planned', 'active', 'on_hold', 'completed', 'cancelled')),
    start_date     TEXT NOT NULL,
    end_date       TEXT NOT NULL,
    contract_cents INTEGER NOT NULL CHECK (contract_cents >= 0),
    payment_days   INTEGER NOT NULL DEFAULT 30 CHECK (payment_days BETWEEN 0 AND 365),
    legacy_ref     TEXT UNIQUE,
    import_id      INTEGER REFERENCES imports(id) ON DELETE SET NULL,  -- the import that created it
    notes          TEXT NOT NULL DEFAULT '',
    version        INTEGER NOT NULL DEFAULT 1,
    budget_version INTEGER NOT NULL DEFAULT 1,
    created_at     TEXT NOT NULL,
    CHECK (end_date >= start_date)
);
CREATE INDEX IF NOT EXISTS ix_projects_pm ON projects(pm_id);

CREATE TABLE IF NOT EXISTS budgets (
    project_id    INTEGER NOT NULL REFERENCES projects(id),
    year          INTEGER NOT NULL CHECK (year BETWEEN 2000 AND 2099),
    planned_cents INTEGER NOT NULL CHECK (planned_cents >= 0),
    actual_cents  INTEGER NOT NULL DEFAULT 0 CHECK (actual_cents >= 0),
    PRIMARY KEY (project_id, year)
);

-- The status of a payment (planned, to invoice, open, overdue, paid) is not stored.
-- It is worked out from the dates, so it can never be out of date.
-- received_cents is what has arrived so far. paid_date is set only when everything has arrived.
CREATE TABLE IF NOT EXISTS payments (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id   INTEGER NOT NULL REFERENCES projects(id),
    description  TEXT NOT NULL,
    amount_cents INTEGER NOT NULL CHECK (amount_cents > 0),
    planned_date TEXT NOT NULL,
    invoice_no   TEXT UNIQUE,
    invoice_date TEXT,
    due_date     TEXT,
    paid_date    TEXT,
    version      INTEGER NOT NULL DEFAULT 1,
    received_cents INTEGER NOT NULL DEFAULT 0 CHECK (received_cents BETWEEN 0 AND amount_cents),
    CHECK ((invoice_no IS NULL) = (invoice_date IS NULL)),
    CHECK ((invoice_date IS NULL) = (due_date IS NULL)),
    CHECK (paid_date IS NULL OR invoice_date IS NOT NULL)
);
CREATE INDEX IF NOT EXISTS ix_payments_project ON payments(project_id);

CREATE TABLE IF NOT EXISTS audit_log (
    id         INTEGER PRIMARY KEY,
    ts         TEXT NOT NULL,
    user_id    INTEGER,
    username   TEXT NOT NULL,
    source     TEXT NOT NULL,
    project_id INTEGER,
    entity     TEXT NOT NULL,
    entity_ref TEXT NOT NULL,
    action     TEXT NOT NULL,
    field      TEXT NOT NULL DEFAULT '',
    old_value  TEXT NOT NULL DEFAULT '',
    new_value  TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS ix_audit_project ON audit_log(project_id);

CREATE TRIGGER IF NOT EXISTS audit_no_update BEFORE UPDATE ON audit_log
BEGIN SELECT RAISE(ABORT, 'The change log cannot be edited'); END;
CREATE TRIGGER IF NOT EXISTS audit_no_delete BEFORE DELETE ON audit_log
BEGIN SELECT RAISE(ABORT, 'The change log cannot be deleted'); END;

CREATE TABLE IF NOT EXISTS settings (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

-- Every saved prompt is a new row. Exactly one is active.
CREATE TABLE IF NOT EXISTS prompts (
    version     INTEGER PRIMARY KEY,
    system_text TEXT NOT NULL,
    user_text   TEXT NOT NULL,
    note        TEXT NOT NULL DEFAULT '',
    active      INTEGER NOT NULL DEFAULT 0,
    created_by  TEXT NOT NULL,
    created_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS po_drafts (
    id             INTEGER PRIMARY KEY,
    filename       TEXT NOT NULL,
    sha256         TEXT NOT NULL,
    status         TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'confirmed', 'rejected')),
    engine         TEXT NOT NULL,
    model          TEXT NOT NULL DEFAULT '',
    prompt_version INTEGER,
    duration_ms    INTEGER NOT NULL DEFAULT 0,
    notice         TEXT NOT NULL DEFAULT '',
    raw_response   TEXT NOT NULL DEFAULT '',
    result_json    TEXT NOT NULL,
    confirmed_json TEXT,
    project_id     INTEGER REFERENCES projects(id),
    created_by     INTEGER NOT NULL REFERENCES users(id),
    created_at     TEXT NOT NULL,
    decided_by     INTEGER REFERENCES users(id),
    decided_at     TEXT,
    reading_with   TEXT NOT NULL DEFAULT '',  -- "ollama:qwen3:4b" while it waits or is read, otherwise empty
    reading_since  TEXT                       -- set when the reader starts with it
);

-- A project can have several orders: the first one, call-offs and amendments.
-- The client is the one who sent the order. Together with the number it identifies the order,
-- so the same order cannot be booked twice.
CREATE TABLE IF NOT EXISTS purchase_orders (
    id         INTEGER PRIMARY KEY,
    project_id INTEGER NOT NULL REFERENCES projects(id),
    client_id  INTEGER NOT NULL REFERENCES clients(id),
    number     TEXT NOT NULL COLLATE NOCASE,
    order_date TEXT,
    net_cents  INTEGER CHECK (net_cents >= 0),        -- NULL: not known, from an old list with several numbers
    draft_id   INTEGER UNIQUE REFERENCES po_drafts(id),  -- NULL: entered by hand or imported
    created_at TEXT NOT NULL,
    UNIQUE (client_id, number)
);
CREATE INDEX IF NOT EXISTS ix_orders_project ON purchase_orders(project_id);

CREATE TABLE IF NOT EXISTS imports (
    id         INTEGER PRIMARY KEY,
    filename   TEXT NOT NULL,
    status     TEXT NOT NULL DEFAULT 'preview' CHECK (status IN ('preview', 'done')),
    plan_json  TEXT NOT NULL,
    created_by INTEGER NOT NULL REFERENCES users(id),
    created_at TEXT NOT NULL,
    undone_at  TEXT  -- set when a finished import was undone
);
