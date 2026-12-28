"""Second opinion: answers the research question straight from the raw CSVs, without
the pipeline, date shifting or DuckDB.  python verify.py --data <folder>"""
import argparse, csv
from datetime import date
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument("--data", required=True)
folder = Path(ap.parse_args().data)


def rows(name):
    with open(folder / f"{name}.csv", newline="", encoding="utf-8-sig", errors="replace") as f:
        for r in csv.DictReader(f):
            yield {k.upper(): (v or "").strip() for k, v in r.items() if k}


def day(text):
    try:
        return date.fromisoformat(text[:10])
    except ValueError:
        return None


births = {r["ID"]: day(r["BIRTHDATE"]) for r in rows("patients")}
diabetic = {r["PATIENT"] for r in rows("conditions") if r["CODE"] == "44054006" and day(r["START"])}
first = {}
for r in rows("medications"):
    d = day(r["START"])
    if d and "metformin" in r["DESCRIPTION"].lower():
        p = r["PATIENT"]
        first[p] = min(d, first.get(p, d))

eligible = set()
for p, d in first.items():
    b = births.get(p)
    if b and p in diabetic:
        age = d.year - b.year - ((d.month, d.day) < (b.month, b.day))
        if age >= 18:
            eligible.add(p)

found = set()
for r in rows("observations"):
    p, d = r["PATIENT"], day(r["DATE"])
    if p in eligible and r["CODE"] == "4548-4" and r["UNITS"] == "%" and d and d > first[p]:
        try:
            if 5.7 < float(r["VALUE"]) <= 25:
                found.add(p)
        except ValueError:
            pass
print("Independent answer:", len(found))
