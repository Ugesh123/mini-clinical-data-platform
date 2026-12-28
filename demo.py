"""Creates made-up data with deliberately bad rows and shows how the pipeline responds."""
import csv, json, shutil
from datetime import date, timedelta
from pathlib import Path
from pipeline.build import build
from pipeline.query import count_patients, research_question
from pipeline.leakcheck import leak_check

data, out = Path("demo_data"), Path("demo_output")
shutil.rmtree(data, ignore_errors=True); data.mkdir()

def write(name, header, rows):
    with open(data / f"{name}.csv", "w", newline="") as f:
        w = csv.writer(f); w.writerow(header); w.writerows(rows)

ids = [f"test-patient-{i:03d}" for i in range(40)]
write("patients", ["Id", "BIRTHDATE", "DEATHDATE", "SSN", "FIRST", "LAST", "ADDRESS", "GENDER"],
      [[p, f"19{60+i%30}-03-15", "", f"999-00-{i:04d}", f"Testfirst{i}", f"Testlast{i}", f"{i} Test Street", "F"]
       for i, p in enumerate(ids)])
write("conditions", ["START", "STOP", "PATIENT", "CODE", "DESCRIPTION"],
      [["2010-01-01", "", p, "44054006", "Diabetes"] for p in ids[:25]]
      + [["2012-01-01", "", ids[0], "99999", "Rare test condition"]])
meds = [["2015-01-01T10:00:00Z", "", p, "860975",
         "24 HR Metformin hydrochloride 500 MG Extended Release Oral Tablet"] for p in ids[:25]]
write("medications", ["START", "STOP", "PATIENT", "CODE", "DESCRIPTION"], meds + [meds[0]])
obs = [["2016-05-05T09:00:00Z", p, "4548-4", "HbA1c", "6.5", "%"] for p in ids[:20]]
bad = [
    ["2016-05-05T09:00:00Z", ids[20], "4548-4", "HbA1c", "48", "mmol/mol"],   # other unit: converted
    ["2016-05-05T09:00:00Z", ids[21], "4548-4", "HbA1c", "140", "mg/dL"],     # wrong unit: rejected
    ["2016-05-05T09:00:00Z", ids[22], "4548-4", "HbA1c", "48", "%"],          # mislabelled: rejected
    ["2016-02-30T09:00:00Z", ids[23], "4548-4", "HbA1c", "7.0", "%"],         # impossible date
    ["2016-05-05T09:00:00Z", "nobody", "4548-4", "HbA1c", "7.0", "%"],        # unknown patient
    ["2015-01-01T23:00:00Z", ids[24], "4548-4", "HbA1c", "7.0", "%"],         # same day: kept, not counted
]
write("observations", ["DATE", "PATIENT", "CODE", "DESCRIPTION", "VALUE", "UNITS"], obs + bad)

report = build(data, out)
db = out / "clean.duckdb"
print("Rows removed, by reason:", json.dumps(report["removed_by_reason"], indent=2))
print("Values changed:", report["values_changed"])
answer = research_question(db)
print("Research question:", answer, "(expected 21)")
single = count_patients(db, diagnosis="99999")
print("Query to single out one patient:", single)
leaks = leak_check(data, out)
print("Leak check:", "PASS" if not leaks else leaks)
assert answer == {"refused": False, "count": 21}
assert single["refused"] and not leaks
print("ALL CHECKS PASSED")
