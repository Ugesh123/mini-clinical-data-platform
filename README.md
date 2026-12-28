# Mini Clinical Data Platform

Four raw patient CSV files go in. One clean, private database comes out, and it only answers with counts.

Built for Dumroo Hackathon 2026, Problem 3. All patient data is synthetic.

## The answer

> How many patients aged 18 or over when they started metformin, with type 2 diabetes,
> had at least one HbA1c above 5.7% after their first metformin date?

**66**, confirmed by a second script that reads the raw files directly.

## How it works

    4 CSV files -> clean -> hide identity -> DuckDB -> count-only API

## Quick start

    pip install -r requirements.txt
    python run.py --data path/to/coherent-clinical-data-csv

This creates the `output` folder:

| File | What is inside |
|---|---|
| `clean.duckdb` | Cleaned, de-identified data |
| `report.json` | Rows removed and changed, with reasons |
| `rejected_rows.csv` | Table, line number and reason for each removed row |

## Query API

    python serve.py

| Try this | It returns |
|---|---|
| `http://127.0.0.1:8000/research-question` | The research answer |
| `http://127.0.0.1:8000/count?diagnosis=44054006&drug=metformin` | Patients with both |
| `http://127.0.0.1:8000/count?lab=4548-4&op=gt&value=5.7` | Patients by lab value |

## Privacy

- Names, addresses and ID numbers are never stored.
- Patient IDs become keyed hashes that match across all four files.
- Each patient's dates move by one fixed shift, and age 18+ stays the same.
- Counts under 10 are refused, including when fewer than 10 patients are left outside the group.
- Free-text descriptions of diagnoses and labs are not stored.
- A leak check searches the database text for raw names, addresses and ID numbers,
  and deletes the file if it finds one. It is a safety net, not a proof.

## Checks

    python demo.py                      # bad inputs on made-up data
    python tests.py                     # date shift keeps age 18+ for every birth date
    python verify.py --data <folder>    # second answer from the raw files

## Project layout

    pipeline/build.py       load and clean
    pipeline/privacy.py     new IDs and date shift
    pipeline/query.py       count-only queries
    pipeline/leakcheck.py   privacy test
    run.py  serve.py  demo.py  tests.py  verify.py

Design choices, limits and the AI log are in [DESIGN.md](DESIGN.md).

The data is not included. `.secret_key` is created on the first run; do not commit or share it.
