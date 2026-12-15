"""Export benchmark questions, published facts and case-level adjudication for this release."""

import argparse
import csv
import json
from pathlib import Path


def read(path):
    return json.loads(path.read_text())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("study", type=Path, help="Path to the source-name benchmark study")
    study = parser.parse_args().study
    source = study / "private"
    matched = source / "matched-astra-direct-v1"
    original = source / "full-eval-v1-bank"
    destination = Path(__file__).resolve().parent
    cases, key = read(original / "cases.json"), read(original / "publisher-key.json")
    assert len(cases) == len(key) == 60 and cases.keys() == key.keys()
    questions = {case: {**cases[case], **key[case]} for case in sorted(cases)}
    (destination / "questions.json").write_text(
        json.dumps(questions, ensure_ascii=False, indent=2) + "\n"
    )

    raw = read(matched / "grades/joined.json")
    audit = {
        item["id"]: item for item in read(matched / "grades/decision-audit.json")
    }
    prior = read(source / "full-eval-v1-grade-final/joined.json")
    frozen = {
        (row["case"], arm): row
        for old, arm in (("web", "sol_web"), ("assisted_web", "sol_hint"))
        for row in prior if row["arm"] == old
    }
    frozen.update({
        (row["case"], "sol_whiteboxx"): row
        for row in read(source / "whiteboxx-retest-v2-grades/joined.json")
    })
    fields = (
        "case", "arm", "factual", "citation", "supported", "audit_factual",
        "audit_citation", "audit_supported", "decision_outcome", "answer_status",
    )
    output = []
    for row in raw:
        case, arm = row["case"], row["arm"]
        if arm == "sol_whiteboxx_repaired":
            arm = "sol_whiteboxx"
        primary = frozen.get((case, arm), row)
        correction = audit.get(row["id"])
        if correction:
            assert row["decision_outcome"] == correction["from"]
        status = "answered"
        if arm in {"hosted_web", "parallel", "parallel_lake"}:
            status = read(matched / case / f"{arm}.answer.json")["state"]
        output.append((
            case, arm, int(primary["correct"]), primary["citation"],
            int(primary["supported"]), int(row["correct"]), row["citation"],
            int(row["supported"]), correction["to"] if correction else row["decision_outcome"],
            status,
        ))
    assert len(output) == 360 and len({row[:2] for row in output}) == 360
    with (destination / "scores.csv").open("w", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(fields)
        writer.writerows(sorted(output))

    original_runs = source / "full-eval-v1-runs"
    hints = {}
    for case in cases:
        request = read(original_runs / f"{case}-assisted_web.json")["calls"][0]["request"]
        prompt = request["input"][0]["content"][0]["text"]
        hints[case] = prompt.removeprefix(cases[case]["question"]).strip()
        assert hints[case].startswith("Use ")
    (destination / "source-hints.json").write_text(json.dumps(hints, ensure_ascii=False, indent=2) + "\n")
    original_request = read(original_runs / "acs-01-web.json")["calls"][0]["request"]
    web_settings = {name: value for name, value in original_request.items() if name != "input"}
    sample_case = "eia-04"
    arm_settings = {}
    for arm in ("parallel", "parallel_lake"):
        request = read(matched / sample_case / f"{arm}.answer.json")["calls"][0]["request"]
        arm_settings[arm] = {name: value for name, value in request.items() if name != "input"}
    sol_lake = read(source / "whiteboxx-retest-v2-runs/acs-01-whiteboxx.json")["calls"][0]["request"]
    lake = {name: value for name, value in sol_lake.items() if name != "input"}
    payload = {"sol_web": web_settings, "astra_web": {**web_settings, "model": "gpt-6.3-astra"},
               "sol_whiteboxx": lake, **arm_settings}
    (destination / "request-settings.json").write_text(json.dumps(payload, indent=2) + "\n")

    other = source / "astra63-full-scored-bank"
    other_run = source / "astra63-full-scored-v1"
    new_cases, new_key = read(other / "cases.json"), read(other / "publisher-key.json")
    assert len(new_cases) == 60 and new_cases.keys() == new_key.keys()
    additional = {case: {**new_cases[case], **new_key[case]} for case in sorted(new_cases)}
    (destination / "second-bank-questions.json").write_text(
        json.dumps(additional, ensure_ascii=False, indent=2) + "\n"
    )
    rows = read(other_run / "grading/joined.json")
    assert len(rows) == 180
    with (destination / "second-bank-scores.csv").open("w", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(("case", "arm", "factual", "citation", "supported"))
        writer.writerows(sorted(
            (row["case"], row["arm"], int(row["correct"]), row["citation"], int(row["supported"]))
            for row in rows
        ))
    second_settings = {}
    sample = next(iter(new_cases))
    for arm in ("hosted_web", "parallel", "parallel_lake"):
        request = read(other_run / f"{sample}-{arm}.answer.json")["calls"][0]["request"]
        second_settings[arm] = {name: value for name, value in request.items() if name != "input"}
    (destination / "second-bank-settings.json").write_text(json.dumps(second_settings, indent=2) + "\n")


if __name__ == "__main__":
    main()
