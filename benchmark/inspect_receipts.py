"""Inspect one scored question or verify offline archive coverage."""

import argparse
import csv
import gzip
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BANKS = {
    "primary": ("questions.json", "scores.csv"),
    "second-bank": ("second-bank-questions.json", "second-bank-scores.csv"),
}
ARM_ALIASES = {"sol_whiteboxx_repaired": "sol_whiteboxx"}


def load_bank(bank):
    questions_file, scores_file = BANKS[bank]
    questions = json.loads((ROOT / questions_file).read_text())
    with (ROOT / scores_file).open() as source:
        scores = {(row["case"], ARM_ALIASES.get(row["arm"], row["arm"])): row
                  for row in csv.DictReader(source)}
    receipts = {}
    for archive in sorted((ROOT / "receipts" / bank).glob("*.jsonl.gz")):
        with gzip.open(archive, "rt", encoding="utf-8") as source:
            for line in source:
                receipt = json.loads(line)
                slot = receipt["case"], receipt["setup"]
                if slot in receipts or slot[0] not in questions:
                    raise ValueError(f"Unexpected receipt {slot}")
                if not isinstance(receipt["calls"], list) or not isinstance(receipt["answer"], str):
                    raise ValueError(f"Invalid receipt {slot}")
                receipts[slot] = receipt
    if set(receipts) != set(scores):
        raise ValueError(f"Receipt slots differ from published score slots for {bank}")
    return questions, scores, receipts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", nargs="?")
    parser.add_argument("--bank", choices=BANKS, default="primary")
    parser.add_argument("--setup")
    parser.add_argument("--trace", action="store_true")
    args = parser.parse_args()
    if args.case is None:
        for bank in BANKS:
            questions, _, receipts = load_bank(bank)
            print(f"{bank}: {len(questions)} questions and {len(receipts)} scored receipts")
        return
    questions, scores, receipts = load_bank(args.bank)
    if args.case not in questions:
        parser.error(f"Unknown question {args.case!r}")
    selected = {
        setup: {"score": scores[case, setup], "receipt": receipt if args.trace else
                {key: receipt[key] for key in ("answer", "state", "elapsed_seconds", "usd")}}
        for (case, setup), receipt in receipts.items()
        if case == args.case and (args.setup is None or args.setup == setup)
    }
    if not selected:
        parser.error(f"Unknown setup {args.setup!r}")
    print(json.dumps({"question_and_key": questions[args.case], "setups": selected},
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
