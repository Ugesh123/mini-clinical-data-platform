# Mini Clinical Data Platform

Turns four raw patient CSV files into one clean, private DuckDB file that can only be queried as counts.

## Setup
    pip install -r requirements.txt

## Run
    python run.py --data path/to/coherent-clinical-data-csv

This writes `output/clean.duckdb`, `output/report.json` (rows removed and changed, with reasons)
and `output/rejected_rows.csv` (table, line number, reason), then prints the research answer.

## Query API
    python serve.py
    http://127.0.0.1:8000/research-question
    http://127.0.0.1:8000/count?diagnosis=44054006&drug=metformin
    http://127.0.0.1:8000/count?lab=4548-4&op=gt&value=5.7

## Checks
    python demo.py                 # bad input tests on made-up data
    python tests.py                # date shift keeps age 18+ for every birth date
    python verify.py --data <folder>   # answers the question straight from the raw files

## Result on the given data
66 patients. The pipeline and `verify.py` agree.

The data is not included. `.secret_key` is created on the first run; do not commit or share it.
