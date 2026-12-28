"""Our own feature: a privacy unit test. Search every output for raw identifiers."""
import csv
from pathlib import Path
import duckdb

SENSITIVE = ["id", "ssn", "drivers", "passport", "first", "last", "maiden", "address"]


def leak_check(data_dir, out_dir):
    with open(Path(data_dir) / "patients.csv", newline="", encoding="utf-8") as f:
        secrets = {v.strip().lower() for row in csv.DictReader(f)
                   for k, v in row.items() if k and k.lower() in SENSITIVE and v and len(v.strip()) >= 4}
    found = set()
    db = duckdb.connect(str(Path(out_dir) / "clean.duckdb"), read_only=True)
    for (table,) in db.execute("SHOW TABLES").fetchall():
        cols = [c[0] for c in db.execute(f"DESCRIBE {table}").fetchall() if c[1] == "VARCHAR"]
        for col in cols:
            for (value,) in db.execute(f'SELECT DISTINCT "{col}" FROM {table}').fetchall():
                text = (value or "").lower()
                # whole value or whole word, so "Will" does not match inside another word
                words = {text, *text.split()}
                if words & secrets:
                    found.add(f"{table}.{col}")
    db.close()
    return sorted(found)
