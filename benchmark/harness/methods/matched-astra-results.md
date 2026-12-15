# Astra and direct Parallel on the original Sol benchmark

Sixty shared questions across six publishers. The established Sol scores are shown as published, with the repaired Whiteboxx result at 46/60. New Astra answers were blind-graded against the same publisher key. Sol answers were reused. The bank was reused after product remediation, so the lake result measures this comparison rather than fresh out-of-sample accuracy.

| Setup | Factually correct | Correct with usable citations |
| --- | --- | --- |
| Sol + hosted web | 32/60 | 29/60 |
| Sol + hosted web + source name | 32/60 | 32/60 |
| Sol + Whiteboxx, repaired | 47/60 | 46/60 |
| Astra + hosted web | 28/60 | 25/60 |
| Astra + direct Parallel | 40/60 | 39/60 |
| Astra + direct Parallel + Whiteboxx | 60/60 | 60/60 |

## Paired differences

Wins and losses describe the second setup, on the same question. The original Sol and new Astra requests were collected at different times, so the public web results can change.

| First setup | Second setup | Outcome | Wins | Losses | Ties |
| --- | --- | --- | --- | --- | --- |
| Sol + hosted web | Sol + hosted web + source name | correct | 3 | 3 | 54 |
| Sol + hosted web | Sol + hosted web + source name | supported | 5 | 2 | 53 |
| Sol + hosted web | Astra + hosted web | correct | 1 | 5 | 54 |
| Sol + hosted web | Astra + hosted web | supported | 2 | 6 | 52 |
| Astra + hosted web | Astra + direct Parallel | correct | 13 | 1 | 46 |
| Astra + hosted web | Astra + direct Parallel | supported | 16 | 2 | 42 |
| Astra + direct Parallel | Astra + direct Parallel + Whiteboxx | correct | 20 | 0 | 40 |
| Astra + direct Parallel | Astra + direct Parallel + Whiteboxx | supported | 21 | 0 | 39 |
| Sol + hosted web + source name | Sol + Whiteboxx, repaired | correct | 22 | 7 | 31 |
| Sol + hosted web + source name | Sol + Whiteboxx, repaired | supported | 22 | 8 | 30 |

## Decision-facing errors

These labels come from a separate blind audit of visible answer wording. A lookup failure is distinct from a claim that published evidence does not exist. The labels do not measure internal model confidence or observed business losses. Manual review moved five scope-only claims into false unavailability. The blind grade receipts and accuracy grades are preserved.

| Setup | Wrong asserted | Wrong caveated | False unavailable | Missing or partial | Justified limit |
| --- | --- | --- | --- | --- | --- |
| Sol + hosted web | 0 | 2 | 4 | 22 | 12 |
| Sol + hosted web + source name | 1 | 0 | 7 | 20 | 12 |
| Sol + Whiteboxx, repaired | 0 | 0 | 2 | 11 | 12 |
| Astra + hosted web | 0 | 0 | 9 | 23 | 12 |
| Astra + direct Parallel | 1 | 0 | 11 | 8 | 12 |
| Astra + direct Parallel + Whiteboxx | 0 | 0 | 0 | 0 | 12 |

## Accuracy in the mixed audit

The primary Sol comparison uses the frozen grades above. This table shows the independently regraded factual and supported counts so any grading drift is visible.

| Setup | Factually correct | Correct with usable citations |
| --- | --- | --- |
| Sol + hosted web | 32 | 30 |
| Sol + hosted web + source name | 32 | 32 |
| Sol + Whiteboxx, repaired | 47 | 47 |
| Astra + hosted web | 28 | 25 |
| Astra + direct Parallel | 40 | 39 |
| Astra + direct Parallel + Whiteboxx | 60 | 60 |

## By publisher

Each cell gives factual and supported counts.

| Publisher | Sol + hosted web | Sol + hosted web + source name | Sol + Whiteboxx, repaired | Astra + hosted web | Astra + direct Parallel | Astra + direct Parallel + Whiteboxx |
| --- | --- | --- | --- | --- | --- | --- |
| US Census ACS | 6 / 6 | 7 / 7 | 8 / 8 | 4 / 4 | 6 / 6 | 10 / 10 |
| IRS SOI migration | 3 / 3 | 3 / 3 | 7 / 7 | 2 / 2 | 7 / 7 | 10 / 10 |
| US EIA Form 861 | 5 / 5 | 4 / 4 | 7 / 6 | 4 / 2 | 5 / 5 | 10 / 10 |
| Brazil IBGE CEMPRE | 6 / 3 | 6 / 6 | 9 / 9 | 6 / 5 | 10 / 9 | 10 / 10 |
| France RappelConso | 2 / 2 | 2 / 2 | 10 / 10 | 2 / 2 | 2 / 2 | 10 / 10 |
| India MoSPI HCES | 10 / 10 | 10 / 10 | 6 / 6 | 10 / 10 | 10 / 10 | 10 / 10 |

## By task type

Each cell gives factual and supported counts.

| Task type | Sol + hosted web | Sol + hosted web + source name | Sol + Whiteboxx, repaired | Astra + hosted web | Astra + direct Parallel | Astra + direct Parallel + Whiteboxx |
| --- | --- | --- | --- | --- | --- | --- |
| Lookup | 7 / 6 | 4 / 4 | 10 / 10 | 3 / 3 | 5 / 5 | 12 / 12 |
| Edition or definition | 5 / 4 | 7 / 7 | 10 / 10 | 5 / 5 | 8 / 8 | 12 / 12 |
| Comparison | 5 / 5 | 5 / 5 | 9 / 8 | 5 / 5 | 6 / 6 | 12 / 12 |
| Trend or multiple inputs | 3 / 3 | 4 / 4 | 6 / 6 | 3 / 3 | 9 / 9 | 12 / 12 |
| Evidence limit | 12 / 11 | 12 / 12 | 12 / 12 | 12 / 9 | 12 / 11 | 12 / 12 |

## Usage

The 180 scored attempts yielded 179 answers. The direct Parallel launcher failure stays in the denominator, with up to $0.002 reserved for its final two-URL extract. Median times use completed answers.

| Setup | Answers | Median seconds | Input tokens | Output tokens | Model spend | Parallel spend | Lake spend |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Astra + hosted web | 60 | 15.4 | 811924 | 44068 | $7.0406 | $0.0000 | $0.0000 |
| Astra + direct Parallel | 59 | 15.3 | 1246570 | 42505 | $8.6132 | $0.1550 | $0.0000 |
| Astra + direct Parallel + Whiteboxx | 60 | 18.2 | 1007325 | 41925 | $6.3402 | $0.0170 | $0.0552 |

Blind grading cost $5.4176.

Two of 60 direct Parallel attempts used their full eight-unit allowance. Whiteboxx returned maintained rows on 59 of 60 questions, and the combined setup called Parallel on 15. Receiving a row does not establish that it answered the question or appeared in the final citation.

[Method and limits](matched-astra-protocol.md) · [Original Sol results](full-eval-results.md) · [Whiteboxx-only repair](whiteboxx-retest-results.md)
