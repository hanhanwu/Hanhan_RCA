"""Export the linked retail benchmark runs, excluding model prompts and runtime logs."""
from pathlib import Path
import json

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT.parent / 'RCV_v2/output'
DETECTION = OUTPUT / 'step2_failure_detection/2026-12-27T01-28-29.816100Z'
LOCAL = OUTPUT / 'step3_fault_localization/2026-12-27T03-16-15.076114Z'
TRIALS = OUTPUT / 'step4_iterative_experiments/2026-12-27T04-35-09.239193Z'
names = ['Healthy control', 'Stale policy', 'Stale memory', 'Wrong order', 'Backend result',
         'Timeout', 'Missing result', 'Wrong draft', 'Recovery', 'Follow-up', 'Stale version']


def read(path):
    return json.loads(path.read_text())


def export(number, name):
    key = f'execution_{number:02}'
    trace = read(LOCAL / (key + '.json'))
    checks = []
    for judge, field in [('deterministic', 'checks'), ('lm_judge', 'judgments')]:
        for turn in read(DETECTION / judge / (key + '.json'))['turns']:
            for item in turn[field]:
                if item['status'] in ('fail', 'pass'):
                    checks.append(dict(judge=judge, turn=turn['turn_id'], status=item['status'],
                                       label=item.get('check') or item['criterion'], reason=item['reason']))
    trials = TRIALS / key
    resolution = trials / 'resolution.json'
    summary = read(resolution) if resolution.exists() else {}
    attempts = []
    for folder in sorted(trials.glob('attempt_*')):
        proposal = read(folder / 'proposal.json')
        result = read(folder / 'result.json')
        attempts.append(dict(stage=proposal['stage'], location=proposal['location'],
                             proposal=proposal['proposal'], outcome=result['outcome']))
    prevention = trials / 'prevention_check/result.json'
    return dict(name=name, checks=checks, attempts=attempts, cause=summary.get('root_cause',''),
                solution=summary.get('solution',''), prevention=prevention.exists() and read(prevention)['passed'],
                **{k: trace[k] for k in ['requests','actual','events','suspects']})


cases = [export(i, name) for i, name in enumerate(names, 1)]
(ROOT / 'src/cases.json').write_text(json.dumps(cases, ensure_ascii=False, indent=2) + '\n')
