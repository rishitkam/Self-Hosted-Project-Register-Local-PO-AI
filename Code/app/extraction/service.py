"""Read an uploaded purchase order with the chosen engine, with the offline rules as fallback."""
import time

from .checks import review
from .engines import EngineError, RulesEngine, build_engine


def active_prompt(conn):
    return conn.execute("SELECT * FROM prompts WHERE active = 1").fetchone()


def read_order(text, pages, settings, prompt, engine=None, model=None) -> dict:
    """Returns the columns for po_drafts. Holds no database lock while the model works."""
    engine = engine or settings["engine"]
    started, notice = time.monotonic(), ""
    try:
        reader = build_engine(settings, engine, model)
        fields, raw = reader.extract(text, prompt)
    except EngineError as exc:
        if settings["fallback_rules"] != "1":
            raise
        notice = f"{exc} The offline rules were used instead."
        engine, reader = "rules", RulesEngine()
        fields, raw = reader.extract(text)
    return {"engine": engine, "model": reader.model, "notice": notice, "raw_response": raw,
            "prompt_version": None if engine == "rules" else prompt["version"],
            "duration_ms": round((time.monotonic() - started) * 1000), "result": review(fields, text, pages, settings["company_name"])}
