"""Run with: python -m pytest. All data here is invented, the real files are not needed."""
import csv
import re
import sys
from pathlib import Path

import duckdb
import pytest

sys.path.insert(0, str(Path(__file__).parents[1]))
from run import load_platform

cp = load_platform()


@pytest.fixture
def hostile(tmp_path):
    cp.write_hostile_folder(tmp_path / "data")
    return tmp_path


def build(folder, out="out", **options):
    return cp.run_pipeline(folder / "data", folder / out, key_file=folder / "key", **options)


def read(folder, sql, out="out"):
    with duckdb.connect(str(folder / out / "research.duckdb"), read_only=True) as con:
        return con.execute(sql).fetchall()


def edit(folder, table, change):
    """Apply change(rows) to one CSV of the hostile folder."""
    path = folder / "data" / f"{table}.csv"
    with open(path, newline="") as handle:
        rows = list(csv.reader(handle))
    change(rows)
    with open(path, "w", newline="") as handle:
        csv.writer(handle, lineterminator="\n").writerows(rows)


def test_every_bad_input_gets_the_expected_response():
    table = cp.run_bad_input_tests()
    assert (table["result"] == "PASS").all(), table.to_string()


@pytest.mark.parametrize("description, expected", [
    ("24 HR Metformin hydrochloride 500 MG Extended Release Oral Tablet", "metformin"),
    ("1 ML medroxyPROGESTERone acetate 150 MG/ML Injection", "medroxyprogesterone"),
    ("NDA020503 200 ACTUAT Albuterol 0.09 MG/ACTUAT Metered Dose Inhaler", "albuterol"),
    ("Acetaminophen/Hydrocodone", "acetaminophen + hydrocodone"),
    ("sacubitril 97 MG / valsartan 103 MG Oral Tablet", "sacubitril + valsartan"),
    ("ferrous sulfate 325 MG Oral Tablet", "ferrous sulfate"),
    ("Yaz 28 Day Pack", "drospirenone + ethinyl estradiol"),
    ("Vitamin B 12 5 MG/ML Injectable Solution", "cyanocobalamin"),
    ("24hr nicotine transdermal patch", "nicotine"),
    ("Penicillin G 375 MG/ML Injectable Solution", "penicillin g"),
])
def test_generic_names(description, expected):
    assert cp.generic_name(description) == expected


def test_date_shift_keeps_answer_and_intervals(hostile):
    build(hostile, "shifted")
    build(hostile, "original", shift_dates=False)
    answers = []
    for out in ("shifted", "original"):
        api = cp.QueryAPI(hostile / out)
        answers.append(api.count(cp.RESEARCH_QUESTION).count)
        api.close()
    assert answers == [cp.HOSTILE_ANSWER] * 2
    gaps = "SELECT patient_id, max(start_date) - min(start_date) FROM medications GROUP BY 1 ORDER BY 1"
    assert read(hostile, gaps, "shifted") == read(hostile, gaps, "original")
    births = "SELECT patient_id, birth_date FROM patients ORDER BY 1"
    assert all(a != b for a, b in zip(read(hostile, births, "shifted"), read(hostile, births, "original")))


def test_ids_are_stable_with_one_key_and_change_with_another(hostile):
    ids = "SELECT patient_id FROM patients ORDER BY 1"
    build(hostile, "a"); build(hostile, "b")
    assert read(hostile, ids, "a") == read(hostile, ids, "b")
    cp.run_pipeline(hostile / "data", hostile / "c", key_file=hostile / "other_key")
    assert not set(read(hostile, ids, "a")) & set(read(hostile, ids, "c"))


def test_no_identifier_in_any_output_byte(hostile):
    build(hostile)
    for path in (hostile / "out").iterdir():
        content = path.read_bytes()
        for secret in (b"Inventedfirst", b"Inventedlast", b"Imaginary Lane", b"000-00-0", b"T0000001"):
            assert secret not in content, path.name


def test_leak_scan_deletes_outputs(hostile):
    def leak(rows):
        rows[1][rows[0].index("DESCRIPTION")] = "Diabetes of Inventedlast7"
    edit(hostile, "conditions", leak)
    # The word now also appears in a description, so an ID number is used to prove the scan bites.
    edit(hostile, "conditions", lambda rows: rows[1].__setitem__(rows[0].index("CODE"), "000-00-0007"))
    with pytest.raises(RuntimeError, match="privacy check failed"):
        build(hostile)
    assert not (hostile / "out" / "research.duckdb").exists()


def test_missing_expected_rows_stop_the_run(hostile):
    with pytest.raises(cp.IncompleteFileError, match="expected 41"):
        build(hostile, expected_rows={"patients": 41})


def test_unit_labels_that_contradict_the_value(hostile):
    def add(rows):
        base = rows[1]
        for code, value, unit in (("2885-2", "70", "g/dL"), ("2885-2", "7.1", "g/dL"), ("10834-0", "2.7", "g/L")):
            rows.insert(1, [base[0], base[1], base[2], code, "test", value, unit, "numeric"])
    edit(hostile, "observations", add)
    build(hostile)
    rows = read(hostile, "SELECT code, value, unit FROM observations WHERE code IN ('2885-2', '10834-0') ORDER BY 1, 2")
    assert rows == [("10834-0", 2.7, "g/dL"), ("2885-2", 7.0, "g/dL"), ("2885-2", 7.1, "g/dL")]


def test_ages_stop_at_90_and_old_birth_dates_disappear(hostile):
    edit(hostile, "patients", lambda rows: rows[1].__setitem__(1, "1915-01-01"))
    build(hostile)
    assert read(hostile, "SELECT count(*) FROM patients WHERE birth_date IS NULL") == [(1,)]
    assert read(hostile, "SELECT max(age_at_start) FROM medications") == [(90,)]


def test_api_rejects_malformed_questions(hostile):
    build(hostile)
    api = cp.QueryAPI(hostile / "out")
    for bad in (cp.Question(), cp.Question(lab=cp.Lab(cp.HBA1C, "> 0 OR", 1)),
                cp.Question(diagnosis="1", min_age_at_first_drug=18),
                cp.Question(drug="metformin", min_age_at_first_drug=95)):
        with pytest.raises(ValueError):
            api.count(bad)
    api.close()


def test_history_survives_a_restart_and_contains_no_ids(hostile):
    build(hostile)
    first = cp.QueryAPI(hostile / "out")
    assert first.count(cp.Question(drug="metformin")).count == 30
    first.close()
    second = cp.QueryAPI(hostile / "out")
    assert second.count(cp.Question(drug="metformin", diagnosis=cp.TYPE_2_DIABETES)).refused
    assert second.count(cp.Question(drug="metformin")).count == 30
    second.close()
    assert not re.search(r"P-[0-9a-f]{16}", (hostile / "out" / "query_history.jsonl").read_text())


def test_raw_file_check_agrees_on_clean_rows(hostile):
    """The plain Python check has no cleaning, so it gets a copy with the planted bad rows taken out."""
    build(hostile)
    bad = {line for _, line in read(hostile, "SELECT file, line_in_file FROM removed_rows")}
    def clean(rows):
        rows[:] = [r for n, r in enumerate(rows, 1) if n not in bad]
        for r in rows:
            if r[6] == "mmol/mol":
                r[5], r[6] = "8.0", "%"
    edit(hostile, "observations", clean)
    assert cp.answer_from_raw_files(hostile / "data") == cp.HOSTILE_ANSWER
