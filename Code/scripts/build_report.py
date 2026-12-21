"""Fill the measured numbers into docs/report.html and print it as PDF with Chrome.

    python scripts/build_report.py [path to Chrome]
"""
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
NAMES = {"ollama:qwen3:4b": "qwen3:4b (default)", "ollama:granite3.3:2b": "granite3.3:2b", "rules": "Search rules, no AI"}


def load(name):
    return json.loads((DOCS / name).read_text(encoding="utf-8"))


def numbers():
    """Everything the report and the slides quote, taken from the measurement files and the tests."""
    sets = {name: load(f"po_evaluation{ending}.json") for name, ending in
            (("easy", ""), ("hard", "_hard"), ("exam", "_unseen"))}
    readers = {k: {name: data[k]["summary"] for name, data in sets.items()} for k in NAMES}
    for r in readers.values():
        r["silent"] = r["exam"]["wrong"] - r["exam"]["wrong_but_warned"]
    before, old = load("po_evaluation_hard_before.json"), load("po_evaluation_unseen_before.json")["ollama:qwen3:4b"]["summary"]["all"]
    seconds = [o["seconds"] for o in sets["exam"]["ollama:qwen3:4b"]["orders"].values()]
    cases = subprocess.run([sys.executable, "-m", "pytest", "--collect-only", "-q"], cwd=ROOT, capture_output=True, text=True)
    functions = sum(len(re.findall(r"^def test_", f.read_text(encoding="utf-8"), re.M)) for f in (ROOT / "tests").glob("test_*.py"))
    return {"readers": readers, "functions": functions, "cases": int(re.search(r"(\d+) tests", cases.stdout)[1]),
            "before": sum(v["right"] for v in before.values()), "before_silent": sum(len(v["silent"]) for v in before.values()),
            "old": old, "seconds": f"{min(seconds):.0f} to {max(seconds):.0f} seconds", "perfect": sum(all(f[0] for f in o["fields"].values()) for o in sets["exam"]["ollama:qwen3:4b"]["orders"].values())}


if __name__ == "__main__":
    n = numbers()
    rows = ""
    for key, name in NAMES.items():
        r = n["readers"][key]
        rows += f"<tr><td>{name}</td>" + "".join(f'<td class="n">{c}</td>' for c in (
            *(f"{r[s]['correct']} of {r[s]['total']}" for s in ("easy", "hard", "exam")),
            r["silent"], r["exam"]["correct_but_warned"])) + "</tr>\n"
    old, exam = n["old"], n["readers"]["ollama:qwen3:4b"]["exam"]
    old_text = (f"On the same exam, the version from before these improvements read {old['correct']} fields correctly, with "
                f"{old['wrong'] - old['wrong_but_warned']} silent errors and {old['correct_but_warned']} needless warnings.")
    html = (DOCS / "report.html").read_text(encoding="utf-8")
    for mark, value in {"@ROWS@": rows, "@UNSEEN@": exam["correct"], "@SECONDS@": n["seconds"], "@PERFECT@": n["perfect"], "@OLDREADER@": old_text,
                        "@BEFORE@": n["before"], "@BSILENT@": n["before_silent"],
                        "@TESTS@": f"The {n['functions']} test functions run {n['cases']} cases"}.items():
        html = html.replace(mark, str(value))
    with tempfile.NamedTemporaryFile("w", suffix=".html", dir=DOCS, encoding="utf-8") as f:
        f.write(html)
        f.flush()
        subprocess.run([sys.argv[1] if len(sys.argv) > 1 else CHROME, "--headless=new", "--disable-gpu",
                        "--no-pdf-header-footer", f"--print-to-pdf={DOCS / 'Technical_Report.pdf'}", Path(f.name).as_uri()],
                       check=True, capture_output=True, timeout=90)
    print("docs/Technical_Report.pdf written")
