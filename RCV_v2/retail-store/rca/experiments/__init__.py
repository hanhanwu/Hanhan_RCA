"""Step 4 local correction experiments.

From retail-store, run each command in order using the directory printed by propose
as RUN. Reusing RUN resumes completed captures and detector calls.

    python -m rca.experiments.propose
    python -m rca.experiments.capture RUN
    python -m rca.experiments.capture RUN --regression
    python -m rca.experiments.capture RUN --prevention-check  # Separate recovered control
    python -m rca.experiments.audit RUN
    python -m rca.experiments.report RUN

The report command uses DeepInfra for uncached summaries and follow-up rankings.
When the report lists a pending iteration, run it explicitly in the same directory.

    python -m rca.experiments.propose RUN --iteration 2
    python -m rca.experiments.capture RUN --iteration 2
    python -m rca.experiments.capture RUN --iteration 2 --regression
    python -m rca.experiments.audit RUN
    python -m rca.experiments.report RUN

The local fixture owns fault injection. The adapter gives the bounded operations
post-injection observations, customer-scoped orders and acknowledged writes.
DeepInfra proposes an action and justification without an operation menu.
The private adapter maps supported proposals to fixed operations. Unsupported
or repeated changes replay unchanged and count as failed. Only the stage and
operation name reach the replay. Fault markers and expected replies belong to
evaluation and are never supplied to the operations.
"""
