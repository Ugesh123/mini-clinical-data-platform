"""Counts only. No row ever leaves this module."""
from datetime import date
import duckdb

MIN_COUNT = 10
OPS = {"gt": ">", "gte": ">=", "lt": "<", "lte": "<="}
ALLOWED = {"diagnosis", "drug", "lab", "op", "value"}


def safe(count, total):
    """Refuse small groups, and also large groups that leave a small remainder."""
    if count < MIN_COUNT or 0 < total - count < MIN_COUNT:
        return {"refused": True, "reason": f"result would describe fewer than {MIN_COUNT} patients"}
    return {"refused": False, "count": count}


def count_patients(db_path, /, **filters):
    unknown = set(filters) - ALLOWED
    if unknown:
        raise ValueError(f"unsupported filter: {sorted(unknown)}")
    if any(str(v).strip() == "" for v in filters.values()):
        raise ValueError("filters cannot be blank")
    if ("op" in filters or "value" in filters) and "lab" not in filters:
        raise ValueError("op and value need lab")
    where, args = [], []
    if "diagnosis" in filters:
        where.append("pid IN (SELECT pid FROM conditions WHERE code = ?)")
        args.append(str(filters["diagnosis"]))
    if "drug" in filters:
        where.append("pid IN (SELECT pid FROM medications WHERE drug = ?)")
        args.append(str(filters["drug"]).lower())
    if "lab" in filters:
        op = OPS.get(filters.get("op"))
        if not op or "value" not in filters:
            raise ValueError("lab needs op (gt, gte, lt, lte) and value")
        where.append(f"pid IN (SELECT pid FROM observations WHERE code = ? AND value {op} ?)")
        args += [str(filters["lab"]), float(filters["value"])]
    if not where:
        raise ValueError("give at least one of: diagnosis, drug, lab")
    db = duckdb.connect(str(db_path), read_only=True)
    count = db.execute("SELECT count(*) FROM patients WHERE " + " AND ".join(where), args).fetchone()[0]
    total = db.execute("SELECT count(*) FROM patients").fetchone()[0]
    db.close()
    return safe(count, total)


RESEARCH_SQL = """
WITH first_met AS (SELECT pid, min(start) AS first_day FROM medications
                   WHERE drug = 'metformin' GROUP BY pid)
SELECT count(*) FROM first_met f JOIN patients p USING (pid)
WHERE f.first_day >= p.adult_from
  AND f.pid IN (SELECT pid FROM conditions WHERE code = '44054006')
  AND EXISTS (SELECT 1 FROM observations o WHERE o.pid = f.pid AND o.code = '4548-4'
              AND o.value > 5.7 AND o.day > f.first_day)
"""


def research_question(db_path):
    db = duckdb.connect(str(db_path), read_only=True)
    count = db.execute(RESEARCH_SQL).fetchone()[0]
    total = db.execute("SELECT count(*) FROM patients").fetchone()[0]
    db.close()
    return safe(count, total)
