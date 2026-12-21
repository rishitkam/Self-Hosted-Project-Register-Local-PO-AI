"""Measure each reader against the known answers for the synthetic purchase orders.

    python scripts/evaluate_po.py rules ollama:qwen3:4b ollama:granite3.3:2b

    python scripts/evaluate_po.py --hard ollama:qwen3:4b     the 18 difficult orders
    python scripts/evaluate_po.py --unseen ollama:qwen3:4b   the 15 exam orders
    python scripts/evaluate_po.py --rescore                  check the saved answers again, without a model

The simple orders were written together with the prompt, and the checks were improved with the
difficult ones. The exam orders were kept apart until the reader was finished and never used to
change anything, so only they tell how well the reader does on orders it has not met before.

A field counts as correct only if the final value equals the expected value exactly.
"warned" counts wrong fields that the confirmation screen marks with a warning.
"""
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.db import DEFAULT_SETTINGS  # noqa: E402
from app.extraction.checks import DOCUMENT, LABELS, review  # noqa: E402
from app.extraction.engines import EngineError, RulesEngine, build_engine  # noqa: E402
from app.extraction.pdf import read_pdf  # noqa: E402
from app.extraction.prompt import DEFAULT_SYSTEM, DEFAULT_USER  # noqa: E402
from app.formats import parse_money  # noqa: E402

SETS = {"": "", "--hard": "_hard", "--unseen": "_unseen"}  # option: ending of the folder and of the result file
PROMPT = {"system_text": DEFAULT_SYSTEM, "user_text": DEFAULT_USER, "version": 1}


def score(result, expected):
    """Return {field: (ok, warned, got)} including the payment schedule as one field."""
    out = {}
    general = result["warnings"].keys() & set(DOCUMENT)  # a warning that asks to check every value
    for key in LABELS:
        got = result["values"][key]
        if key == "contract":
            got = parse_money(got)
        ok = (str(got).casefold() == str(expected[key]).casefold())
        out[key] = (ok, bool(general) or key in result["warnings"], got)
    got = [[m["planned_date"], parse_money(m["amount"])] for m in result["milestones"]]
    out["milestones"] = (got == expected["milestones"], bool(general) or "milestones" in result["warnings"], got)
    return out


def summarise(rows):
    cells = [f for r in rows for f in r["fields"].values()]
    wrong = [c for c in cells if not c[0]]
    return {"correct": len(cells) - len(wrong), "total": len(cells), "wrong": len(wrong),
            "wrong_but_warned": sum(c[1] for c in wrong), "correct_but_warned": sum(c[0] and c[1] for c in cells),
            "seconds_per_po": round(sum(r["seconds"] for r in rows) / len(rows), 1)}


def main(specs):
    rescore = "--rescore" in specs
    ending = next((SETS[s] for s in specs if s in SETS), "")
    folder, target = ROOT / "samples" / f"purchase_orders{ending}", ROOT / "docs" / f"po_evaluation{ending}.json"
    saved = json.loads(target.read_text(encoding="utf-8")) if rescore else {}
    specs = [s for s in specs if not s.startswith("--")] or list(saved) or ["rules"]
    expected = json.loads((folder / "expected.json").read_text(encoding="utf-8"))
    report = {}
    for spec in specs:
        engine, _, model = spec.partition(":")
        rows = {}
        for name, truth in expected.items():
            text, pages = read_pdf((folder / name).read_bytes())
            start = time.monotonic()
            try:
                if rescore and engine != "rules":  # the answer of the model is kept, only the checks run again
                    old = saved[spec]["orders"][name]
                    fields, start = old["raw"], start - old["seconds"]
                else:
                    fields, _ = build_engine(DEFAULT_SETTINGS, engine, model or None).extract(text, PROMPT)
            except EngineError as exc:  # the app uses the offline rules in this case, so count those
                print(f"{spec} {name}: {exc} Scored with the offline rules.")
                fields, _ = RulesEngine().extract(text)
            seconds = time.monotonic() - start
            result = review(fields, text, pages, DEFAULT_SETTINGS["company_name"])
            rows[name] = {"seconds": round(seconds, 1), "raw": fields, "fields": score(result, truth)}
            wrong = {k: v[2] for k, v in rows[name]["fields"].items() if not v[0]}
            right = len(rows[name]["fields"]) - len(wrong)
            print(f"{spec:24} {name:34} {right}/{len(rows[name]['fields'])} {seconds:6.1f}s  {wrong or ''}", flush=True)
        summary = summarise(list(rows.values()))
        report[spec] = {"summary": summary, "orders": rows}
        print(f"{spec}: {summary}\n", flush=True)
    if target.exists():  # keep the results of readers that were not measured this time
        report = json.loads(target.read_text(encoding="utf-8")) | report
    target.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Written to {target}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
