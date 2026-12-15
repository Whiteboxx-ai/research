"""Grade anonymous retained Sol, repaired Whiteboxx, and new Astra answers."""

import copy
import json
import random
import secrets
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from unittest.mock import patch

import score_full_eval as grader
from benchmark import token_count
from full_evaluation import CASES, KEY, RUNS, openai_key, read
from grade_whiteboxx_retest import entry
from matched_astra import ARMS, OUT, MatchedLedger, freeze
from run_checkpoint import save
from whiteboxx_retest_launcher import RETEST_RUNS

FOLDER = OUT / "grades"
FAILURES = [
    "none",
    "wrong_claim_asserted",
    "wrong_claim_caveated",
    "false_unavailable",
    "missing_or_partial",
    "justified_limit",
]
ADDITION = (
    "\nAlso label the decision-facing outcome. For an incorrect or partially correct answer, "
    "use wrong_claim_asserted if it presents a material wrong value or fact as established "
    "without a material caveat, or wrong_claim_caveated if it offers a wrong value while "
    "warning that it is unverified. Use false_unavailable if it states the publisher or "
    "evidence cannot support a published answer, distinct from saying the agent could not "
    "find or verify the answer. Otherwise use missing_or_partial. If several occur, select "
    "the first applicable outcome in that order. Use justified_limit only for a correct "
    "answer to an answerable=false question, otherwise use none for a correct answer. "
    "Assess language visible to the reader, not any presumed internal confidence. Keep "
    "the original factual and citation rubric unchanged."
)


def inputs(order):
    references, questions = read(KEY), read(CASES)
    items, mapping = [], {}
    for case in order:
        paths = {
            "sol_web": RUNS / f"{case}-web.json",
            "sol_hint": RUNS / f"{case}-assisted_web.json",
            "sol_whiteboxx_repaired": RETEST_RUNS / f"{case}-whiteboxx.json",
            **{arm: OUT / case / f"{arm}.answer.json" for arm in ARMS},
        }
        for arm, path in paths.items():
            opaque = secrets.token_hex(10)
            items.append(
                entry(opaque, questions[case]["question"], references[case], read(path))
            )
            mapping[opaque] = {"case": case, "arm": arm}
    random.SystemRandom().shuffle(items)
    batches = []
    batch = []
    for item in items:
        if batch and (
            len(batch) == 12 or token_count(json.dumps([*batch, item])) > 16_000
        ):
            batches.append(batch)
            batch = []
        batch.append(item)
    if batch:
        batches.append(batch)
    return {"batches": batches, "mapping": mapping}


def main():
    order = freeze()["order"]
    FOLDER.mkdir(mode=0o700, exist_ok=True)
    path = FOLDER / "packet.json"
    if not path.exists():
        save(path, inputs(order))
    packet = read(path)
    schema = copy.deepcopy(grader.SCHEMA)
    row_schema = schema["properties"]["grades"]["items"]
    row_schema["properties"]["decision_outcome"] = {"type": "string", "enum": FAILURES}
    row_schema["required"].append("decision_outcome")
    key = openai_key()
    output = []
    budget = Decimal(40) - MatchedLedger().spent["model"]
    batches = packet["batches"]
    paths = [FOLDER / f"{i:03}.json" for i in range(len(batches))]
    finished = {}
    for path in paths:
        if path.exists():
            result = read(path)
            if result["state"] != "settled":
                raise RuntimeError(f"Unreconciled grader call: {path.name}")
            finished[path] = result
    spend = sum((Decimal(row["usd"]) for row in finished.values()), Decimal(0))
    pending = [
        (path, batch)
        for path, batch in zip(paths, batches, strict=True)
        if path not in finished
    ]

    def grade(path, batch):
        grader.send(batch, path, key)
        result = read(path)
        assert result["state"] == "settled"
        return result

    with (
        patch.object(grader, "SCHEMA", schema),
        patch.object(grader, "INSTRUCTIONS", grader.INSTRUCTIONS + ADDITION),
        ThreadPoolExecutor(max_workers=3) as pool,
    ):
        for start in range(0, len(pending), 3):
            wave = pending[start : start + 3]
            if spend + Decimal(".34") * len(wave) > budget:
                raise RuntimeError(
                    "Grading would exceed the combined $40 OpenAI ceiling"
                )
            futures = [(path, pool.submit(grade, path, batch)) for path, batch in wave]
            for path, future in futures:
                result = future.result()
                finished[path] = result
                spend += Decimal(result["usd"])
            print("Blind grading batches", len(finished), "/", len(paths), flush=True)

    for result in finished.values():
        output.extend(
            {
                **grade_row,
                **packet["mapping"][grade_row["id"]],
                "supported": grade_row["correct"] and grade_row["citation"] >= 2,
            }
            for grade_row in result["grades"]
        )
    assert len(output) == 360 and len({(x["arm"], x["case"]) for x in output}) == 360
    save(FOLDER / "joined.json", output)
    summary = {
        arm: dict(
            Counter(
                tag
                for row in output
                if row["arm"] == arm
                for tag in [
                    row["decision_outcome"],
                    f"correct={row['correct']}",
                    f"supported={row['supported']}",
                ]
            )
        )
        for arm in {row["arm"] for row in output}
    }
    save(FOLDER / "summary.json", {"spend_usd": str(spend), "arms": summary})
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
