# Correction design comparison

Model · deepseek-ai/DeepSeek-V4.1-Flash-1017<br>
Final decisions · 26 calls · 87193 input tokens · 12364 output tokens · $0.010172 estimated · 84.18 s summed API latency<br>
All requests including superseded responses · 60 calls · 209155 input tokens · 29558 output tokens · $0.025038 estimated · 184.01 s summed API latency

Rules use no inference calls. Both methods use the same local execution and assessment code. Times exclude local processing.

| Measure | Rules | LLM |
| --- | ---: | ---: |
| Failed cases with a passing intervention | 3 | 3 |
| Passing isolated interventions on failures | 4 | 4 |
| Isolated interventions meeting their fixture criteria on failures | 4 | 4 |
| Executable proposals across nine cases | 4 | 6 |
| Untested proposals | 0 | 15 |
| Evidence gaps where execution was withheld | 4 | 4 |
| Gap cases with proposed changes | 0 | 4 |
| Model support or contradiction claims downgraded by validation | 0 | 0 |

| Case | Rules | Model | Untested ideas |
| --- | --- | --- | ---: |
| [Baseline](MODEL_RESULTS.md#baseline) | — | — | 0 |
| [Wrong draft](MODEL_RESULTS.md#wrong-draft) | Ground, Check | Ground, Check | 0 |
| [Wrong order](MODEL_RESULTS.md#wrong-order) | Bind | Bind | 3 |
| [Review recovery](MODEL_RESULTS.md#review-recovery) | — | Ground, Check | 0 |
| [Wrong backend result](MODEL_RESULTS.md#wrong-backend-result) | Refresh | Refresh | 3 |
| [Missing reference](MODEL_RESULTS.md#missing-reference) | — | — | 2 |
| [Conflicting references](MODEL_RESULTS.md#conflicting-references) | — | — | 1 |
| [Uncaptured handoff](MODEL_RESULTS.md#uncaptured-handoff) | — | — | 3 |
| [Empty payload](MODEL_RESULTS.md#empty-payload) | — | — | 3 |

A proposal counts as executable only when mapped to a fixture operation. The criteria measure that operation. Valid node and hypothesis IDs establish traceability. They do not guarantee semantic agreement. A blocked trial earns no causal credit. These cases share a fixture and do not establish general superiority.
