# Official data and web search evaluation results

All 180 first attempts returned an answer. Whiteboxx answered 45 of 60 questions correctly, compared with 32 for each web setup. It had six more correct answers with usable citations than web with the source name. All setups used GPT‑6.2 Sol at low reasoning. The automated grader received anonymized answers and publisher references.

| Setup | Factually correct | Correct with usable citations | Correct evidence limits | False refusals |
| --- | --- | --- | --- | --- |
| Plain web | 32/60 | 29/60 | 12/12 | 26 |
| Web with the source name | 32/60 | 32/60 | 12/12 | 28 |
| Whiteboxx | 45/60 | 38/60 | 12/12 | 15 |

## Paired comparisons

Wins and losses are for the second setup. The exact paired test uses the discordant questions. Some questions share editions and tables, so treat these tests as descriptive within this bank.

| First setup | Second setup | Wins | Losses | Ties | Difference | Nominal p |
| --- | --- | --- | --- | --- | --- | --- |
| Plain web | Web with the source name | 5 | 2 | 53 | +5.0 pp | 0.453 |
| Web with the source name | Whiteboxx | 15 | 9 | 36 | +10.0 pp | 0.307 |
| Plain web | Whiteboxx | 16 | 7 | 37 | +15.0 pp | 0.093 |

## By publisher

Correct with usable citations.

| By publisher | Plain web | Web with the source name | Whiteboxx |
| --- | --- | --- | --- |
| US Census ACS | 6/10 | 7/10 | 6/10 |
| IRS SOI migration | 3/10 | 3/10 | 7/10 |
| US EIA Form 861 | 5/10 | 4/10 | 7/10 |
| Brazil IBGE CEMPRE | 3/10 | 6/10 | 8/10 |
| France RappelConso | 2/10 | 2/10 | 5/10 |
| India MoSPI HCES | 10/10 | 10/10 | 5/10 |

## By question type

Correct with usable citations.

| By question type | Plain web | Web with the source name | Whiteboxx |
| --- | --- | --- | --- |
| Lookup | 6/12 | 4/12 | 9/12 |
| Edition or definition | 4/12 | 7/12 | 9/12 |
| Comparison | 5/12 | 5/12 | 5/12 |
| Trend or multiple inputs | 3/12 | 4/12 | 4/12 |
| Evidence limit | 11/12 | 12/12 | 11/12 |

## Where the result came from

With factual accuracy alone, Whiteboxx beat assisted web on 18 questions and lost on five. They tied on 37. Requiring usable citations reduced that lead to 15 wins and nine losses. Whiteboxx supplied the correct facts in seven answers that fell below the citation threshold. A stronger citation lead remains uncertain on this question bank.

IRS migration had the largest gain over assisted web in fully supported answers. Whiteboxx retrieved exact county totals that the web arms often located but left unverified. In RappelConso, it got eight questions factually right and five with usable citations. Three correct answers cited maintained aggregate IDs without giving the publisher filters the grader needed to reconstruct the domestic-versus-relayed split. For India’s spending survey, both web arms scored 10/10 with usable citations. Whiteboxx scored 5/10. Several of its correct figures pointed to the wrong statement or a locator the grader could not corroborate.

All three setups correctly explained the evidence limit on all 12 questions designed to test it. Whiteboxx tied assisted web on supported multi-input or trend questions at 4/12. The largest gain in that slice would require better retrieval across editions, which the Whiteboxx traces often left incomplete.

## Citation trust and usage

| Setup | Score 0 | Score 1 | Score 2 | Score 3 | Median seconds | Input tokens | Output tokens | Metered spend |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Plain web | 2 | 25 | 11 | 22 | 13.3 | 1082971 | 36188 | $3.2184 |
| Web with the source name | 4 | 18 | 13 | 25 | 13.4 | 1077352 | 36383 | $3.3195 |
| Whiteboxx | 1 | 16 | 19 | 24 | 16.5 | 2407868 | 29964 | $1.2959 |

Whiteboxx returned 81 maintained rows across 46 attempts. Twenty-six answers included a returned row ID. All 46 warehouse jobs billed bytes, with zero cache hits and $0.104212 in warehouse charges. Those charges are included in the Whiteboxx spend above. The three arms cost $7.8338 altogether at metered rates. Grading cost $3.3481. The separate IRS development check cost $0.002248. Provider receipts can omit individual hosted action labels. When this occurred, the launcher used the provider's billed search count and preserved the original response without rerunning it.

The plain-web screen scored 30/60 with usable citations. The mixed-arm grade scored it 29/60. Both graders agreed on the factual answer for the one changed case. They differed on whether the cited IBGE 2020 report was equivalent to the historical-series locator. The headline uses the same mixed-arm grading pass for all three setups.

BigQuery returned a temporary table error on one Whiteboxx attempt. The launcher resumed at the original tool result and supplied the failure to the final model turn. It did not resend the completed model calls or bill a second warehouse read. The warehouse was live during collection. The results cover these six publishers and this question mix. Related questions share editions and tables, and the reported times include provider and query execution.

[Protocol](full-eval-protocol.md) · [Citation rules](citation-rubric.md) · [Final grades](private/full-eval-v1-grade-final/joined.json) · [Machine-readable results](private/full-eval-v1-final-results.json) · [Warehouse job audit](private/full-eval-v1-warehouse-jobs.json)
