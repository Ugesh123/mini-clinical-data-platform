"""Every birth date from 1900 to today gets a shift that keeps age 18+ exact."""
from datetime import date, timedelta
from pipeline.privacy import shift_days, adult_from

d, n = date(1900, 1, 1), 0
while d <= date.today():
    off = timedelta(days=shift_days(b"test-key", str(n), d))
    assert adult_from(d + off) == adult_from(d) + off, d
    d += timedelta(days=1); n += 1
print("OK", n, "birth dates")

# Regression checks for problems found in review.
import csv, tempfile
from pathlib import Path
import duckdb
from pipeline.build import build, generic_drugs
from pipeline.query import count_patients

assert generic_drugs("{28 (Norethindrone 0.35 MG Oral Tablet) } Pack [Errin]") == ["norethindrone"]

with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    def write(name, rows):
        with open(tmp / f"{name}.csv", "w", newline="") as f:
            csv.writer(f).writerows(rows)
    write("patients", [["Id", "BIRTHDATE", "DEATHDATE", "GENDER"], ["a", "1970-01-01", "", "F"]])
    write("conditions", [["START", "STOP", "PATIENT", "CODE", "DESCRIPTION"],
                         ["2010-01-01", "", "a", "1", "lives at 1 Oak Street"]])
    write("medications", [["START", "STOP", "PATIENT", "CODE", "DESCRIPTION"]])
    write("observations", [["DATE", "PATIENT", "CODE", "DESCRIPTION", "VALUE", "UNITS"],
                           ["2015-01-01", "a", "10834-0", "Globulin", "28", "g/L"],
                           ["2015-01-01", "a", "10834-0", "Globulin", "3", "g/L", "extra", "extra"]])
    report = build(tmp, tmp / "out", tmp / "key")
    db = duckdb.connect(str(tmp / "out" / "clean.duckdb"), read_only=True)
    assert db.execute("SELECT value, unit FROM observations").fetchall() == [(2.8, "g/dL")]
    assert "Oak" not in str(db.execute("SELECT * FROM conditions").fetchall())
    db.close()
    assert report["removed_by_reason"]["observations: wrong number of fields"] == 1
    for bad in ({"diagnosis": "1", "lab": ""}, {"db_path": "x"}):
        try:
            count_patients(tmp / "out" / "clean.duckdb", **bad)
            raise AssertionError(f"accepted {bad}")
        except ValueError:
            pass
# A BOM in patients.csv must not switch the leak check off.
from pipeline.leakcheck import leak_check
assert generic_drugs("Ferrous sulfate 325 MG Oral Tablet") == ["ferrous sulfate"]
with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    (tmp / "patients.csv").write_text("Id,LAST\nabc-123,Brown\n", encoding="utf-8-sig")
    db = duckdb.connect(str(tmp / "clean.duckdb"))
    db.execute("CREATE TABLE medications(code VARCHAR); INSERT INTO medications VALUES ('abc-123')")
    db.execute("CREATE TABLE observations(value_text VARCHAR); INSERT INTO observations VALUES ('Brown')")
    db.close()
    assert leak_check(tmp, tmp) == ["medications.code"]
print("OK review checks")
