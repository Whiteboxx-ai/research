# Benchmark materials

- [Primary questions and publisher keys](questions.json). Each entry includes its publisher family, task type, requested result, precision, and the evidence locator.
- [Primary scores](scores.csv). The factual, citation, and supported columns give the reported scores. The audit columns preserve the mixed blind audit. The earlier three Sol totals use their frozen grades for the main analysis. The decision outcome includes the documented review of five availability claims. The answer status identifies the collection failure.
- [Primary request settings](request-settings.json). Saved request settings with the question text in the question bank. The source-hint condition appended the [exact source sentence](source-hints.json) for each question.
- [Second bank questions](second-bank-questions.json), [scores](second-bank-scores.csv), and [request settings](second-bank-settings.json). IDs are local to each bank.

Run the Python script [check.py](check.py) to reproduce the aggregate totals and supported win and loss counts. The direct search API, hosted search index, models, and scoped data reader are separate dependencies. Replaying web search later can yield different results.

Source observations are attributed to their original publishers. The benchmark materials include factual values and locators, with no raw publisher datasets attached.
