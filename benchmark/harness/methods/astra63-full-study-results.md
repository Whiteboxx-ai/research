# Astra 6.3 official-data benchmark

Sixty fresh matched questions covered six publishers. Each setup used GPT‑6.3 Astra at low reasoning, identical question text and the same citation rubric. Hosted web used OpenAI’s standard search and page reading. Parallel used Fast search and Extract. The third setup used the same Parallel tools after checking Whiteboxx’s maintained data. The earlier pilot and the mismatched development checkpoint remain separate.

| Setup | Factually correct | Correct with usable citations | Correct evidence limits | False refusals |
| --- | --- | --- | --- | --- |
| Astra + hosted web | 25/60 | 21/60 | 12/12 | 34 |
| Astra + Parallel | 18/60 | 15/60 | 12/12 | 40 |
| Astra + Parallel + Whiteboxx | 53/60 | 53/60 | 12/12 | 6 |

**Maintained data produced the largest gain.** Adding Whiteboxx to Parallel raised factual accuracy by 35 questions and correct answers with usable citations by 38. Across individual questions, the combined setup won 39 and lost one on the citation-supported score. It also finished 32 supported answers ahead of hosted web.

Parallel Fast search and Extract alone finished six supported answers behind hosted web. The observed gap applies to this bounded setup. Hosted search can pursue searches and page opens internally, while the Parallel arm had explicit per-attempt search and extraction limits. The benchmark did not compare Parallel Advanced or an unrestricted research workflow.

## Paired changes

Wins and losses are for the second setup on the same questions.

| Change | Factual wins | Losses | Ties | Supported wins | Losses | Ties |
| --- | --- | --- | --- | --- | --- | --- |
| Astra + Parallel vs Astra + hosted web | 1 | 8 | 51 | 4 | 10 | 46 |
| Astra + Parallel + Whiteboxx vs Astra + Parallel | 36 | 1 | 23 | 39 | 1 | 20 |
| Astra + Parallel + Whiteboxx vs Astra + hosted web | 30 | 2 | 28 | 34 | 2 | 24 |

## Results by publisher and question type

Cells show factually correct answers followed by answers that also have usable citations.

| Slice | Astra + hosted web | Astra + Parallel | Astra + Parallel + Whiteboxx |
| --- | --- | --- | --- |
| US Census ACS | 4 · 4 | 3 · 2 | 8 · 8 |
| IRS SOI migration | 2 · 2 | 2 · 2 | 8 · 8 |
| US EIA Form 861 | 3 · 1 | 3 · 2 | 10 · 10 |
| Brazil IBGE CEMPRE | 4 · 2 | 3 · 3 | 9 · 9 |
| France RappelConso | 2 · 2 | 2 · 2 | 10 · 10 |
| India MoSPI HCES | 10 · 10 | 5 · 4 | 8 · 8 |

| Slice | Astra + hosted web | Astra + Parallel | Astra + Parallel + Whiteboxx |
| --- | --- | --- | --- |
| Lookup | 4 · 4 | 2 · 2 | 12 · 12 |
| Edition or definition | 4 · 4 | 3 · 3 | 9 · 9 |
| Comparison | 3 · 3 | 1 · 1 | 12 · 12 |
| Trend or multiple inputs | 2 · 2 | 0 · 0 | 8 · 8 |
| Evidence limit | 12 · 8 | 12 · 9 | 12 · 12 |

## Why the results differed

- **EIA and RappelConso showed the clearest benefit.** Both search-only setups often found the relevant publisher but missed the exact workbook cells or failed to count distinct notices. The combined arm passed all ten questions in each family. For example, only the combined arm reported the exact Idaho and Montana residential bills from the 2025 EIA archive. On the February recall question, it used 56 relayed and 232 domestic notices to derive 19.44%.
- **IRS answers often stalled at the correct locator.** Both search-only arms identified the right Orange County county-inflow row without retrieving its 83,500 individuals. Whiteboxx supplied the scoped value and a usable citation. Two cross-release IRS comparisons still went unanswered with the lake available.
- **The lake can be the wrong first stop for some definitions.** Hosted web passed all ten MoSPI questions. The combined arm passed eight. In Sikkim it reached a statement that excludes welfare imputation for a question that explicitly requested the imputed estimate. In Haryana it gave the rounded figure from a detailed statement, one rupee below the specified factsheet figure.
- **The hybrid arm made real use of the lake.** It received 99 maintained rows across 55 questions. It used both maintained rows and Parallel on eight questions, Parallel without returned rows on four, and returned lake rows without calling Parallel on 47. These are tool-use counts. They do not attribute every correct answer to a particular retrieval call.

## Usage and citation trust

| Setup | Answers | Median seconds | Input tokens | Output tokens | Citation 0/1/2/3 | Model USD | Parallel USD | Lake USD |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Astra + hosted web | 60 | 15.3 | 853907 | 47068 | 3 / 30 / 9 / 18 | 7.5964960 | 0 | 0 |
| Astra + Parallel | 60 | 20.4 | 932462 | 46288 | 6 / 34 / 10 / 10 | 6.6653024 | 0.236 | 0 |
| Astra + Parallel + Whiteboxx | 60 | 17.1 | 992615 | 40151 | 2 / 3 / 5 / 50 | 7.6647780 | 0.015 | 0.040194 |

The result compares the full search configurations. Hosted search can make multiple search actions in one provider turn. Parallel exposes discrete search and extraction calls and works within the study's call and spend limits. The verified-source lake scope remains the normal product scope. The questions share publisher editions within each family, so the results are descriptive for this question bank.

The complete study cost **$26.68 for OpenAI**, including the development checkpoint and blind grading, **$0.28 for Parallel**, and **$0.04 for BigQuery**. Total metered spend was **$27.00**. The scored warehouse audit reconciled 59 jobs, including one cache hit. [Warehouse audit](private/astra63-full-scored-v1/warehouse-audit.json)

[Questions and publisher keys](private/astra63-full-scored-bank/) · [Grades and receipts](private/astra63-full-scored-v1/) · [Astra 6.3 model and pricing](https://developers.openai.com/api/docs/models/gpt-6.3-astra) · [Parallel pricing](https://parallel.ai/pricing)
