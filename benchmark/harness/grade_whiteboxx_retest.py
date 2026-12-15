"""Apply the original blind rubric to the new Whiteboxx answers only."""

import random
import re
import secrets
from collections import Counter
from decimal import Decimal

from full_evaluation import CASES, KEY, RUNS, openai_key, read, risks
from run_checkpoint import save
from score_full_eval import cite, send
from whiteboxx_retest_launcher import RETEST_RUNS, freeze_retest, verify_baselines


def entry(opaque, question, reference, capture):
    answer = capture["answer"]
    citations = cite(capture, answer)
    for call in capture["calls"]:
        for row in (call.get("normalized") or {}).get("records", []):
            citation = row.get("citation")
            if citation and citation in answer and row.get("publisher_reference"):
                for note in citations:
                    if note.get("citation") == citation:
                        note["publisher_reference"] = row["publisher_reference"]
    return {
        "id": opaque,
        "question": question,
        "reference": reference,
        "answer": re.sub(
            r"\bWhiteboxx\b", "research system", answer, flags=re.IGNORECASE
        ),
        "citations": citations,
    }


def summary(new, original):
    results = {}
    pairs = {}
    for arm in ("web", "assisted_web", "whiteboxx"):
        subset = {row["case"]: row for row in original if row["arm"] == arm}
        pairs[arm] = {}
        for metric in ("correct", "supported"):
            moves = Counter(
                int(row[metric]) - int(subset[row["case"]][metric]) for row in new
            )
            pairs[arm][metric] = {
                "wins": moves[1],
                "losses": moves[-1],
                "ties": moves[0],
            }
        results[arm] = {
            metric: sum(row[metric] for row in subset.values())
            for metric in ("correct", "supported")
        }
    return {
        "original_arms": results,
        "retested_whiteboxx": {
            "total": len(new),
            **{
                metric: sum(row[metric] for row in new)
                for metric in ("correct", "supported")
            },
            "citations": dict(Counter(row["citation"] for row in new)),
            "false_refusals": sum(row["false_refusal"] for row in new),
        },
        "paired_new_whiteboxx_vs_original": pairs,
    }


def main():
    verify_baselines()
    order = freeze_retest()["order"]
    references, cases = read(KEY), read(CASES)
    folder = RETEST_RUNS.parent / "whiteboxx-retest-v2-grades"
    folder.mkdir(mode=0o700, exist_ok=True)
    packet_path = folder / "packets.json"
    if packet_path.exists():
        packet = read(packet_path)
    else:
        mapping, entries = {}, []
        for case_id in order:
            path = RETEST_RUNS / f"{case_id}-whiteboxx.json"
            if risks(path):
                raise RuntimeError(f"Unresolved first-attempt receipt: {path.name}")
            capture = read(path)
            opaque = secrets.token_hex(10)
            entries.append(
                entry(opaque, cases[case_id]["question"], references[case_id], capture)
            )
            mapping[opaque] = case_id
        random.SystemRandom().shuffle(entries)
        packet = {
            "mapping": mapping,
            "batches": [entries[i : i + 6] for i in range(0, len(entries), 6)],
        }
        packet_path.touch(exist_ok=False)
        save(packet_path, packet)
    key = openai_key()
    rows, cost = [], Decimal(0)
    for i, batch in enumerate(packet["batches"]):
        target = folder / f"{i:03}.json"
        if not target.exists():
            send(batch, target, key)
        graded = read(target)
        if graded["state"] != "settled":
            raise RuntimeError("Reconcile the original grader request before resuming")
        cost += Decimal(graded["usd"])
        rows.extend(
            {
                **row,
                "case": packet["mapping"][row["id"]],
                "supported": row["correct"] and row["citation"] >= 2,
            }
            for row in graded["grades"]
        )
    assert len(rows) == 60 and {row["case"] for row in rows} == set(order)
    original = read(RUNS.parent / "full-eval-v1-grade-final/joined.json")
    result = {**summary(rows, original), "grading_usd": str(cost)}
    save(folder / "joined.json", rows)
    save(folder / "results.json", result)
    print(result)


if __name__ == "__main__":
    main()
