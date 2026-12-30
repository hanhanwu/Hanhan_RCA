"""Step 4 local correction experiments.

From retail-store, run each command in order using the directory printed by propose
as RUN. Reusing RUN resumes completed captures and detector calls.

    python -m rca.experiments.propose
    python -m rca.experiments.capture RUN
    python -m rca.experiments.capture RUN --regression
    python -m rca.experiments.capture RUN --prevention-check  # Separate recovered control
    python -m rca.experiments.audit RUN
    python -m rca.experiments.fidelity RUN
    python -m rca.experiments.report RUN

The report command uses DeepInfra for uncached summaries and follow-up rankings.
When the report lists a pending iteration, run it explicitly in the same directory.

    python -m rca.experiments.propose RUN --iteration 2
    python -m rca.experiments.capture RUN --iteration 2
    python -m rca.experiments.capture RUN --iteration 2 --regression
    python -m rca.experiments.audit RUN
    python -m rca.experiments.fidelity RUN
    python -m rca.experiments.report RUN

To compare with a completed independent-v4 run, replace the first propose
command with python -m rca.experiments.agent PREVIOUS_RUN. This freezes the
original proposals and generates restricted queries. Use the new RUN for capture.

The replay interpreter accepts bounded selections and projections of authorized
runtime observations. It never evaluates model text as host code. The fixture
owns injection. Only the trusted evaluator sees score labels. The fidelity
command scores recorded effects separately from the strict workflow checks.
"""
