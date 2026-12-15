"""Grade all three Astra arms against the frozen independent publisher key."""

import json
import random
import secrets
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from statistics import median

from astra63_full_study import ARMS, BANK, DEVELOPMENT, OUTPUT, freeze
from full_evaluation import ROOT, openai_key, read, risks
from grade_whiteboxx_retest import entry
from report_full_eval import PUBLISHERS, TYPES, table
from run_checkpoint import save
from score_full_eval import send

ARM_LABELS = {
    "hosted_web": "Astra + hosted web",
    "parallel": "Astra + Parallel",
    "parallel_lake": "Astra + Parallel + Whiteboxx",
}


def grading_inputs(folder, order, questions, references):
    packet = folder / "packet.json"
    if packet.exists():
        return read(packet)
    mapping, items = {}, []
    for case in order:
        for arm in ARMS:
            path = OUTPUT / f"{case}-{arm}.answer.json"
            if risks(path):
                raise RuntimeError(f"Original receipt unresolved: {path.name}")
            opaque = secrets.token_hex(10)
            items.append(
                entry(opaque, questions[case]["question"], references[case], read(path))
            )
            mapping[opaque] = {"case": case, "arm": arm}
    random.SystemRandom().shuffle(items)
    batches = [items[start : start + 6] for start in range(0, len(items), 6)]
    material = {"batches": batches, "mapping": mapping}
    packet.touch(exist_ok=False)
    save(packet, material)
    return material


def settle_grades(folder, packet):
    key = openai_key()
    paths = [folder / f"{i:02}.json" for i in range(len(packet["batches"]))]
    for path in paths:
        if path.exists() and read(path)["state"] != "settled":
            raise RuntimeError(f"Unresolved grading receipt: {path.name}")
    spent = sum((Decimal(read(p)["usd"]) for p in paths if p.exists()), Decimal(0))

    def one(path, batch):
        if not path.exists():
            send(batch, path, key)
        return read(path)

    pending = [
        (p, b) for p, b in zip(paths, packet["batches"], strict=True) if not p.exists()
    ]
    with ThreadPoolExecutor(max_workers=3) as pool:
        for offset in range(0, len(pending), 3):
            wave = pending[offset : offset + 3]
            if spent + Decimal(".34") * len(wave) > Decimal(4):
                raise RuntimeError("Blind grading would exceed its $4 allowance")
            for result in [pool.submit(one, *item) for item in wave]:
                bill = result.result()
                if bill["state"] != "settled":
                    raise RuntimeError("Blind grade became unresolved")
                spent += Decimal(bill["usd"])
            print(
                "Blind grading batches settled:",
                min(offset + 3, len(pending)),
                "of",
                len(pending),
                flush=True,
            )
    rows = [
        {
            **row,
            **packet["mapping"][row["id"]],
            "supported": row["correct"] and row["citation"] >= 2,
        }
        for path in paths
        for row in read(path)["grades"]
    ]
    assert len(rows) == 180 and len({(row["case"], row["arm"]) for row in rows}) == 180
    return rows, spent


def summarize(rows, questions, references, grade_cost):
    all_stats = {}
    for arm in ARMS:
        scores = {row["case"]: row for row in rows if row["arm"] == arm}
        receipts = {case: read(OUTPUT / f"{case}-{arm}.answer.json") for case in scores}
        calls = [c for r in receipts.values() for c in r["calls"]]
        all_stats[arm] = {
            "answered": sum(r["state"] == "answered" for r in receipts.values()),
            "correct": sum(r["correct"] for r in scores.values()),
            "supported": sum(r["supported"] for r in scores.values()),
            "citations": dict(Counter(r["citation"] for r in scores.values())),
            "false_refusals": sum(r["false_refusal"] for r in scores.values()),
            "correct_limits": sum(
                r["correct"] and not references[case]["answerable"]
                for case, r in scores.items()
            ),
            "median_seconds": median(r["elapsed_seconds"] for r in receipts.values()),
            "input_tokens": sum(c.get("input_tokens", 0) for c in calls),
            "output_tokens": sum(c.get("output_tokens", 0) for c in calls),
            "usd": {
                kind: str(
                    sum(Decimal(c.get("usd", "0")) for c in calls if c["kind"] == kind)
                )
                for kind in ("model", "parallel", "lake")
            },
            "lake_returned_rows": sum(
                any((c.get("normalized") or {}).get("records") for c in r["calls"])
                for r in receipts.values()
            ),
            "parallel_used": sum(
                any(c["kind"] == "parallel" for c in r["calls"])
                for r in receipts.values()
            ),
        }
        for dimension, group in (
            ("publisher", lambda case: questions[case]["source"]),
            ("type", lambda case: references[case]["type"]),
        ):
            all_stats[arm][dimension] = {
                name: {
                    "correct": sum(r["correct"] for r in own),
                    "supported": sum(r["supported"] for r in own),
                }
                for name in sorted({group(case) for case in scores})
                if (own := [r for case, r in scores.items() if group(case) == name])
            }
    pairs = {}
    for a, b in (
        ("hosted_web", "parallel"),
        ("parallel", "parallel_lake"),
        ("hosted_web", "parallel_lake"),
    ):
        scores = {(row["case"], row["arm"]): row for row in rows}
        pairs[b + " vs " + a] = {}
        for field in ("correct", "supported"):
            d = Counter(
                int(scores[case, b][field]) - int(scores[case, a][field])
                for case in questions
            )
            pairs[b + " vs " + a][field] = {"wins": d[1], "losses": d[-1], "ties": d[0]}
    development = {
        kind: str(
            sum(
                Decimal(call.get("usd", 0))
                for path in DEVELOPMENT.glob("*.answer.json")
                for call in read(path)["calls"]
                if call["kind"] == kind
            )
        )
        for kind in ("model", "parallel", "lake")
    }
    return {
        "arms": all_stats,
        "paired": pairs,
        "development_usd": development,
        "grading_usd": str(grade_cost),
    }


