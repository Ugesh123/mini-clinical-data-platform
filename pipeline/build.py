"""Ingest four CSV files, clean, de-identify, and write one DuckDB file."""
import csv, hashlib, json, re
from collections import Counter
from datetime import date, timedelta
from pathlib import Path

import duckdb

from .privacy import load_key, pseudonym, shift_days, adult_from

# Only these columns are ever read into the clean store (allow-list).
NEEDED = {
    "patients": ["id", "birthdate", "deathdate", "gender"],
    "conditions": ["patient", "start", "stop", "code"],
    "medications": ["patient", "start", "stop", "code", "description"],
    "observations": ["patient", "date", "code", "value", "units"],
}
HBA1C = "4548-4"
# (LOINC code, incoming unit) -> (standard unit, converter)
CONVERSIONS = {
    (HBA1C, "mmol/mol"): ("%", lambda v: round(0.09148 * v + 2.152, 2)),
    ("10834-0", "g/L"): ("g/dL", lambda v: round(v / 10, 2)),
    ("2339-0", "mmol/L"): ("mg/dL", lambda v: round(v * 18.016, 2)),
    ("29463-7", "[lb_av]"): ("kg", lambda v: round(v * 0.45359237, 2)),
    ("8302-2", "[in_i]"): ("cm", lambda v: round(v * 2.54, 2)),
}
STANDARD_UNIT = {HBA1C: "%", "10834-0": "g/dL", "2339-0": "mg/dL", "29463-7": "kg", "8302-2": "cm"}
PLAUSIBLE = {HBA1C: (2.0, 25.0)}
# Same unit written two ways in this data set. Only the label changes, not the number.
SAME_UNIT = {
    ("1742-6", "[iU]/L"): "U/L", ("1920-8", "[iU]/L"): "U/L", ("6768-6", "[iU]/L"): "U/L",
    ("33914-3", "mL/min"): "mL/min/{1.73_m2}",
}
# A text answer is kept only if at least this many patients share it.
MIN_TEXT_PATIENTS = 10


def parse_date(text):
    """Calendar date exactly as written: first 10 characters, no timezone conversion."""
    text = (text or "").strip()
    if not re.match(r"^\d{4}-\d{2}-\d{2}($|[T ])", text):
        return None
    try:
        d = date.fromisoformat(text[:10])
    except ValueError:
        return None
    return d if date(1880, 1, 1) <= d <= date.today() else None


CODE_FORMAT = re.compile(r"[A-Za-z0-9-]{1,20}")  # stops free text hiding in a code


def generic_drugs(description):
    """'24 HR Metformin hydrochloride 500 MG ... [Brand]' -> ['metformin']"""
    text = re.sub(r"\[.*?\]|\{|\}", " ", description.lower())
    text = re.sub(r"abuse-deterrent|nda\d+", " ", text)
    if re.search(r"\d+\s*\(", text):  # packs: "{28 (drug ...) } Pack"
        text = re.sub(r"\d+\s*\(|\)(?=\s*(/|$))", " ", text)
    names = []
    for part in text.split(" / "):
        part = re.sub(r"^\W*(\d+(\.\d+)?\s*(hr|day|ml|mg|actuat)\s+)+", "", part.strip())
        part = re.split(r"\s\d", part)[0]
        # "sulfate" is part of the name for mineral salts, not just a salt form
        part = re.sub(r"(?<!ferrous )(?<!magnesium )(?<!zinc )\bsulfate\b", "", part)
        part = re.sub(r"\b(hydrochloride|hydrocholoride|hcl|maleate|"
                      r"tartrate|succinate|besylate|oral|tablet|capsule|injection|solution)\b", "", part)
        part = " ".join(part.split()).strip(" ,-")
        if part and part != "inert ingredients":
            names.append(part)
    return names or [description.lower().strip()]


