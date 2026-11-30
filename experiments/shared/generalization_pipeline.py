"""Run the declared generalization matrix through repair and gold evaluation.

Profiles select actual endpoint environment variables, never just output labels.
Secrets remain in memory. Each cell uses the ordinary resumable dataset pipeline.
"""
import argparse
from contextlib import contextmanager
import json
import os
from pathlib import Path
import shlex

from experiments.shared.repair_pipeline import parser as repair_parser, run_pipeline

ROOT = Path(__file__).resolve().parents[2]
DATASETS = ('spider', 'cspider', 'spider-dk', 'spider-realistic', 'spider-syn',
            'bird-sqlite', 'bird-mysql', 'bird-postgresql')
GROUPS = {
    'datasets': (('spider-dk', 'spider-realistic', 'spider-syn'), ('27b',)),
    'languages': (('cspider',), ('27b',)),
    'sql_dialects': (('bird-mysql', 'bird-postgresql'), ('27b',)),
    'model_scales': (DATASETS, ('14b', '9b')),
}


class ConfigurationError(ValueError):
    """Controlled diagnostic containing variable names, never secret values."""


def parser(group):
    datasets, models = GROUPS[group]
    p = argparse.ArgumentParser(description=f'{group}: PROVE repair + independent gold evaluation')
    p.add_argument('--root', type=Path, default=ROOT)
    p.add_argument('--datasets', nargs='+', choices=datasets, default=list(datasets))
    p.add_argument('--models', nargs='+', choices=models, default=list(models))
    p.add_argument('--profiles', type=Path, default=Path('configs/models/endpoint_profiles.json'))
    p.add_argument('--env-file', type=Path, help='Optional private KEY=value file; never copied to outputs')
    p.add_argument('--mysql-connections', type=Path)
    p.add_argument('--postgresql-connections', type=Path)
    p.add_argument('--date')
    scope = p.add_mutually_exclusive_group()
    scope.add_argument('--limit', type=int)
    scope.add_argument('--full', action='store_true')
    p.add_argument('--settings', type=Path, default=Path('configs/repair_settings.json'))
    p.add_argument('--workers', type=int, default=1)
    p.add_argument('--resume', action='store_true')
    p.add_argument('--execute', action='store_true')
    return p


def private_values(path):
    """Read a simple dotenv file without shell expansion or command execution."""
    values = {}
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith('#'):
            continue
        if line.startswith('export '):
            line = line[7:]
        key, sep, value = line.partition('=')
        if not sep or not key.strip().isidentifier():
            raise ValueError('Invalid private environment-file assignment')
        parts = shlex.split(value, comments=True)
        if len(parts) > 1:
            raise ValueError('Quote environment-file values containing spaces')
        values[key.strip()] = parts[0] if parts else ''
    return values


@contextmanager
def model_environment(values):
    previous = {k: os.environ.get(k) for k in values}
    os.environ.update(values)
    try:
        yield
    finally:
        for key, value in previous.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value


def pipeline(args, group):
    root = args.root.resolve()
    def absolute(path):
        return path.resolve() if path.is_absolute() else root/path
    if len(set(args.models)) != len(args.models) or len(set(args.datasets)) != len(args.datasets):
        raise ValueError('Duplicate models or datasets')
    profiles = json.loads(absolute(args.profiles).read_text())
    private = private_values(absolute(args.env_file)) if args.env_file else {}
    source = dict(private, **os.environ)  # Explicit shell exports take precedence.
    cells = []
    # Validate all endpoint and connection settings before spending inference calls.
    for model in args.models:
        profile = profiles[model]
        env = {target: source.get(variable, '') for target, variable in profile['environment'].items()}
        if args.execute and (not env.get('PROVE_MODEL') or not env.get('PROVE_BASE_URL')):
            missing = [profile['environment'][key] for key in ('PROVE_MODEL', 'PROVE_BASE_URL') if not env.get(key)]
            raise ConfigurationError(f'Missing endpoint variables for {model}: {", ".join(missing)}. Export them or use --env-file /path/to/private.env.')
        if env.get('PROVE_MODEL') and env['PROVE_MODEL'] != profile['model']:
            raise ConfigurationError(f'Model name mismatch for {model}: {profile["environment"]["PROVE_MODEL"]} must match the model identity declared in --profiles. Check the deployment identity before editing the profile.')
        # Planning uses the declared name; execution requires actual configuration.
        env['PROVE_MODEL'] = env.get('PROVE_MODEL') or profile['model']
        for dataset in args.datasets:
            command = ['--root', str(root), '--settings', str(absolute(args.settings)), '--workers', str(args.workers)]
            if args.date:
                command += ['--date', args.date]
            if args.full:
                command += ['--full']
            elif args.limit is not None:
                command += ['--limit', str(args.limit)]
            if args.resume:
                command += ['--resume']
            if args.execute:
                command += ['--execute']
            if dataset in ('bird-mysql', 'bird-postgresql'):
                connection = getattr(args, dataset.removeprefix('bird-') + '_connections')
                if connection is None:
                    raise ValueError(f'{dataset} requires its dialect-specific connection mapping')
                path = absolute(connection)
                mapping = json.loads(path.read_text())
                if not isinstance(mapping, dict) or any(not isinstance(v, str) for v in mapping.values()):
                    raise ValueError('Connections must map database IDs to environment-variable names')
                if args.execute and any(not source.get(v) for v in mapping.values()):
                    raise ValueError(f'Missing database environment variables for {dataset}')
                env.update({v: source[v] for v in mapping.values() if v in source})
                command += ['--connections', str(path)]
            cell = repair_parser(dataset).parse_args(command)
            cell.score_root = root/'experiments/generalization'/group
            cells.append((dataset, model, dict(env), cell))
    results = []
    for dataset, model, env, cell in cells:
        try:
            with model_environment(env):
                report = run_pipeline(cell)
            success = report is None or (report['health']['technical_smoke_pass'] and all(s['valid'] for s in report['scores'].values()))
            results.append(dict(dataset=dataset, profile=model, success=success, report=report))
        except Exception as exc:
            # Native driver exceptions may contain credentials; print only the type.
            results.append(dict(dataset=dataset, profile=model, success=False, error_type=type(exc).__name__))
            print(f'{dataset}/{model}: failed ({type(exc).__name__}); inspect saved run files.', flush=True)
    return results


def main(group, argv=None):
    p = parser(group)
    try:
        results = pipeline(p.parse_args(argv), group)
    except ConfigurationError as exc:
        p.exit(2, f'{group}: {exc}\n')
    except (ValueError, OSError, KeyError) as exc:
        p.exit(2, f'{group}: configuration failed ({type(exc).__name__}). Check endpoint profiles and connections.\n')
    print(json.dumps([dict(dataset=r['dataset'], profile=r['profile'], success=r['success'],
                           error_type=r.get('error_type')) for r in results], indent=2), flush=True)
    if any(not r['success'] for r in results):
        p.exit(1, 'Some cells failed; successful cells were retained.\n')

