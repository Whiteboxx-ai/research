# Citation trust

Each answering prompt asks for the original publication and an exact locator for each material figure. Score whether the answer is correct separately from the citations. For a multi-part answer, use the lowest citation score among the material inputs needed to verify the answer. A calculation inherits its inputs' score if the reader can reproduce it. Score a justified data limit against the original publication that establishes the limit.

| Score | What can be verified |
| --- | --- |
| 3 | The answer points to an exact original-publisher observation, or a traceable maintained row tied to it. The citation supports the figure or evidence limit at the requested scope and precision. |
| 2 | The answer gives a correct, independently usable original-publisher locator, but obtains the figure from an intermediary or cannot show it accessed the original value. |
| 1 | The cited source is relevant, but the value or fact cannot be checked there at the required scope or precision. A precise locator for an omitted value scores 1 because the answer gives no value to verify. |
| 0 | The citation is absent, unusable, or materially contradicted by the linked publication, such as a link to the wrong geography. |

Report factual passes, passes with a usable citation, and the citation-score distribution by arm. Use randomized answer IDs and keep arm assignments away from the grader. Keep the EIA publication-year ambiguity visible and score it against the frozen data-year key. Report the original Whiteboxx IRS timeout in first-attempt results. If its replacement returns an answer, report recovered coverage separately.
