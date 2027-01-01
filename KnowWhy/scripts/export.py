"""Export the Model 1 retail benchmark, excluding model prompts and runtime logs."""
import argparse
import json
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT.parent / 'RCA_v2/output/2026-12-30T05-49-09.388520Z'
names = ['Healthy control', 'Stale policy', 'Stale memory', 'Wrong order', 'Backend result',
         'Timeout', 'Missing result', 'Wrong draft', 'Recovery', 'Follow-up', 'Stale version']


def read(path):
    return json.loads(path.read_text())


def summarize(trace, attempts):
    for outcome in ('passed', 'recovered'):
        for attempt in attempts:
            if attempt['outcome'] == outcome:
                suspect = next(s for s in trace['suspects'] if s['location'] == attempt['location'])
                return dict(root_cause=suspect['reason'], solution=attempt['proposal'])
    return {}


def export(run, number, name, evidence=None):
    key = f'execution_{number:02}'
    trace = read(run / 'step3_fault_localization/model1_llm' / (key + '.json'))
    checks = []
    for judge, field in [('deterministic', 'checks'), ('lm_judge', 'judgments')]:
        for turn in read(run / 'step2_failure_detection' / judge / (key + '.json'))['turns']:
            for item in turn[field]:
                if item['status'] in ('fail', 'pass'):
                    checks.append(dict(judge=judge, turn=turn['turn_id'], status=item['status'],
                                       label=item.get('check') or item['criterion'], reason=item['reason']))
    trials = (evidence or run) / 'step4_iterative_experiments/model1_llm' / key
    if not trials.parent.is_dir():
        raise FileNotFoundError(2, 'Missing Model 1 experiments', str(trials.parent))
    resolution = trials / 'resolution.json'
    attempts = []
    children = trials.iterdir() if trials.is_dir() else []
    folders = [p for p in children if p.name.startswith('attempt_')]
    for folder in sorted(folders, key=lambda p: p.name):
        proposal = read(folder / 'proposal.json')
        result = read(folder / 'result.json')
        attempts.append(dict(stage=proposal['stage'], location=proposal['location'],
                             proposal=proposal['proposal'], outcome=result['outcome']))
    summary = read(resolution) if resolution.exists() else summarize(trace, attempts)
    prevention = trials / 'prevention_check/result.json'
    return dict(name=name, checks=checks, attempts=attempts, cause=summary.get('root_cause',''),
                solution=summary.get('solution',''), prevention=prevention.exists() and read(prevention)['passed'],
                **{k: trace[k] for k in ['requests','actual','events','suspects']})


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run', type=Path, default=OUTPUT)
    parser.add_argument('--output', type=Path, default=ROOT / 'src/cases.json')
    args = parser.parse_args()
    try:
        archive = args.run / 'evidence.zip'
        if archive.exists():
            with zipfile.ZipFile(archive) as data:
                cases = [export(args.run, i, name, zipfile.Path(data)) for i, name in enumerate(names, 1)]
        else:
            cases = [export(args.run, i, name) for i, name in enumerate(names, 1)]
    except FileNotFoundError as error:
        parser.error(f'Missing local benchmark data: {error.filename}')
    args.output.write_text(json.dumps(cases, ensure_ascii=False, indent=2) + '\n')
