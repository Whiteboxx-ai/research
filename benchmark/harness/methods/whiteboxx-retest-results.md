# Whiteboxx-only retest results

The Whiteboxx-only retest used the same 60 questions, publisher keys, model and citation rubric. The two original web runs and their recorded blind grades were reused. The product revision and Whiteboxx tool contract changed. The new arm can request a batch of separately metered reads and receives more precise publisher references. The product team saw the failure patterns from these questions before the fixes, so this study measures a repair on the original set.

| Setup | Correct | Correct + cited | Correct limits | Cited limits | False refusals | Citation 0 | Citation 1 | Citation 2 | Citation 3 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Plain web | 32/60 | 29/60 | 12/12 | 11/12 | 26 | 2 | 25 | 11 | 22 |
| Web with the source name | 32/60 | 32/60 | 12/12 | 12/12 | 28 | 4 | 18 | 13 | 25 |
| Original Whiteboxx | 45/60 | 38/60 | 12/12 | 11/12 | 15 | 1 | 16 | 19 | 24 |
| Repaired Whiteboxx | 47/60 | 46/60 | 12/12 | 12/12 | 12 | 1 | 11 | 22 | 26 |

The repair raised correct answers with usable citations from 38 to 46, a gain of 8 questions or 13.3 percentage points. Factual accuracy rose from 45 to 47. Compared with the stronger frozen web baseline on the combined score, the repaired arm passed 14 more questions. Correct answers with weak citations fell from seven to one.

## Paired changes

Each row compares the repaired Whiteboxx arm with an original setup on the same questions.

| Original comparator | Factual wins | Losses | Ties | Supported wins | Losses | Ties |
| --- | --- | --- | --- | --- | --- | --- |
| Plain web | 21 | 6 | 33 | 24 | 7 | 29 |
| Web with the source name | 22 | 7 | 31 | 22 | 8 | 30 |
| Original Whiteboxx | 7 | 5 | 48 | 13 | 5 | 42 |

## Publisher and task results

Cells show factual passes followed by factual passes with usable citations.

| Group | Plain web | Web with the source name | Original Whiteboxx | Repaired Whiteboxx |
| --- | --- | --- | --- | --- |
| US Census ACS | 6/10 · 6/10 | 7/10 · 7/10 | 6/10 · 6/10 | 8/10 · 8/10 |
| IRS SOI migration | 3/10 · 3/10 | 3/10 · 3/10 | 7/10 · 7/10 | 7/10 · 7/10 |
| US EIA Form 861 | 5/10 · 5/10 | 4/10 · 4/10 | 7/10 · 7/10 | 7/10 · 6/10 |
| Brazil IBGE CEMPRE | 6/10 · 3/10 | 6/10 · 6/10 | 8/10 · 8/10 | 9/10 · 9/10 |
| France RappelConso | 2/10 · 2/10 | 2/10 · 2/10 | 8/10 · 5/10 | 10/10 · 10/10 |
| India MoSPI HCES | 10/10 · 10/10 | 10/10 · 10/10 | 9/10 · 5/10 | 6/10 · 6/10 |

| Group | Plain web | Web with the source name | Original Whiteboxx | Repaired Whiteboxx |
| --- | --- | --- | --- | --- |
| Lookup | 7/12 · 6/12 | 4/12 · 4/12 | 11/12 · 9/12 | 10/12 · 10/12 |
| Edition or definition | 5/12 · 4/12 | 7/12 · 7/12 | 9/12 · 9/12 | 10/12 · 10/12 |
| Comparison | 5/12 · 5/12 | 5/12 · 5/12 | 8/12 · 5/12 | 9/12 · 8/12 |
| Trend or multiple inputs | 3/12 · 3/12 | 4/12 · 4/12 | 5/12 · 4/12 | 6/12 · 6/12 |
| Evidence limit | 12/12 · 11/12 | 12/12 · 12/12 | 12/12 · 11/12 | 12/12 · 12/12 |

## Where the misses occurred

Counts are by question. A read returning rows does not establish that it returned every requested input.

| Setup | Read returned rows | Cited row IDs | Cited rows with publisher reference | Wrong or omitted, no rows | Wrong or omitted, rows returned | Correct, weak citation |
| --- | --- | --- | --- | --- | --- | --- |
| Original Whiteboxx | 46 | 26 | 0 | 11 | 4 | 7 |
| Repaired Whiteboxx | 50 | 11 | 5 | 9 | 4 | 1 |

## What improved and what still fails

**RappelConso accounted for five of the eight net gains** on the combined score. It rose from 5/10 to 10/10 as the read responses supplied the publication month, notice classification and distinct-ID derivation. ACS rose from 6/10 to 8/10, and IBGE from 8/10 to 9/10. Of the nine questions whose earlier exact selectors exceeded the scan cap, six returned rows this time and five passed. No scored retest read was stopped by the original over-cap error.

**The tool allowance still constrains multi-input questions.** On three MoSPI comparisons, discovery and an estimate left one tool call. The model asked for two reads in a batch, and the launcher refused those batches before billing either read. Several ACS and IRS questions also ended after discovery or estimates. Thus a cheaper query did not always turn into a read. The combined score for trends and multi-input questions rose from 4/12 to 6/12, with six published-answer questions still missed in that group.

**EIA and MoSPI remain uneven.** Two EIA answers reported figures that matched the original cells at the requested precision but declined to verify them as published answers, so the grader recorded those as failures. A third EIA comparison lost factual credit under the grader's precision interpretation despite the correct rankings. The answer also qualified what it could verify about the original publication. The recorded grade stands. MoSPI's supported score increased from 5/10 to 6/10 while factual accuracy fell from 9/10 to 6/10. Both web setups were 10/10 on MoSPI. Beyond the three blocked batches, one Whiteboxx answer reached the non-imputed statement for a question asking for the imputed estimate.

## Usage

| Setup | Answers returned | Median seconds | Input tokens | Output tokens | Hosted search actions | Metered spend |
| --- | --- | --- | --- | --- | --- | --- |
| Plain web | 60 | 13.3 | 1082971 | 36188 | 229 | $3.2184 |
| Web with the source name | 60 | 13.4 | 1077352 | 36383 | 218 | $3.3195 |
| Original Whiteboxx | 60 | 16.5 | 2407868 | 29964 | 6 | $1.2959 |
| Repaired Whiteboxx | 60 | 16.4 | 2495783 | 29697 | 8 | $1.7474 |

The 60 Whiteboxx attempts cost $1.7474, including $0.033051 in warehouse charges. The warehouse audit reconciled 51 jobs, one of which was a cache hit. New blind grading cost $0.7393. **The rerun cost $2.4867 altogether.** Times reflect the observed runs and their concurrency.

[Original full evaluation](full-eval-results.md) · [Retest protocol](whiteboxx-retest.md) · [New grades and receipt-level analysis](private/whiteboxx-retest-v2-grades/analysis.json) · [Warehouse job audit](private/whiteboxx-retest-v2-warehouse-jobs.json)
