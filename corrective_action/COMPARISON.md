# Correction design comparison

Model · deepseek-ai/DeepSeek-V4.1-Flash-1017  
Final decisions · 18 calls · 61112 input tokens · 10572 output tokens · $0.007795 estimated · 64.04 s summed API latency  
All requests including superseded interpretations · 20 calls · 70686 input tokens · 11635 output tokens · $0.008973 estimated · 70.22 s summed API latency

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