def read_rows(folder, name, log, totals):
    """Yield (line_number, full_raw_row, needed_fields). Everything is read as text."""
    path = Path(folder) / f"{name}.csv"
    if not path.exists():
        raise SystemExit(f"Missing file: {name}.csv in the data folder")
    with open(path, newline="", encoding="utf-8-sig", errors="replace") as f:
        reader = csv.reader(f)
        header = [c.strip().lower() for c in next(reader, [])]
        missing = [c for c in NEEDED[name] if c not in header]
        if missing:
            raise SystemExit(f"{name}.csv is missing columns: {missing}")
        idx = {c: header.index(c) for c in NEEDED[name]}
        for row in reader:
            if not row:
                continue
            if len(row) != len(header):
                totals[name] += 1
                log.reject(name, reader.line_num, "wrong number of fields")
                continue
            yield reader.line_num, tuple(row), {c: row[i].strip() for c, i in idx.items()}


def fingerprint(row):
    """16-byte hash of a whole row, so duplicate checks stay small on large files."""
    text = "\x1f".join("" if v is None else v for v in row)
    return hashlib.blake2b(text.encode(), digest_size=16).digest()


class Log:
    def __init__(self):
        self.rejects, self.counts, self.changes = [], Counter(), Counter()

    def reject(self, table, line, reason):
        # No raw values here, so the reject log cannot leak anyone.
        self.rejects.append((table, line, reason))
        self.counts[(table, reason)] += 1