def report(results):
    arms = results["arms"]
    lines = [
        "# Astra 6.3 official-data benchmark",
        "",
        "Sixty fresh matched questions covered six publishers. Each setup used GPT‑6.3 Astra at low reasoning, identical question text and the same citation rubric. Hosted web used OpenAI’s standard search and page reading. Parallel used Fast search and Extract. The third setup used the same Parallel tools after checking Whiteboxx’s maintained data. The earlier pilot and the mismatched development checkpoint remain separate.",
        "",
        table(
            (
                "Setup",
                "Factually correct",
                "Correct with usable citations",
                "Correct evidence limits",
                "False refusals",
            ),
            [
                [
                    ARM_LABELS[a],
                    f"{r['correct']}/60",
                    f"{r['supported']}/60",
                    f"{r['correct_limits']}/12",
                    r["false_refusals"],
                ]
                for a, r in arms.items()
            ],
        ),
        "",
        "## Paired changes",
        "",
        "Wins and losses are for the second setup on the same questions.",
        "",
        table(
            (
                "Change",
                "Factual wins",
                "Losses",
                "Ties",
                "Supported wins",
                "Losses",
                "Ties",
            ),
            [
                [
                    f"{ARM_LABELS[name.split(' vs ')[0]]} vs {ARM_LABELS[name.split(' vs ')[1]]}",
                    *p["correct"].values(),
                    *p["supported"].values(),
                ]
                for name, p in results["paired"].items()
            ],
        ),
        "",
        "## Results by publisher and question type",
        "",
        "Cells show factually correct answers followed by answers that also have usable citations.",
        "",
    ]
    for dim, labels in (("publisher", PUBLISHERS), ("type", TYPES)):
        lines.extend(
            [
                table(
                    ("Slice", *(ARM_LABELS[a] for a in ARMS)),
                    [
                        [
                            label,
                            *(
                                f"{arms[a][dim][key]['correct']} · {arms[a][dim][key]['supported']}"
                                for a in ARMS
                            ),
                        ]
                        for key, label in labels.items()
                    ],
                ),
                "",
            ]
        )
    lines.extend(
        [
            "## Usage and citation trust",
            "",
            table(
                (
                    "Setup",
                    "Answers",
                    "Median seconds",
                    "Input tokens",
                    "Output tokens",
                    "Citation 0/1/2/3",
                    "Model USD",
                    "Parallel USD",
                    "Lake USD",
                ),
                [
                    [
                        ARM_LABELS[a],
                        r["answered"],
                        f"{r['median_seconds']:.1f}",
                        r["input_tokens"],
                        r["output_tokens"],
                        " / ".join(str(r["citations"].get(i, 0)) for i in range(4)),
                        *(r["usd"][k] for k in ("model", "parallel", "lake")),
                    ]
                    for a, r in arms.items()
                ],
            ),
            "",
            "The result compares the full search configurations. Hosted search can make multiple search actions in one provider turn. Parallel exposes discrete search and extraction calls and works within the study's call and spend limits. The verified-source lake scope remains the normal product scope. The questions share publisher editions within each family, so the results are descriptive for this question bank.",
            "",
            f"Blind grading cost ${Decimal(results['grading_usd']):.4f}. The separate development checkpoint cost ${Decimal(results['development_usd']['model']):.4f} in model usage and ${Decimal(results['development_usd']['parallel']):.4f} in Parallel calls.",
            "",
            "[Questions and publisher keys](private/astra63-full-scored-bank/) · [Grades and receipts](private/astra63-full-scored-v1/) · [Astra 6.3 model and pricing](https://developers.openai.com/api/docs/models/gpt-6.3-astra) · [Parallel pricing](https://parallel.ai/pricing)",
        ]
    )
    (ROOT / "astra63-full-study-results.md").write_text("\n".join(lines) + "\n")


def main():
    config = freeze()
    folder = OUTPUT / "grading"
    folder.mkdir(mode=0o700, exist_ok=True)
    questions, references = read(BANK / "cases.json"), read(BANK / "publisher-key.json")
    packet = grading_inputs(folder, config["order"], questions, references)
    rows, spent = settle_grades(folder, packet)
    save(folder / "joined.json", rows)
    results = summarize(rows, questions, references, spent)
    save(folder / "results.json", results)
    report(results)
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
