"""Reads purchase orders in the background, one after the other.

The local model needs 15 to 40 seconds per order, and more for very long ones, and works on one order at a time. So an upload
only puts the order on the waiting list and answers at once; one thread works through the list.
The list is also kept in the database (reading_with is not empty), so a restart loses no order.
"""
import json
import logging
import queue
import threading

from . import register as reg
from .db import connect, get_settings, now, tx
from .extraction.engines import EngineError
from .extraction.pdf import PdfError, read_pdf
from .extraction.service import active_prompt, read_order

log = logging.getLogger("register")


class ReadingQueue:
    """The waiting list of one app and the thread that works through it."""

    def __init__(self, db_path, uploads):
        self.db_path, self.uploads, self.waiting = db_path, uploads, queue.Queue()
        conn = connect(db_path)
        with tx(conn):  # orders that were waiting or half read when the app was stopped are read now
            left = conn.execute("UPDATE po_drafts SET reading_since = NULL WHERE reading_with <> '' RETURNING id").fetchall()
        conn.close()
        for draft_id in sorted(row["id"] for row in left):
            self.add(draft_id)
        # daemon: a model that is still working does not keep the app from stopping
        threading.Thread(target=self.work, name="reader", daemon=True).start()

    def add(self, draft_id):
        self.waiting.put(draft_id)

    def before(self, draft_id):
        """How many orders are read before this one."""
        with self.waiting.mutex:
            waiting = list(self.waiting.queue)
        return waiting.index(draft_id) + 1 if draft_id in waiting else 0

    def wait(self):
        """Wait until the list is empty and nothing is being read. For the tests."""
        self.waiting.join()

    def work(self):
        while True:
            draft_id = self.waiting.get()
            try:
                read_draft(self.db_path, self.uploads, draft_id)
            except Exception:  # whatever happens with one order, the next one is still read
                log.exception("The result of purchase order %s could not be saved", draft_id)
            finally:
                self.waiting.task_done()


def read_draft(db_path, uploads, draft_id):
    """Read one waiting order and save the result. No transaction is open while the model works."""
    conn = connect(db_path)
    try:
        with tx(conn):
            draft = conn.execute("UPDATE po_drafts SET reading_since = ? WHERE id = ? AND reading_with <> '' RETURNING *",
                                 (now(), draft_id)).fetchone()
        if not draft:
            return  # cancelled while it was waiting
        engine, _, model = draft["reading_with"].partition(":")
        result, problem = None, ""
        try:
            text, pages = read_pdf((uploads / f"{draft['sha256']}.pdf").read_bytes())
            result = read_order(text, pages, get_settings(conn), active_prompt(conn), engine, model)
        except (EngineError, PdfError) as exc:
            problem = str(exc)
        except Exception:
            log.exception("Purchase order %s could not be read", draft_id)
            problem = "An unexpected error happened. The details are in the log file of the server."
        with tx(conn):
            save_reading(conn, draft, result, problem)
    finally:
        conn.close()


def save_reading(conn, draft, result, problem):
    """Store what was read, or why it did not work. An earlier result stays when reading again fails."""
    if not conn.execute("SELECT 1 FROM po_drafts WHERE id = ? AND reading_with = ? AND reading_since = ?",
                        (draft["id"], draft["reading_with"], draft["reading_since"])).fetchone():
        return  # cancelled while the model was working, so nobody wants this result any more
    values = {"notice": problem + (" The values below are from the earlier reading." if draft["result_json"] else "")}
    if result:
        values = {k: result[k] for k in ("engine", "model", "prompt_version", "duration_ms", "notice", "raw_response")}
        values["result_json"] = json.dumps(result["result"], ensure_ascii=False)
    conn.execute(f"UPDATE po_drafts SET {', '.join(f'{k} = ?' for k in values)}, reading_with = '', reading_since = NULL"
                 " WHERE id = ?", (*values.values(), draft["id"]))
    reg.log(conn, reg.SYSTEM_USER, "purchase order", draft["filename"], "read" if result else "could not be read",
            new=(result["model"] or "offline rules") if result else problem, source="po")