def build(data_dir, out_dir, key_file=".secret_key"):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    db_path = out / "clean.duckdb"
    db_path.unlink(missing_ok=True)
    key, log = load_key(key_file), Log()
    totals = Counter()

    # --- patients ---
    patients, seen = {}, set()
    out_patients = []
    for line, row, r in read_rows(data_dir, "patients", log, totals):
        totals["patients"] += 1
        if row in seen:
            log.reject("patients", line, "exact duplicate row"); continue
        seen.add(row)
        birth = parse_date(r["birthdate"])
        if not r["id"]:
            log.reject("patients", line, "blank patient id"); continue
        if r["id"] in patients:
            log.reject("patients", line, "same id, conflicting details (first kept)"); continue
        if not birth:
            log.reject("patients", line, "blank or impossible birth date"); continue
        death = parse_date(r["deathdate"])
        if r["deathdate"] and (not death or death < birth):
            death = None; log.changes["patients: bad death date blanked"] += 1
        shift = shift_days(key, r["id"], birth)
        pid = pseudonym(key, r["id"])
        move = timedelta(days=shift)
        patients[r["id"]] = (pid, birth, shift)
        out_patients.append((pid, birth + move, death + move if death else None,
                             adult_from(birth) + move, r["gender"].upper()[:1] or "U"))

    def events(table, date_col):
        """Shared checks: duplicates, known patient, required fields, dates."""
        seen = set()
        for line, row, r in read_rows(data_dir, table, log, totals):
            totals[table] += 1
            mark = fingerprint(row)
            if mark in seen:
                log.reject(table, line, "exact duplicate row"); continue
            seen.add(mark)
            if r["patient"] not in patients:
                log.reject(table, line, "unknown patient"); continue
            if not r["code"]:
                log.reject(table, line, "blank code"); continue
            if not CODE_FORMAT.fullmatch(r["code"]):
                log.reject(table, line, "code is not a valid code"); continue
            day = parse_date(r[date_col])
            if not day:
                log.reject(table, line, "blank or impossible date"); continue
            pid, birth, shift = patients[r["patient"]]
            if day < birth:
                log.reject(table, line, "dated before birth"); continue
            yield line, r, pid, timedelta(days=shift), day

    def stop_date(table, r, start, move):
        if not r["stop"]:
            return None  # blank stop = still active
        stop = parse_date(r["stop"])
        if not stop or stop < start:
            log.changes[f"{table}: bad stop date blanked"] += 1
            return None
        return stop + move

    conditions = [(p, d + m, stop_date("conditions", r, d, m), r["code"])
                  for _, r, p, m, d in events("conditions", "start")]

    medications = []
    for _, r, p, m, d in events("medications", "start"):
        drugs = generic_drugs(r["description"])
        if "metformin" in r["description"].lower() and "metformin" not in drugs:
            drugs.append("metformin")
        stop = stop_date("medications", r, d, m)
        for drug in drugs:
            medications.append((p, d + m, stop, r["code"], drug))

    observations, pending, unit_votes = [], [], {}
    texts, text_patients = [], {}
    for line, r, p, m, d in events("observations", "date"):
        code, unit, text = r["code"], r["units"], r["value"]
        if not text:
            log.reject("observations", line, "blank value"); continue
        try:
            value = float(text)
        except ValueError:
            texts.append((line, p, d + m, code, text))
            text_patients.setdefault((code, text), set()).add(p)
            continue
        if value != value or value in (float("inf"), float("-inf")):
            log.reject("observations", line, "not a finite number"); continue
        # This data labels globulin g/L although numbers under 10 are g/dL values.
        if code == "10834-0" and unit == "g/L" and value < 10:
            unit = "g/dL"
            log.changes[f"observations: {code} unit label unified to {unit}"] += 1
        if (code, unit) in SAME_UNIT:
            unit = SAME_UNIT[(code, unit)]
            log.changes[f"observations: {code} unit label unified to {unit}"] += 1
        unit_votes.setdefault(code, Counter())[unit] += 1
        pending.append((line, p, d + m, code, value, unit))

    # Second pass: a test without a fixed standard uses its most common unit,
    # so one bad first row cannot decide the unit for everyone.
    for line, p, day, code, value, unit in pending:
        standard = STANDARD_UNIT.get(code) or unit_votes[code].most_common(1)[0][0]
        if unit != standard:
            if (code, unit) not in CONVERSIONS:
                log.reject("observations", line, "unit cannot be converted to the standard unit"); continue
            value = CONVERSIONS[(code, unit)][1](value)
            unit = standard
            log.changes[f"observations: {code} converted to {standard}"] += 1
        low, high = PLAUSIBLE.get(code, (float("-inf"), float("inf")))
        if not low <= value <= high:
            log.reject("observations", line, "value outside plausible range"); continue
        observations.append((p, day, code, value, unit, None))

    for line, p, day, code, text in texts:
        if len(text_patients[(code, text)]) < MIN_TEXT_PATIENTS:
            log.reject("observations", line, "rare text answer (could identify someone)"); continue
        observations.append((p, day, code, None, None, text))

    db = duckdb.connect(str(db_path))
    import pandas as pd
    def load(name, ddl, rows, cols):
        db.execute(f"CREATE TABLE {name} ({ddl})")
        if rows:
            frame = pd.DataFrame(rows, columns=cols)
            db.register("frame", frame)
            db.execute(f"INSERT INTO {name} SELECT * FROM frame")
            db.unregister("frame")
    load("patients", "pid VARCHAR PRIMARY KEY, birth DATE, death DATE, adult_from DATE, gender VARCHAR",
         out_patients, ["pid", "birth", "death", "adult_from", "gender"])
    load("conditions", "pid VARCHAR, start DATE, stop DATE, code VARCHAR",
         conditions, ["pid", "start", "stop", "code"])
    load("medications", "pid VARCHAR, start DATE, stop DATE, code VARCHAR, drug VARCHAR",
         medications, ["pid", "start", "stop", "code", "drug"])
    load("observations", "pid VARCHAR, day DATE, code VARCHAR, value DOUBLE, unit VARCHAR, value_text VARCHAR",
         observations, ["pid", "day", "code", "value", "unit", "value_text"])
    db.close()

    removed = {t: sum(n for (tt, _), n in log.counts.items() if tt == t) for t in NEEDED}
    report = {
        "rows_read": dict(totals),
        "rows_removed": removed,
        "removed_by_reason": {f"{t}: {why}": n for (t, why), n in sorted(log.counts.items())},
        "values_changed": dict(log.changes),
    }
    (out / "report.json").write_text(json.dumps(report, indent=2))
    with open(out / "rejected_rows.csv", "w") as f:
        f.write("table,source_line,reason\n")
        f.writelines(f'{t},{n},"{why}"\n' for t, n, why in log.rejects)
    return report
