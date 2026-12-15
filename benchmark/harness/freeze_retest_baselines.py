"""Hash the established evaluation artifacts without copying or revising any receipt."""

from full_evaluation import BANK, CASES, KEY, LOCK, ROOT, RUNS, digest, read
from run_checkpoint import save

FREEZE = BANK / "whiteboxx-retest-baselines.json"


def collect_pins():
    original = read(LOCK)
    assert original["key_sha256"] == digest(KEY)
    assert digest(CASES) == original["files"][str(CASES.relative_to(ROOT.parent))]
    finals = RUNS.parent / "full-eval-v1-grade-final"
    joined = finals / "joined.json"
    arms = ("web", "assisted_web", "whiteboxx")
    assert len(original["order"]) == len(set(original["order"])) == 60
    expected = {(case, arm) for case in original["order"] for arm in arms}
    scores = read(joined)
    assert len(scores) == len(expected)
    assert {(row["case"], row["arm"]) for row in scores} == expected
    receipts = [RUNS / f"{case}-{arm}.json" for case, arm in sorted(expected)]
    for path in receipts:
        row = read(path)
        assert row["state"] == "answered" and row["answer"] and "usd" in row
        assert all(c["state"] in {"settled", "not_sent"} for c in row["calls"])
    files = (
        CASES,
        KEY,
        LOCK,
        joined,
        RUNS.parent / "full-eval-v1-final-results.json",
        *receipts,
    )
    return {str(path.relative_to(ROOT)): digest(path) for path in files}


def verify(pins):
    for name, expected in pins.items():
        path = ROOT / name
        if not path.is_file() or digest(path) != expected:
            raise ValueError(f"Frozen original changed: {name}")


def main():
    if FREEZE.exists():
        pins = read(FREEZE)
        verify(pins)
    else:
        pins = collect_pins()
        save(FREEZE, pins)
    print(
        f"Verified {len(pins)} frozen files, including 120 web and 60 original Whiteboxx receipts."
    )


if __name__ == "__main__":
    main()
