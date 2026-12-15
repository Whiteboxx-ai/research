# Astra 6.3 specialist search and maintained-data study

The study uses 60 new questions, ten per publisher. Each publisher supplies two lookups, two edition or definition questions, two comparisons, two trend or multi-input questions, and two evidence limits. The sets cover the same publisher families as the earlier Sol research. The actual questions and keys are distinct from the earlier scored set, fresh pilot and replay questions. The bank was built from publisher records before any scored model calls.

The three setups use the same question text and GPT‑6.3 Astra at low reasoning, Standard API processing, the same citation instructions, the same wall deadline and the same output ceiling per model call. Hosted web uses OpenAI search and page reading. Parallel uses Fast search and Extract. The third setup checks its scoped Whiteboxx data first and can also use the same Parallel tools. The lake tool scope and product are pinned. The answering model receives no expected answers or publisher files. Diffbot and a separate Google tool are outside the comparison.

The technical checkpoint used six different questions. Its lake prompt inherited publisher hints that the other prompts did not have, so the checkpoint answers are excluded from scoring. After correcting the prompts, those six questions were replaced in the scored set before any scored dispatch. Keep the checkpoint receipts and account for their spend.

The scored setup permits up to 12 hosted web actions in the public arm. Both Parallel arms permit up to five search or page-extraction units per attempt. The lake arm permits five catalog or read operations, counting each batch selector, and starts with catalog discovery. Each custom-tool arm can use up to six model turns and reserves its last turn for writing. These bounds keep the test feasible inside the approved budget. Coverage and time comparisons apply to the configured tools and limits. A genuinely unsupported result may pass if the answer explains the actual evidence boundary and cites the relevant scope.

Run in paired batches, keep the first attempt and verify the ID, model, tool inventory and usage. The $40 OpenAI ceiling allocates $36 to answering and up to $4 to blind grading, with actual OpenAI usage monitored from provider receipts. The Parallel ceiling is below $1. Include development spend. Preserve uncertain usage and stop on an unreconciled request instead of retrying it.

Score factual correctness and citation trust separately. The joint endpoint requires factual correctness and usable citation evidence. Use the same withheld publisher key and original rubric across all three arms, with randomized opaque answer IDs. Report paired wins, losses and ties, publisher and task slices, unsupported refusals, usage, and evidence origin.

[OpenAI model and pricing](https://developers.openai.com/api/docs/models/gpt-6.3-astra) · [Parallel pricing](https://parallel.ai/pricing)
