"""Recompute each aggregate and paired win/loss count from the release tables."""

import csv
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def scores(filename):
    with (ROOT / filename).open() as handle:
        return {(row["arm"], row["case"]): row for row in csv.DictReader(handle)}


def totals(rows, arm):
    return tuple(sum(int(row[field]) for (label, _), row in rows.items() if label == arm)
                 for field in ("factual", "supported"))


def pairs(rows, left, right, field):
    return Counter(int(row[field]) - int(rows[left, case][field])
                   for (arm, case), row in rows.items() if arm == right)


def main():
    cases = json.loads((ROOT / "questions.json").read_text())
    rows = scores("scores.csv")
    assert len(cases) == 60 and len(rows) == 360
    assert sorted(Counter(row["source"] for row in cases.values()).values()) == [10] * 6
    assert sorted(Counter(row["type"] for row in cases.values()).values()) == [12] * 5
    assert sum(row["answerable"] for row in cases.values()) == 48
    expected = {
        "sol_web": (32, 29), "sol_hint": (32, 32), "sol_whiteboxx": (47, 46),
        "hosted_web": (28, 25), "parallel": (40, 39), "parallel_lake": (60, 60),
    }
    for arm, values in expected.items():
        assert totals(rows, arm) == values
        print(arm, values)
    for left, right, expected_pair in [
        ("sol_web", "sol_hint", (5, 2)),
        ("sol_web", "hosted_web", (2, 6)),
        ("sol_hint", "sol_whiteboxx", (22, 8)),
        ("hosted_web", "parallel", (16, 2)),
        ("parallel", "parallel_lake", (21, 0)),
    ]:
        counts = pairs(rows, left, right, "supported")
        assert (counts[1], counts[-1]) == expected_pair
    assert sum(row["answer_status"] == "harness_failure" for row in rows.values()) == 1
    bank = scores("second-bank-scores.csv")
    assert len(bank) == 180
    assert [totals(bank, arm) for arm in ("hosted_web", "parallel", "parallel_lake")] == [
        (25, 21), (18, 15), (53, 53)
    ]
    settings = json.loads((ROOT / "request-settings.json").read_text())
    assert {**settings["astra_web"], "model": "gpt-6.2-sol"} == settings["sol_web"]
    print("Both banks, paired outcomes, and hosted request settings verified.")


if __name__ == "__main__":
    main()
