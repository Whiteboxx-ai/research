"""Render the scored checkpoint from the frozen first-attempt grades and receipts."""

import math
from collections import Counter
from decimal import Decimal

from full_evaluation import ARMS, BANK, CASES, KEY, LOCK, ROOT, RUNS, digest, read
from score_full_eval import summarize

LABELS = {
    "web": "Plain web",
    "assisted_web": "Web with the source name",
    "whiteboxx": "Whiteboxx",
}
PUBLISHERS = {
    "acs": "US Census ACS",
    "irs": "IRS SOI migration",
    "eia": "US EIA Form 861",
    "ibge": "Brazil IBGE CEMPRE",
    "fr": "France RappelConso",
    "hces": "India MoSPI HCES",
}
TYPES = {
    "lookup": "Lookup",
    "edition_or_definition": "Edition or definition",
    "comparison": "Comparison",
    "multi_input": "Trend or multiple inputs",
    "evidence_limit": "Evidence limit",
}


def table(headers, rows):
    return "\n".join(
        "| " + " | ".join(map(str, row)) + " |"
        for row in (headers, ["---"] * len(headers), *rows)
    )


def pair(rows, left, right):
    outcomes = {(r["case"], r["arm"]): int(r["supported"]) for r in rows}
    deltas = [outcomes[key, right] - outcomes[key, left] for key in read(CASES)]
    wins, losses = deltas.count(1), deltas.count(-1)
    discordant = wins + losses
    p = min(
        1.0,
        2
        * sum(math.comb(discordant, i) for i in range(min(wins, losses) + 1))
        / 2**discordant,
    )
    return [
        LABELS[left],
        LABELS[right],
        wins,
        losses,
        deltas.count(0),
        f"{100 * (wins - losses) / 60:+.1f} pp",
        f"{p:.3f}",
    ]


def usage(arm):
    result = Counter()
    for path in RUNS.glob(f"*-{arm}.json"):
        attempt = read(path)
        cited_rows = set()
        for call in attempt["calls"]:
            if call["kind"] == "lake":
                rows = (call.get("normalized") or {}).get("records", [])
                result["warehouse_job_ids"] += bool(call.get("job_id"))
                for row in rows:
                    ref = row.get("citation")
                    if ref and ref in attempt.get("answer", ""):
                        cited_rows.add(ref)
            else:
                result["hosted_actions"] += call.get("hosted_calls", 0)
        result["cited_a_returned_row"] += bool(cited_rows)
    return result


def main():
    folder = RUNS.parent
    final = folder / "full-eval-v1-grade-final"
    rows = read(final / "joined.json")
    assert len(rows) == 180 and len({(r["case"], r["arm"]) for r in rows}) == 180
    assert digest(KEY) == read(LOCK)["key_sha256"]
    results = summarize(rows)
    all_usage = {arm: usage(arm) for arm in ARMS}
    n_answers = sum(
        result["statuses"].get("answered", 0)
        for arm, result in results.items()
        if arm in ARMS
    )
    grade_spend = sum(
        Decimal(read(p)["usd"])
        for stage in ("screen", "final")
        for p in (folder / f"full-eval-v1-grade-{stage}").glob("[0-9][0-9][0-9].json")
    )
    development = read(folder / "full-eval-v1-irs-adjudication.json")
    model_spend = sum(Decimal(results[arm]["usd"]) for arm in ARMS)
    report = (
        "# Official data and web search evaluation results\n\n"
        f"The evaluation scheduled 180 first attempts and returned {n_answers} answers. Each setup has 60 scored slots. "
        "All used GPT‑6.2 Sol at low reasoning. The scoring agent received the publisher key and anonymized answers.\n\n"
        + table(
            (
                "Setup",
                "Factually correct",
                "Correct with usable citations",
                "Correct evidence limits",
                "False refusals",
            ),
            [
                [
                    LABELS[arm],
                    f"{r['correct']}/60",
                    f"{r['supported']}/60",
                    f"{r['correct_limits']}/12",
                    r["false_refusals"],
                ]
                for arm in ARMS
                if (r := results[arm])
            ],
        )
        + "\n\n## Paired comparisons\n\n"
        "Wins and losses are for the second setup. The exact paired test uses the discordant questions. "
        "Some questions share editions and tables, so treat these tests as descriptive within this bank.\n\n"
        + table(
            (
                "First setup",
                "Second setup",
                "Wins",
                "Losses",
                "Ties",
                "Difference",
                "Nominal p",
            ),
            [
                pair(rows, a, b)
                for a, b in (
                    ("web", "assisted_web"),
                    ("assisted_web", "whiteboxx"),
                    ("web", "whiteboxx"),
                )
            ],
        )
        + "\n\n"
    )
    for title, section, labels in (
        ("By publisher", "publisher", PUBLISHERS),
        ("By question type", "question_type", TYPES),
    ):
        report += (
            f"## {title}\n\nCorrect with usable citations.\n\n"
            + table(
                (title, *(LABELS[a] for a in ARMS)),
                [
                    [
                        label,
                        *(
                            f"{r['supported']}/{r['total']}"
                            for a in ARMS
                            if (r := results[a][section][key])
                        ),
                    ]
                    for key, label in labels.items()
                ],
            )
            + "\n\n"
        )
    report += "## Citation trust and usage\n\n" + table(
        (
            "Setup",
            "Score 0",
            "Score 1",
            "Score 2",
            "Score 3",
            "Median seconds",
            "Input tokens",
            "Output tokens",
            "Metered spend",
        ),
        [
            [
                LABELS[a],
                *(r["citations"].get(i, 0) for i in range(4)),
                f"{r['median_seconds']:.1f}",
                r["input_tokens"],
                r["output_tokens"],
                f"${Decimal(r['usd']):.4f}",
            ]
            for a in ARMS
            if (r := results[a])
        ],
    )
    report += (
        f"\n\nWhiteboxx cited a returned row in {all_usage['whiteboxx']['cited_a_returned_row']} of 60 attempts. "
        f"The three arms cost ${model_spend:.4f} altogether at metered rates. "
        f"Grading cost ${grade_spend:.4f}. The separate IRS development check cost ${Decimal(development['usd']):.6f}. "
        "Provider receipts can omit individual hosted action labels. When this occurred, the launcher used the provider's "
        "billed search count and preserved the original response without rerunning it.\n\n"
        f"The plain-web screen scored {read(BANK / 'continue.json')['web_supported']}/60 before the full comparison. "
        "The final scores come from a new shuffled, mixed-arm grading packet. The questions were drawn from six named "
        "publishers and group around their published tables. Any accuracy claim applies to this test mix and these access modes. "
        "The timings reflect observed runs and include provider and query execution.\n\n"
        "[Protocol](full-eval-protocol.md) · [Citation rules](citation-rubric.md) · "
        "[Final grades](private/full-eval-v1-grade-final/joined.json) · "
        "[Machine-readable results](private/full-eval-v1-final-results.json)\n"
    )
    (ROOT / "full-eval-results.md").write_text(report)


if __name__ == "__main__":
    main()
