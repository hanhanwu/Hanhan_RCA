# Frozen Step 5 protocol

Five full runs over the same five cases and four evidence variants. Freeze prompts,
model settings and private criteria before inference. One call per stage per turn,
temperature zero, no retries or best-run selection. Stop a turn on invalid input
or output and report downstream stages as blocked. Keep other turns running.

Score the five benchmark cases separately from variants. Use the original private
key for answer correctness, outcomes, recovery and fault sets. Use the fixture
boundary rubric in tests/private_criteria.py for PASS/FAIL/SKIP/GAP on every
attempt. Score exact checks by ID, count omissions as misses, flag extras.
Report end-to-end hits over all scheduled opportunities and conditional metrics
on valid outputs. Use Step 3 for category precision, recall and F1 (unique categories
per case), intermediate detection, benign false positives and citation resolution.
Score variant success only when both verdicts, categories and checks match.
Target 100% on these measures and zero errors.

Compare all ten unordered run pairs per case. Agreement requires identical
answer, outcome, fault set and check decisions. Report valid-pair agreement
and coverage separately. Target 95% agreement. Report per-stage tokens, elapsed
request time and provider cost, including failed calls with available usage.

A fresh blinded reviewer evaluates each complete turn on six criteria. A pass
requires all material claims to meet that criterion. Report each pass fraction,
issues and evidence separately from objective scores. No reviewer threshold.
Inspect disagreements against the underlying graph. These are development cases
used during prompt refinement. Repetition measures stability on the same inputs,
not generalization. A shared reviewer model can reproduce evaluator biases.
