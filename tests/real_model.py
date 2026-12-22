"""Plans real instructions with a real local model (run by GitHub Actions; needs Ollama). Nothing is executed."""
import os
import sys
import tempfile
import time
from pathlib import Path

TMP = Path(tempfile.mkdtemp())
os.environ["EOS_DATA"] = str(TMP / "data")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from eos import core, engine, planner, providers, tools

MODEL = os.environ.get("EOS_TEST_MODEL", "qwen2.5:3b")
tools.load_all()
work = TMP / "work"
work.mkdir()
(work / "minutes.txt").write_text("The launch date is Friday 14 March. The budget is 900 dollars.", encoding="utf-8")
core.put("roots", [str(work)])
core.put("providers", {"ollama": {"model": MODEL}})

CASES = [
    (f"Put the things in {work} into folders by kind", "files.organize"),
    (f"Which files inside {work} have exactly the same content?", "files.duplicates"),
    (f"Save a zip copy of the folder {work}", "files.backup"),
    ("Make a PDF titled Meeting saying: we agreed to ship on Friday", "documents.report"),
    ("Look up what a solar inverter does and summarise it with sources", "web."),
    ("Let me know whether https://example.com is different from last time", "web."),
    (f"Show me what is in {work}", "files.list"),
    (f"Find the text launch inside the documents in {work}", "files.search"),
]
passed = 0
for text, expected in CASES:
    start = time.time()
    try:
        plan = planner.ai_plan(text, [])
        steps = planner._tidy(plan.get("steps"), [], text)
        engine.validate(steps)
        got = [s["tool"] for s in steps]
        ok = bool(got) and got[0].startswith(expected)
        if ok and str(work) in text:  # the folder must be copied exactly
            ok = str(work) in str(steps[0]["args"])
        detail = f"{got} {steps[0]['args'] if steps else plan.get('reason')}"
    except Exception as e:
        ok, detail = False, f"{type(e).__name__}: {e}"
    passed += ok
    print(f"{'PASS' if ok else 'FAIL'} {time.time() - start:5.1f}s {expected:20} {detail[:260]}", flush=True)

# follow-up: the model must point at the earlier result instead of inventing content
try:
    previous = {"text": "Inverters turn DC into AC.", "sources": []}
    steps = planner._tidy(planner.ai_plan("Put that into a Word document called Notes", [], previous).get("steps"), [],
                          "Put that into a Word document called Notes")
    engine.validate(steps, previous)
    good = steps[0]["tool"] == "documents.report" and "{{step0.text}}" in steps[0]["args"]["content"]
    print(f"{'PASS' if good else 'FAIL'} follow-up: {steps[0]['tool']} {steps[0]['args']}", flush=True)
except Exception as e:
    print(f"FAIL follow-up: {type(e).__name__}: {e}")

answer = providers.chat("Answer only from the document.",
                        (work / "minutes.txt").read_text() + "\n\nQuestion: What is the budget?")
ok = "900" in answer
print(f"{'PASS' if ok else 'FAIL'} question answering: {answer[:200]!r}")
print(f"planning: {passed}/{len(CASES)}; usage: {core.get('usage')}")
sys.exit(0 if ok and passed >= int(len(CASES) * 0.75) else 1)
