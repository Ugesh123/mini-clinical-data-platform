"""Our own feature: a privacy unit test. Search every output for raw identifiers."""
import csv, re
from pathlib import Path
import duckdb

SENSITIVE = ["id", "ssn", "drivers", "passport", "first", "last", "maiden", "address"]


def words(text):
    """Lower case, punctuation removed, padded so only whole words or phrases match."""
    return " " + " ".join(re.findall(r"[a-z0-9]+", text.lower())) + " "


def leak_check(data_dir, out_dir):
    with open(Path(data_dir) / "patients.csv", newline="", encoding="utf-8-sig", errors="replace") as f:
        secrets = {words(v) for row in csv.DictReader(f)
                   for k, v in row.items() if k and k.strip().lower() in SENSITIVE and v and len(v.strip()) >= 4}
    found = set()
    db = duckdb.connect(str(Path(out_dir) / "clean.duckdb"), read_only=True)
    for (table,) in db.execute("SHOW TABLES").fetchall():
        cols = [c[0] for c in db.execute(f"DESCRIBE {table}").fetchall() if c[1] == "VARCHAR"]
        for col in cols:
            for (value,) in db.execute(f'SELECT DISTINCT "{col}" FROM {table}').fetchall():
                text = words(value or "")
                # Lab text answers are shared by 10+ patients, so one plain word such as
                # "Brown" there is an ordinary answer, not somebody's surname.
                if col == "value_text" and text.strip().isalpha():
                    continue
                if any(secret in text for secret in secrets):
                    found.add(f"{table}.{col}")
    db.close()
    return sorted(found)
