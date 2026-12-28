"""Command line for the Mini Clinical Data Platform.

    python run.py run --data path/to/csv/folder
    python run.py query --drug metformin --diagnosis 44054006
    python run.py self-test

The code itself lives in clinical_platform.ipynb. This file loads the cells tagged "lib" as a module.
"""
import argparse
import json
import sys
import types
from pathlib import Path

NOTEBOOK = Path(__file__).with_name("clinical_platform.ipynb")


def load_platform():
    """Turn the notebook's definition cells into an importable module."""
    module = types.ModuleType("clinical_platform")
    sys.modules[module.__name__] = module
    for number, cell in enumerate(json.loads(NOTEBOOK.read_text(encoding="utf-8"))["cells"]):
        if "lib" in cell["metadata"].get("tags", []):
            source = "".join(cell["source"])
            exec(compile(source, f"{NOTEBOOK.name}, cell {number}", "exec"), module.__dict__)
    return module


def run(platform, args):
    expected = json.loads(Path(args.expected_rows).read_text()) if args.expected_rows else None
    result = platform.run_pipeline(args.data, args.out, args.key_file, not args.no_date_shift,
                                   args.allow_incomplete, expected)
    print(result.ledger.to_string(index=False), "\n")
    print(result.rules.drop(columns="what it does").to_string(index=False), "\n")
    print(f"Privacy scan: {result.texts_checked:,} output texts checked, no real identifier found.")
    api = platform.QueryAPI(args.out)
    print(f"Research question: {api.count(platform.RESEARCH_QUESTION).message}")
    api.close()
    print(f"Outputs in {Path(args.out).resolve()}")


def query(platform, args):
    lab = None
    if args.lab:
        code, op, value = args.lab
        lab = platform.Lab(code, op, float(value), args.after_first_drug)
    api = platform.QueryAPI(args.out)
    print(api.count(platform.Question(args.diagnosis, args.drug, lab, args.min_age)).message)
    api.close()


def self_test(platform, args):
    table = platform.run_bad_input_tests()
    print(table.to_string(index=False))
    if (table["result"] != "PASS").any():
        raise RuntimeError("a bad input test failed")


def parse_args():
    parser = argparse.ArgumentParser(description="Mini Clinical Data Platform")
    commands = parser.add_subparsers(dest="command", required=True)

    p = commands.add_parser("run", help="build the private dataset and answer the research question")
    p.add_argument("--data", required=True, help="folder with the four CSV files")
    p.add_argument("--out", default="out")
    p.add_argument("--key-file", default=".private/pseudonym.key", help="secret key, created if missing")
    p.add_argument("--expected-rows", help="JSON file with the expected number of rows per table")
    p.add_argument("--allow-incomplete", action="store_true", help="continue with a cut-off file, answers carry a warning")
    p.add_argument("--no-date-shift", action="store_true", help="keep original dates (for checking only)")
    p.set_defaults(action=run)

    p = commands.add_parser("query", help="count patients")
    p.add_argument("--out", default="out")
    p.add_argument("--diagnosis", help="SNOMED code")
    p.add_argument("--drug", help="generic name")
    p.add_argument("--lab", nargs=3, metavar=("LOINC", "OP", "VALUE"), help="for example: --lab 4548-4 '>' 5.7")
    p.add_argument("--after-first-drug", action="store_true", help="only lab tests after the first dose")
    p.add_argument("--min-age", type=int, help="minimum age at the first dose")
    p.set_defaults(action=query)

    commands.add_parser("self-test", help="run the bad input tests").set_defaults(action=self_test)
    return parser.parse_args()


if __name__ == "__main__":
    arguments = parse_args()
    try:
        arguments.action(load_platform(), arguments)
    except (RuntimeError, ValueError, OSError) as error:
        sys.exit(f"Stopped: {error}")
