"""python run.py --data <folder>   builds the clean store and answers the research question."""
import argparse, json
from pipeline.build import build
from pipeline.leakcheck import leak_check
from pipeline.query import research_question
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument("--data", required=True, help="folder with the four CSV files")
ap.add_argument("--out", default="output")
a = ap.parse_args()
report = build(a.data, a.out)
print(json.dumps(report, indent=2))
try:
    leaks = leak_check(a.data, a.out)
except BaseException:
    (Path(a.out) / "clean.duckdb").unlink()  # unchecked output is not kept
    raise
print("Leak check:", "PASS" if not leaks else f"REVIEW these columns: {leaks}")
if not leaks:
    print("Research question:", research_question(Path(a.out) / "clean.duckdb"))
else:
    (Path(a.out) / "clean.duckdb").unlink()  # never leave a leaking file behind
    raise SystemExit(1)
