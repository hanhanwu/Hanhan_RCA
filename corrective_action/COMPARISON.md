# Correction design comparison

Model · deepseek-ai/DeepSeek-V4.1-Flash-1017<br>
Final decisions · 26 calls · 87211 input tokens · 13216 output tokens · $0.010704 estimated · 78.16 s summed API latency<br>
All requests including superseded responses · 34 calls · 116667 input tokens · 16347 output tokens · $0.014183 estimated · 95.49 s summed API latency

Rules use no inference calls. Both methods use the same local execution and assessment code. Times exclude local processing.

| Measure | Rules | LLM |
| --- | ---: | ---: |
| Failed cases with a passing intervention | 3 | 3 |
| Passing isolated interventions on failures | 4 | 4 |
| Isolated interventions meeting their fixture criteria on failures | 4 | 4 |
| Executable proposals across nine cases | 4 | 6 |
| Untested proposals | 0 | 19 |
| Evidence gaps where execution was withheld | 4 | 4 |
| Gap cases with proposed changes | 0 | 4 |
| Model support or contradiction claims downgraded by validation | 0 | 2 |

| Case | Rules | Model | Untested ideas |
| --- | --- | --- | ---: |
| [Baseline](MODEL_RESULTS.md#baseline) | — | — | 0 |
| [Wrong draft](MODEL_RESULTS.md#wrong-draft) | Ground, Check | Ground, Check | 0 |
| [Wrong order](MODEL_RESULTS.md#wrong-order) | Bind | Bind | 2 |
| [Review recovery](MODEL_RESULTS.md#review-recovery) | — | Ground, Check | 1 |
| [Wrong backend result](MODEL_RESULTS.md#wrong-backend-result) | Refresh | Refresh | 3 |
| [Missing reference](MODEL_RESULTS.md#missing-reference) | — | — | 2 |
| [Conflicting references](MODEL_RESULTS.md#conflicting-references) | — | — | 4 |
| [Uncaptured handoff](MODEL_RESULTS.md#uncaptured-handoff) | — | — | 4 |
| [Empty payload](MODEL_RESULTS.md#empty-payload) | — | — | 3 |

A proposal counts as executable only when mapped to a fixture operation. The criteria measure that operation. Valid node and hypothesis IDs establish traceability. They do not guarantee semantic agreement. A blocked trial earns no causal credit. These cases share a fixture and do not establish general superiority.
