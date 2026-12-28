# Mini Clinical Data Platform

Dumroo Hackathon 2026, Problem 3. It turns four raw patient files into one clean, private dataset that answers counting questions.

**Research question:** how many patients aged 18 or over when they started metformin, with type 2 diabetes, had at least one HbA1c above 5.7% after their first metformin date?

**Answer: 66 patients.** The pipeline gives 66 with shifted dates and with the original dates, and a separate plain Python script that reads the raw files directly also gives 66.

## Run it

You need Python 3.10 or later and about 4 GB of free memory.

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt

python run.py run --data path/to/coherent-clinical-data-csv
```

That one command works on any folder with the same four files. It takes about 15 seconds on the hackathon data, then prints the row ledger, the rows affected by each rule and the answer.

| Goal | Command |
|---|---|
| Also check that the hackathon files are complete | `python run.py run --data <folder> --expected-rows expected_rows.json` |
| Ask another question | `python run.py query --drug metformin --lab 4548-4 ">" 6.5` |
| Run the bad input tests (no data needed) | `python run.py self-test` |
| Run all automated tests (no data needed) | `python -m pytest` |
| Read or rerun the notebook | `DATA_DIR=<folder> jupyter lab clinical_platform.ipynb` |

## What is in this folder

| File | Content |
|---|---|
| `clinical_platform.ipynb` | All the code, with explanations and results. This is the file to read. |
| `run.py` | Command line. It loads the notebook's definition cells, so there is no second copy of the code. |
| `DESIGN.md`, `DESIGN.pdf` | The one-page design note: choices, limits, what I left out, AI log. |
| `tests/` | Automated tests, all on invented patients. |
| `expected_rows.json` | Row counts given in the brief, used by the completeness check. |

A run writes these to `out/`:

| Output | Content |
|---|---|
| `research.duckdb` | The clean, private store: `patients`, `conditions`, `medications`, `observations`, `removed_rows` |
| `removed_rows.csv` | Every removed row: file, line number, reason, made-up patient ID |
| `rule_counts.csv`, `report.md` | Rows affected by each rule, blank fields, and proof that kept + removed = rows read |
| `query_history.jsonl` | Questions already asked, without any patient ID. The API needs it to block combined queries. |

The secret key behind the made-up IDs is created in `.private/` on the first run. Keep it to get the same IDs next time, and never share it.

## What the pipeline found in the data

| File | Rows read | Kept | Removed | Why |
|---|---|---|---|---|
| patients | 3,539 | 3,539 | 0 | |
| conditions | 35,874 | 35,874 | 0 | |
| medications | 371,210 | 371,117 | 93 | the same prescription recorded twice |
| observations | 1,480,409 | 1,477,000 | 3,409 | 1,265 repeats, 2,144 ECG signals or images |

Every record belongs to a known patient. The main surprises:

- **Two lab tests carry the wrong unit label.** 12,773 total protein values are labelled g/dL but are really g/L, and 12,773 globulin values are the other way round. Trusting the labels would leave values ten times too high or too low.
- **70 prescriptions stop before they start.** The start date is kept and the stop date is emptied.
- **6,666 HbA1c results are below 3.5%**, which is hardly possible in a living person. They are kept and flagged. They cannot affect a "> 5.7%" question.

Every rule and its reason is in sections 3 and 4 of the notebook.

## Query API

```python
from run import load_platform
cp = load_platform()
api = cp.QueryAPI("out")
api.count(cp.Question(diagnosis="44054006", drug="metformin")).message
```

The API returns a count or a refusal, never a record. It refuses counts under 10. It also refuses a count that differs from an earlier answer, or from the total number of patients, by 1 to 9 patients.

## If something stops

| Message | Meaning |
|---|---|
| `stops in the middle of row` | The file was cut off. Download it again, or add `--allow-incomplete` to continue with a warning on every answer. |
| `has no column` | The file does not have the expected layout. |
| `privacy check failed` | A real identifier reached an output. The outputs were deleted. |
| `another query is running` | Two queries ran at once, or one crashed. The message names the lock file to delete. |

## Data source

Coherent Data Set, MITRE, CC BY 4.0. All patients are synthetic. No data is included here.
