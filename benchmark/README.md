# Benchmark materials

- [Primary questions and publisher keys](questions.json). Each entry includes its publisher family, task type, requested result, precision, and the evidence locator.
- [Primary scores](scores.csv). The factual, citation, and supported columns give the reported scores. The audit columns preserve the mixed blind audit. The earlier three Sol totals use their frozen grades for the main analysis. The decision outcome includes the documented review of five availability claims. The answer status identifies the collection failure.
- [Primary request settings](request-settings.json). Saved request settings with the question text in the question bank. The source-hint condition appended the [exact source sentence](source-hints.json) for each question.
- [Second bank questions](second-bank-questions.json), [scores](second-bank-scores.csv), and [request settings](second-bank-settings.json). IDs are local to each bank.

Run the Python script [check.py](check.py) to reproduce the aggregate totals and supported win and loss counts. The direct search API, hosted search index, models, and scoped data reader are separate dependencies. Replaying web search later can yield different results.

Source observations are attributed to their original publishers. The benchmark materials include factual values and locators, with no raw publisher datasets attached.

## Inspect the answering and grading records

The [receipt archive](receipts/) contains 360 scored attempts for the primary 60-question bank and 180 scored attempts for the second bank. Each setup has a gzip-compressed JSON Lines file containing the final answer, request and response sequence, tool results as received by the agent, failure status, timing, and metered usage where recorded. Failed attempts retain their slot. The grading directory contains the joined grades and grader receipts, including the adjudication of decision-facing errors.

Run the following from the repository root.

    python3 benchmark/check.py
    python3 benchmark/inspect_receipts.py
    python3 benchmark/inspect_receipts.py fr-01 --setup parallel --trace

Run the last command without a setup to see all answers and grades for that question. Use the second-bank option for the other experiment. The exporter removes credentials, sensitive transport fields and account and job identifiers. The archive includes the evidence returned to the agent. Original bulk publisher datasets are available from the references in the keys.

## Read the agent harness

The [harness directory](harness/) preserves the Python source used to run and grade both experiments. The primary entry points are [full_evaluation.py](harness/full_evaluation.py) for the original hosted-web and source-name setups, [whiteboxx_retest_launcher.py](harness/whiteboxx_retest_launcher.py) for the reported Sol lake-first setup, [matched_astra.py](harness/matched_astra.py) for the three matched Astra setups, and [astra63_full_study.py](harness/astra63_full_study.py) for the second bank. The [study protocols](harness/methods/) specify the model, tools and collection settings.

The archived launchers document the original collection and its guards. A live run requires configured OpenAI and Parallel access, and the maintained-data setups also require the pinned Whiteboxx runtime, source-verification assets and authorized warehouse access. The original machine's run locks and credentials are not part of this release. Redacted receipts cannot satisfy the original raw-wire hashes. Offline inspection and score verification need only Python and the files in this repository.
